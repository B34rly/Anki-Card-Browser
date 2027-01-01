"""The page Anki builds around a body, for the level-3 harness.

The tray hands its body to `AnkiWebView.stdHtml`, which wraps it in Anki's
own page: `webview.css` (button, scrollbar and body rules), a font and zoom
rule per platform, classes on `<html>` and `<body>` for the theme, the
platform and two profile settings, and `webview.js` and jQuery. All of that
styles the tray's elements, so a test page without it can pass where the
add-on is broken in Anki.

`anki_page` runs the installed Anki's `stdHtml` itself, on a stand-in for the
webview, and returns the document it would have loaded. Nothing of Anki's is
copied here: a new Anki release changes the test page with it. The only
differences from a running Anki are that its stylesheet and scripts are
inlined instead of fetched from Anki's media server (same text, same order),
and that the profile settings are those of a new profile.
"""
from __future__ import annotations

import unittest
from functools import lru_cache, partial
from types import SimpleNamespace

import aqt
from aqt.profiles import ProfileManager
from aqt.utils import aqt_data_path
from aqt.webview import AnkiWebView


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


class _PageCapture:
    """The parts of an AnkiWebView that `stdHtml` uses, keeping its result."""

    title = "card browser"
    standard_css = AnkiWebView.standard_css
    app_zoom_factor = AnkiWebView.app_zoom_factor

    def __init__(self, font):
        self._font = font
        self.html = ""

    def font(self):
        return self._font

    def bundledCSS(self, fname: str) -> str:
        return f"<style>{_bundled(fname)}</style>"

    def bundledScript(self, fname: str) -> str:
        return f"<script>{_bundled(fname)}</script>"

    def setHtml(self, html: str, _context) -> None:
        self.html = html


def _new_profile():
    """The profile settings `stdHtml` reads, as Anki defaults them."""
    profile = SimpleNamespace(meta={})
    profile.reduce_motion = partial(ProfileManager.reduce_motion, profile)
    profile.minimalist_mode = partial(ProfileManager.minimalist_mode, profile)
    return profile


def anki_page(body: str, head: str, font) -> str:
    """The document `stdHtml(body)` loads in a webview whose font is *font*.

    *head* goes first in `<head>`, where Anki puts its `<base>` element. The
    theme is whatever `aqt.theme.theme_manager` currently holds. The tray
    calls `stdHtml` without `css`, `js` or `head`, and so does this.
    """
    capture = _PageCapture(font)
    window = SimpleNamespace(baseHTML=lambda: head, pm=_new_profile())
    # stdHtml reads the main window through the module, which holds a test's
    # fake or nothing at all; it gets this one for the length of the call.
    previous, aqt.mw = aqt.mw, window
    try:
        AnkiWebView.stdHtml(capture, body)
    finally:
        aqt.mw = previous
    return capture.html
