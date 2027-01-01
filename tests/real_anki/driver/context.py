"""What a scenario is handed: the add-on under test, steps to wait with,
real mouse and keyboard input, and the current scenario's record.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from aqt import mw
from aqt.qt import QApplication, QPoint, QTimer, Qt, QWidget, sip
from PyQt6.QtTest import QTest

from .steps import Js, StepTimeout, Until, Wait

_LEFT = Qt.MouseButton.LeftButton
_NO_MODIFIER = Qt.KeyboardModifier.NoModifier

# The centre of the element a selector names, scrolled into view first; and
# what a click there would land on, if that is something else.
_TARGET_JS = """
(function(selector, nth) {
    var el = document.querySelectorAll(selector)[nth];
    if (!el) return null;
    var r = el.getBoundingClientRect();
    if (r.top < 0 || r.bottom > window.innerHeight) {
        el.scrollIntoView({block: 'center'});
        r = el.getBoundingClientRect();
    }
    var x = r.left + r.width / 2, y = r.top + r.height / 2;
    var hit = document.elementFromPoint(x, y);
    var covered = hit && hit !== el && !el.contains(hit) && !hit.contains(el);
    return {x: x, y: y, width: r.width, height: r.height,
            coveredBy: covered ? (hit.id || hit.className || hit.tagName) : null};
})(%s, %d)
"""


class Context:
    def __init__(self, engine) -> None:
        self._engine = engine
        self._record = None
        self._index = 0
        self._shots = 0
        self._known_windows: set = set()

    def begin(self, record, index: int) -> None:
        self._record, self._index, self._shots = record, index, 0
        self._known_windows = set(_visible_windows())

    # ── The add-on under test ──

    @property
    def addon_name(self) -> str:
        worktree = Path(os.environ["CB_SMOKE_WORKTREE"]).resolve()
        for name, module in list(sys.modules.items()):
            path = getattr(module, "__file__", None)
            if "." not in name and path and Path(path).resolve().parent == worktree:
                return name
        raise AssertionError("the add-on under test was not loaded by Anki")

    def module(self, dotted: str):
        return sys.modules[f"{self.addon_name}.{dotted}"]

    @property
    def browser(self):
        """The open CardBrowserWidget, or None."""
        hosts = self.module("viewer.hosts")
        embedded = hosts.EmbeddedBrowser._instance
        if embedded is not None and embedded._active:
            return embedded._widget
        window = hosts.CardBrowserWindow._instance
        return window._widget if window is not None else None

    @property
    def tray(self):
        return self.browser.tray

    @property
    def web(self):
        return self.tray._web

    @property
    def col(self):
        return mw.col

    # ── Steps (yield what these return) ──

    def wait(self, seconds: float) -> Wait:
        return Wait(seconds)

    def until(self, predicate, timeout: float = 10, what: str = "") -> Until:
        return Until(predicate, timeout, what or "a condition")

    def js(self, expression: str, web=None, timeout: float = 120) -> Js:
        return Js(web or self.web, expression, timeout)

    def until_js(self, expression: str, timeout: float = 10, what: str = "", web=None):
        """(yield from) Poll a JS expression until it is true; return its value."""
        deadline = time.monotonic() + timeout
        while True:
            value = yield self.js(expression, web, timeout=max(timeout, 120))
            if value:
                return value
            if time.monotonic() > deadline:
                raise StepTimeout(
                    f"timed out after {timeout:g} s: {what or expression[:120]}"
                )
            yield Wait(0.05)

    # ── Input, as a user gives it ──

    def click(self, selector: str, nth: int = 0, modifiers=_NO_MODIFIER,
              button=_LEFT, web=None, double: bool = False):
        """(yield from) A real mouse click on the page element *selector* names.

        Fails if there is no such element or something else covers it.
        """
        web = web or self.web
        surface = web.focusProxy()
        point = None
        # The pointer is moved there first and the element looked up again: a
        # card under the pointer grows a little, which moves its buttons.
        for _ in range(2):
            target = yield self.js(_TARGET_JS % (json.dumps(selector), nth), web)
            assert target, f"nothing to click: no element matches {selector!r} (#{nth})"
            assert target["width"] and target["height"], (
                f"cannot click {selector!r}: it has no size (hidden?)"
            )
            zoom = web.zoomFactor()
            point = QPoint(int(target["x"] * zoom), int(target["y"] * zoom))
            QTest.mouseMove(surface, point)
            yield Wait(0.25)
        assert not target["coveredBy"], (
            f"cannot click {selector!r}: covered by {target['coveredBy']!r}"
        )
        if double:
            QTest.mouseDClick(surface, button, modifiers, point)
        else:
            QTest.mouseClick(surface, button, modifiers, point)
        yield Wait(0.15)

    def key(self, key, modifiers=_NO_MODIFIER, web=None):
        """(yield from) A real key press in the page."""
        web = web or self.web
        web.setFocus()
        QTest.keyClick(web.focusProxy(), key, modifiers)
        yield Wait(0.15)

    def press(self, widget: QWidget):
        """(yield from) Click a Qt control. The click is delivered from the
        event loop, so a dialog it opens does not hold the scenario up."""
        QTimer.singleShot(0, lambda: QTest.mouseClick(widget, _LEFT))
        yield Wait(0.15)

    def type_into(self, widget: QWidget, text: str):
        """(yield from) Type *text* into a Qt control, key by key."""
        widget.setFocus()
        QTest.keyClicks(widget, text)
        yield Wait(0.05)

    def x_key(self, keys: str) -> None:
        """A key press from the X server (xdotool syntax, e.g. "ctrl+g"), to
        whatever has the keyboard: the whole path a real key takes, which Qt's
        shortcuts need and QTest does not give them."""
        subprocess.Popen(["xdotool", "key", keys])

    # ── Windows ──

    def new_window(self, timeout: float = 10, what: str = "a new window",
                   class_name: str = "") -> Until:
        """A step: the first window to appear since the scenario began, or
        the first of the class named."""
        def find():
            fresh = [
                w for w in _visible_windows()
                if w not in self._known_windows
                and class_name in ("", type(w).__name__)
            ]
            return fresh[0] if fresh else None

        return Until(find, timeout, what)

    def close_stray_windows(self) -> list[str]:
        """Close windows the scenario left open; returns what they were."""
        left = []
        for window in _visible_windows():
            if window in self._known_windows:
                continue
            left.append(describe_window(window))
            window.close()
        return left

    # ── The scenario's record ──

    def check(self, condition, message: str) -> bool:
        """Record *message* as a failure unless *condition* holds; carry on."""
        if not condition:
            self._record.failures.append(message)
        return bool(condition)

    def note(self, message: str) -> None:
        self._record.notes.append(message)

    def metric(self, name: str, value) -> None:
        self._record.metrics[name] = value

    def shot(self, label: str) -> None:
        """Save what is on the screen now: Anki's window and any window or
        list open beside it."""
        self._shots += 1
        name = f"{self._index:02}-{self._record.name}-{self._shots}-{label}.png"
        area = mw.frameGeometry()
        for window in _visible_windows():
            area = area.united(window.frameGeometry())
        screen = mw.screen()
        area = area.intersected(screen.geometry())
        picture = screen.grabWindow(0, area.x(), area.y(), area.width(), area.height())
        if picture.save(str(self._engine.out / name)):
            self._record.screenshots.append(name)


def _visible_windows() -> list[QWidget]:
    return [
        w for w in QApplication.topLevelWidgets()
        if not sip.isdeleted(w) and w.isVisible() and w is not mw
        and w.windowType() != Qt.WindowType.ToolTip
    ]


def describe_window(window: QWidget) -> str:
    text = getattr(window, "text", None)
    detail = f": {text()}" if callable(text) else ""
    return f"{type(window).__name__} {window.windowTitle()!r}{detail}"
