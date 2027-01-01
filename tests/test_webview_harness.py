"""The level-3 harness loads a body inside the page Anki builds around it,
so that a test sees what Anki's own stylesheet does to the tray's elements.
"""
from __future__ import annotations

import unittest

import pytest
from anki.utils import is_mac, is_win
from aqt.theme import theme_manager

import anki_page
from webview_harness import DomPage


@pytest.fixture
def page(qapp):
    page = DomPage('<button id="plain">x</button>')
    page.wait_loaded()
    yield page
    page.close()


def _style(page, selector: str, prop: str) -> str:
    return page.run_js(
        f"getComputedStyle(document.querySelector({selector!r}))"
        f".getPropertyValue({prop!r})"
    )


def test_ankis_stylesheet_styles_the_page(page):
    # `button { margin: 0 4px }` and `--fg` are webview.css's; a browser's
    # own button has no margin and the variable is not set without the sheet.
    assert _style(page, "#plain", "margin-left") == "4px"
    assert _style(page, "html", "--fg").strip() == "#020202"


def test_the_body_has_ankis_classes_for_a_new_profile(page):
    platform = "isWin" if is_win else "isMac" if is_mac else "isLin"
    assert set(page.run_js("Array.from(document.body.classList)")) == {
        platform, "reduce-motion", "fancy"
    }


def test_the_page_has_the_font_rule_of_the_webview(page):
    # stdHtml's own rules, which come after webview.css: the webview's font on
    # <html> (on every platform) and the zoom on <body>.
    family = page.view.font().family()
    assert family in _style(page, "html", "font-family")
    assert _style(page, "body", "zoom") == "1"


def test_ankis_scripts_are_loaded(page):
    assert page.run_js("typeof jQuery") == "function"


def test_the_theme_classes_follow_ankis_theme(qapp, monkeypatch):
    monkeypatch.setattr(theme_manager, "night_mode", True)
    monkeypatch.setattr(theme_manager, "macos_dark_mode", lambda: False)
    page = DomPage("")
    try:
        page.wait_loaded()
        assert page.run_js("document.documentElement.className") == "night-mode"
        assert "nightMode" in page.run_js("Array.from(document.body.classList)")
        assert _style(page, "html", "color-scheme") == "dark"
    finally:
        page.close()


def test_without_ankis_web_files_the_test_is_skipped_with_the_reason(
    qapp, monkeypatch, tmp_path
):
    monkeypatch.setattr(anki_page, "aqt_data_path", lambda: tmp_path)
    anki_page._bundled.cache_clear()
    try:
        with pytest.raises(unittest.SkipTest, match="webview.css"):
            DomPage("")
    finally:
        anki_page._bundled.cache_clear()
