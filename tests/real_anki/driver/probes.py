"""Listens for what a user would see go wrong: JS console errors, Python
tracebacks, and long blocks of a page's main thread.
"""
from __future__ import annotations

import time

import aqt.webview
from aqt import gui_hooks, mw
from aqt.errors import ErrorHandler
from aqt.qt import QWebEnginePage, QWebEngineScript

# Runs in every page before the page's own scripts. Long tasks are the
# browser's record of main-thread blocks of 50 ms and up; a frame callback
# runs before its frame is painted, so cards seen in one are on screen by the
# next.
_PAGE_PROBE = """
(function() {
    if (window._smoke) return;
    var smoke = window._smoke = {tasks: [], firstCardsAt: null, loadedAt: null};
    try {
        new PerformanceObserver(function(list) {
            list.getEntries().forEach(function(e) {
                smoke.tasks.push(Math.round(e.duration));
            });
        }).observe({type: 'longtask', buffered: true});
    } catch (e) {}
    smoke.takeLongest = function() {
        var longest = Math.max.apply(null, smoke.tasks.concat([0]));
        smoke.tasks = [];
        return longest;
    };
    function filledCardInView() {
        var cards = document.querySelectorAll('.card-frame:not(.card-placeholder)');
        for (var i = 0; i < cards.length; i++) {
            var r = cards[i].getBoundingClientRect();
            if (r.bottom > 0 && r.top < window.innerHeight) return true;
        }
        return false;
    }
    function watchForCards() {
        requestAnimationFrame(filledCardInView()
            ? function() { smoke.firstCardsAt = Date.now(); }
            : watchForCards);
    }
    window.addEventListener('load', function() {
        smoke.loadedAt = Date.now();
        watchForCards();
    });
})();
"""

_ERROR_LEVEL = QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel


class Probes:
    """Collects console messages and stderr output until they are taken."""

    def __init__(self) -> None:
        self._console: list[dict] = []
        self._stderr: list[str] = []
        self._bridge: list[str] = []

    def install(self) -> None:
        self._hook_console()
        self._hook_stderr()
        self._hook_bridge()
        self._add_page_probe()

    def take_console(self) -> list[dict]:
        taken, self._console = self._console, []
        return taken

    def take_bridge(self) -> list[str]:
        """The messages pages sent to Python, oldest first."""
        taken, self._bridge = self._bridge, []
        return taken

    def take_stderr(self) -> str:
        taken, self._stderr = "".join(self._stderr), []
        return taken

    def _hook_console(self) -> None:
        forward = aqt.webview.AnkiWebPage.javaScriptConsoleMessage
        console = self._console

        def record(page, level, msg, line, source):
            console.append({
                "level": "error" if level == _ERROR_LEVEL else "info",
                "message": msg,
                "line": line,
                "at": time.time(),
            })
            forward(page, level, msg, line, source)

        aqt.webview.AnkiWebPage.javaScriptConsoleMessage = record

    def _hook_bridge(self) -> None:
        def record(handled, message: str, context):
            self._bridge.append(message[:200])
            return handled

        gui_hooks.webview_did_receive_js_message.append(record)

    def _hook_stderr(self) -> None:
        # Anki turns anything written to stderr, an uncaught exception
        # included, into an error dialog. The text is what matters here, and a
        # dialog per traceback would sit on top of the scenarios that follow.
        stderr = self._stderr
        log = mw.errorHandler._oldstderr

        def record(handler, data: str) -> None:
            stderr.append(data)
            log.write(data)
            log.flush()

        ErrorHandler.write = record

    def _add_page_probe(self) -> None:
        script = QWebEngineScript()
        script.setName("cb-smoke-probe")
        script.setSourceCode(_PAGE_PROBE)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setRunsOnSubFrames(False)
        mw.web.page().profile().scripts().insert(script)


def console_failures(messages: list[dict]) -> list[str]:
    return [
        f"JS console: {m['message']} (line {m['line']})"
        for m in messages
        if m["level"] == "error" or "Uncaught" in m["message"]
    ]


def stderr_failures(text: str) -> list[str]:
    return [f"Python stderr:\n{text.strip()}"] if "Traceback" in text else []
