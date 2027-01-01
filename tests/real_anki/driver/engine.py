"""Runs the scenarios one after another and records what each one did."""
from __future__ import annotations

import faulthandler
import json
import os
import re
import threading
import time
import traceback
from dataclasses import asdict, dataclass, field
from pathlib import Path

from anki.buildinfo import version as anki_version
from aqt import gui_hooks, mw
from aqt.qt import QT_VERSION_STR, QTimer, qWebEngineChromiumVersion

from .context import Context
from .probes import Probes, console_failures, stderr_failures
from .scenarios import SCENARIOS
from .steps import NotDriven

_DEFAULT_TIMEOUT = 60
# Python's main thread standing still this long means Anki itself is stuck.
_FROZEN_AFTER = 240
_SETTLE_MS = 300
_BRIDGE_NOISE = ("scroll:", "lazy_load", "visible_section:", "mount_section:", "domDone")
_BRIDGE_KEPT = 40


@dataclass
class Record:
    name: str
    status: str = "running"  # pass | fail | timeout | not driven
    seconds: float = 0.0
    failures: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    screenshots: list[str] = field(default_factory=list)
    console: list[dict] = field(default_factory=list)
    bridge: list[str] = field(default_factory=list)


class Engine:
    def __init__(self) -> None:
        self.out = Path(os.environ["CB_SMOKE_OUT"])
        only = re.compile(os.environ.get("CB_SMOKE_ONLY") or "")
        self._queue = [s for s in SCENARIOS if only.search(s.__name__)]
        self._probes = Probes()
        self._records: list[Record] = []
        self._environment: dict = {}
        self._record: Record | None = None
        self._scenario = None
        self._run = 0  # a step answering after its scenario ended is dropped
        self._started = 0.0
        self._heartbeat = time.monotonic()
        self.ctx = Context(self)

    # ── Start and finish ──

    def start(self) -> None:
        if self._environment:
            return  # a scenario opened the profile again
        self._probes.install()
        width, height = map(int, os.environ["CB_SMOKE_SIZE"].split("x"))
        mw.setGeometry(0, 0, width, height)
        self._environment = {
            "anki": anki_version,
            "qt": QT_VERSION_STR,
            "chromium": qWebEngineChromiumVersion(),
            "deck": os.environ["CB_SMOKE_DECK"],
            "cards": mw.col.card_count(),
            "window": [width, height],
            "worktree": os.environ["CB_SMOKE_WORKTREE"],
        }
        self._watch_main_thread()
        QTimer.singleShot(1000, self._next)

    def _watch_main_thread(self) -> None:
        beat = QTimer(mw)
        beat.timeout.connect(self._beat)
        beat.start(500)

        def watch() -> None:
            while True:
                time.sleep(5)
                if time.monotonic() - self._heartbeat > _FROZEN_AFTER:
                    self._abort_frozen()

        threading.Thread(target=watch, daemon=True).start()

    def _beat(self) -> None:
        self._heartbeat = time.monotonic()

    def _abort_frozen(self) -> None:
        with open(self.out / "frozen-stack.txt", "w") as stack:
            faulthandler.dump_traceback(stack, all_threads=True)
        if self._record is not None:
            self._record.status = "timeout"
            self._record.failures.append(
                f"Anki's main thread stood still for {_FROZEN_AFTER} s; "
                "the run was aborted (see frozen-stack.txt)"
            )
        self._write()
        os._exit(3)

    def _finish(self) -> None:
        self._write()
        # A last resort if Anki's own shutdown hangs: the results are written.
        threading.Timer(30, os._exit, (0,)).start()
        if mw.pm.profile is not None and mw.col is not None:
            mw.unloadProfileAndExit()
        else:
            mw.cleanupAndExit()

    def _write(self) -> None:
        results = {
            "environment": self._environment,
            "scenarios": [asdict(r) for r in self._records],
        }
        path = self.out / "results.json"
        path.with_suffix(".tmp").write_text(json.dumps(results, indent=1))
        path.with_suffix(".tmp").replace(path)

    # ── One scenario ──

    def _next(self) -> None:
        if not self._queue:
            self._finish()
            return
        function = self._queue.pop(0)
        self._run += 1
        self._record = Record(function.__name__)
        self._records.append(self._record)
        self._started = time.monotonic()
        self._probes.take_console()
        self._probes.take_stderr()
        self._probes.take_bridge()
        self.ctx.begin(self._record, len(self._records))
        self._write()
        self._scenario = function(self.ctx)
        timeout = getattr(function, "timeout", _DEFAULT_TIMEOUT)
        run = self._run
        QTimer.singleShot(timeout * 1000, lambda: self._on_timeout(run, timeout))
        self._advance(run, None, None)

    def _advance(self, run: int, value, error) -> None:
        if run != self._run or self._record.status != "running":
            return
        try:
            if error is not None:
                step = self._scenario.throw(error)
            else:
                step = self._scenario.send(value)
        except StopIteration:
            self._end("pass")
        except NotDriven as reason:
            self._record.notes.append(f"not driven: {reason}")
            self._end("not driven")
        except AssertionError as failure:
            self._record.failures.append(str(failure) or "assertion failed")
            self._end("fail")
        except Exception:
            self._record.failures.append(
                "the scenario itself raised:\n" + traceback.format_exc()
            )
            self._end("fail")
        else:
            step.start(lambda value, error=None: self._advance(run, value, error))

    def _on_timeout(self, run: int, timeout: int) -> None:
        if run != self._run or self._record.status != "running":
            return
        self._record.failures.append(f"the scenario did not finish in {timeout} s")
        self._scenario.close()
        self._end("timeout")

    def _end(self, status: str) -> None:
        record = self._record
        record.status = status
        # Errors often arrive a moment after the step that caused them.
        QTimer.singleShot(_SETTLE_MS, lambda: self._close(record))

    def _close(self, record: Record) -> None:
        record.seconds = round(time.monotonic() - self._started, 2)
        self.ctx.shot("end")
        for title in self.ctx.close_stray_windows():
            record.failures.append(f"a window was left open: {title}")
        console = self._probes.take_console()
        record.console = [m for m in console if m["level"] == "error"]
        record.failures += console_failures(console)
        record.failures += stderr_failures(self._probes.take_stderr())
        # What the pages asked of Python, as evidence; scrolling and lazy
        # loading would drown the rest.
        record.bridge = [
            m for m in self._probes.take_bridge()
            if not m.startswith(_BRIDGE_NOISE)
        ][-_BRIDGE_KEPT:]
        if record.failures and record.status == "pass":
            record.status = "fail"
        self._write()
        QTimer.singleShot(0, self._next)


def install() -> None:
    engine = Engine()
    gui_hooks.profile_did_open.append(engine.start)
