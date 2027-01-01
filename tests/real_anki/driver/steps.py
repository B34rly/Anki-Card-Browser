"""What a scenario can wait for.

A scenario is a generator: it yields a step, the engine starts it and sends
the step's result back in when it is done, so nothing ever blocks Anki's
event loop. A step that runs out of time is raised inside the scenario as
StepTimeout.
"""
from __future__ import annotations

import json
from typing import Callable

from aqt.qt import QTimer

_POLL_MS = 50


class StepTimeout(AssertionError):
    pass


class JsError(AssertionError):
    pass


class NotDriven(Exception):
    """Raised by a scenario that cannot be driven reliably here; the reason
    is reported in place of a pass or a failure."""


class Wait:
    def __init__(self, seconds: float):
        self.seconds = seconds

    def start(self, done: Callable) -> None:
        QTimer.singleShot(int(self.seconds * 1000), lambda: done(None))


class Until:
    """Wait until *predicate* returns something true, and return it."""

    def __init__(self, predicate: Callable, timeout: float, what: str):
        self.predicate, self.timeout, self.what = predicate, timeout, what

    def start(self, done: Callable) -> None:
        waited = 0

        def poll() -> None:
            nonlocal waited
            try:
                value = self.predicate()
            except Exception as error:
                done(None, error)
                return
            if value:
                done(value)
            elif waited >= self.timeout * 1000:
                done(None, StepTimeout(f"timed out after {self.timeout:g} s: {self.what}"))
            else:
                waited += _POLL_MS
                QTimer.singleShot(_POLL_MS, poll)

        poll()


class Js:
    """Evaluate a JS expression in *web*'s page and return its value."""

    _WRAP = (
        "(function(){try{return JSON.stringify({v:(%s)});}"
        "catch(e){return JSON.stringify({e:String(e&&e.stack||e)});}})()"
    )

    def __init__(self, web, expression: str, timeout: float = 120):
        self.web, self.expression, self.timeout = web, expression, timeout

    def start(self, done: Callable) -> None:
        answered = False

        def on_value(raw) -> None:
            nonlocal answered
            if answered:
                return
            answered = True
            reply = json.loads(raw) if isinstance(raw, str) else {}
            if "e" in reply:
                done(None, JsError(f"{reply['e']}\n  in: {self.expression[:200]}"))
            else:
                done(reply.get("v"))

        def on_timeout() -> None:
            nonlocal answered
            if not answered:
                answered = True
                done(None, StepTimeout(
                    f"the page did not answer in {self.timeout:g} s: "
                    f"{self.expression[:120]}"
                ))

        self.web.page().runJavaScript(self._WRAP % self.expression, on_value)
        QTimer.singleShot(int(self.timeout * 1000), on_timeout)
