"""The page Anki builds around a body, for the level-3 harness.

The tray hands its body to `AnkiWebView.stdHtml`, which wraps it in Anki's
own page: `webview.css` (button, scrollbar and body rules), a font and zoom
rule per platform, classes on `<html>` and `<body>` for the theme, the
platform and two profile settings, and `webview.js` and jQuery. All of that
styles the tray's elements, so a test page without it can pass where the
add-on is broken in Anki.

`anki_page` runs the installed Anki's `stdHtml` itself, on a webview that
keeps the document instead of loading it, and returns that document. Nothing
of Anki's is copied here: a new Anki release changes the test page with it.
The only differences from a running Anki are that its stylesheet and scripts are
inlined instead of fetched from Anki's media server (same text, same order),
and that the profile settings are those of a new profile.
"""
from __future__ import annotations

import unittest
from functools import lru_cache
from types import SimpleNamespace

import aqt
from aqt.profiles import ProfileManager
from aqt.utils import aqt_data_path
from aqt.webview import AnkiWebView
from PyQt6.QtWebEngineWidgets import QWebEngineView


@lru_cache(maxsize=None)
def _bundled(fname: str) -> str:
    """The text of a file Anki's media server serves under `/_anki/`."""
    path = aqt_data_path() / "web" / fname
    if not path.is_file():
        # Level-3 tests on a page without Anki's stylesheet would pass for
        # the wrong page, so they do not run at all.
        raise unittest.SkipTest(
            f"the installed Anki does not ship {path}: the test page "
            "cannot be built the way Anki builds it"
        )
    return path.read_text(encoding="utf-8")


class _PageCapture(AnkiWebView):
    """An AnkiWebView that keeps the document `stdHtml` builds.

    A real one, so that whatever an Anki version's `stdHtml` asks of its
    webview (its font, its screen's resolution) is there to be asked.
    """

    def __init__(self):
        # AnkiWebView's own set-up needs a running Anki (a profile, the media
        # server) and `stdHtml` needs none of it, only the widget.
        QWebEngineView.__init__(self)
        self.set_title("card browser")
        self.html = ""

    def bundledCSS(self, fname: str) -> str:
        return f"<style>{_bundled(fname)}</style>"

    def bundledScript(self, fname: str) -> str:
        return f"<script>{_bundled(fname)}</script>"

    def setHtml(self, html: str, _context=None) -> None:
        self.html = html


@lru_cache(maxsize=1)
def _capture() -> _PageCapture:
    """The one capturing webview; never shown, and it never loads a page."""
    return _PageCapture()


def _new_profile() -> ProfileManager:
    """A profile manager with every setting at Anki's default."""
    # Its set-up reads and writes the profile folder; its settings are
    # answered from `meta`, which a new profile leaves empty.
    profile = ProfileManager.__new__(ProfileManager)
    profile.meta = {}
    return profile


def anki_page(body: str, head: str) -> str:
    """The document `stdHtml(body)` loads.

    *head* goes first in `<head>`, where Anki puts its `<base>` element. The
    theme is whatever `aqt.theme.theme_manager` currently holds. The tray
    calls `stdHtml` without `css`, `js` or `head`, and so does this.
    """
    capture = _capture()
    window = SimpleNamespace(baseHTML=lambda: head, pm=_new_profile())
    # stdHtml reads the main window through the module, which holds a test's
    # fake or nothing at all; it gets this one for the length of the call.
    previous, aqt.mw = aqt.mw, window
    try:
        capture.stdHtml(body)
    finally:
        aqt.mw = previous
    return capture.html
