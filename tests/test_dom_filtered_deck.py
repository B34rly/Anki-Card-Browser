"""Level-3 tests for Create filtered deck: Ctrl+G in the page, and the entry
in the saved-searches menu, hand Anki's Filtered Deck dialog the search the
browser is showing.

The dialog needs Anki's main window, so `aqt.dialogs.open` is the boundary:
the tests assert on the search it is given, and that the search finds the
cards on the page.
"""
from __future__ import annotations

import json

import aqt
import pytest

from conftest import addon_module
from webview_harness import DomPage


@pytest.fixture
def deck_dialogs(monkeypatch):
    """The dialogs asked of Anki's dialog manager: (name, keyword arguments)."""
    opened = []
    monkeypatch.setattr(
        aqt.dialogs, "open",
        lambda name, _mw, **kwargs: opened.append((name, kwargs)),
    )
    return opened


@pytest.fixture
def browser(widget, monkeypatch):
    """The browser widget, showing deck Parent."""
    monkeypatch.setattr(widget, "isVisible", lambda: True)
    monkeypatch.setattr(widget.tray, "isVisible", lambda: True)
    widget._combo.setCurrentIndex(widget._combo.findText("Parent"))
    return widget


def _page(tray) -> DomPage:
    page = DomPage(tray._web.page_html, connected=True)
    page.wait_loaded()
    page.pump_bridge(tray)
    return page


def _press_ctrl_g(page, tray, **mods) -> None:
    opts = {"key": "g", "code": "KeyG", "ctrlKey": True,
            "bubbles": True, "cancelable": True, **mods}
    page.run_js(
        f"document.dispatchEvent(new KeyboardEvent('keydown', {json.dumps(opts)})); true"
    )
    page.pump_bridge(tray)


def _shown_cards(page) -> set[int]:
    return {
        int(cid) for cid in page.run_js(
            "Array.from(document.querySelectorAll('.card-frame[data-cid]'))"
            ".map(function(el) { return el.getAttribute('data-cid'); })"
        )
    }


def _toast(page) -> str:
    return page.run_js("(document.getElementById('toast') || {}).textContent || ''")


def test_ctrl_g_offers_a_filtered_deck_of_the_cards_being_shown(
    browser, fake_mw, deck_dialogs
):
    col = fake_mw.col
    browser.set_search_query("tag:baking")
    page = _page(browser.tray)
    try:
        _press_ctrl_g(page, browser.tray)
        assert deck_dialogs == [
            ("FilteredDeckConfigDialog", {"search": "deck:Parent tag:baking"})
        ]
        shown = _shown_cards(page)
        assert shown == {col._test_cids["banana"], col._test_cids["date"]}
        assert set(col.find_cards(deck_dialogs[0][1]["search"])) == shown
        assert _toast(page) == ""

        _press_ctrl_g(page, browser.tray, altKey=True)  # as the second filter
        assert deck_dialogs[1] == (
            "FilteredDeckConfigDialog", {"search_2": "deck:Parent tag:baking"}
        )
    finally:
        page.close()


def test_without_a_search_the_deck_being_shown_is_the_search(
    browser, fake_mw, deck_dialogs
):
    browser.create_filtered_deck()
    browser._combo.setCurrentIndex(browser._combo.findText("All decks"))
    browser.create_filtered_deck()
    assert [kwargs for _name, kwargs in deck_dialogs] == [
        {"search": "deck:Parent"}, {"search": "deck:*"},
    ]


def test_filters_the_search_does_not_hold_are_named_in_a_toast(
    browser, fake_mw, deck_dialogs
):
    browser._chip_buttons["new"].setChecked(True)
    page = _page(browser.tray)
    try:
        _press_ctrl_g(page, browser.tray)
        assert deck_dialogs == [
            ("FilteredDeckConfigDialog", {"search": "deck:Parent"})
        ]
        assert _toast(page) == (
            "The filtered deck uses the search only, not the other filters"
        )
    finally:
        page.close()


def test_a_query_anki_rejects_opens_no_dialog(browser, fake_mw, deck_dialogs):
    browser.set_search_query("is:nonsense")
    page = _page(browser.tray)
    try:
        _press_ctrl_g(page, browser.tray)
        assert deck_dialogs == []
        assert _toast(page).startswith("Invalid search")
    finally:
        page.close()


def test_saved_searches_menu_offers_the_filtered_deck(
    browser, fake_mw, deck_dialogs, monkeypatch
):
    searches = addon_module("viewer.searches")

    def choose(menu, _pos):
        [entry] = [
            a for a in menu.actions() if a.text().startswith("Create filtered deck")
        ]
        entry.trigger()

    monkeypatch.setattr(searches.QMenu, "exec", choose)
    browser.set_search_query("cake")
    browser._open_saved_searches()
    assert deck_dialogs == [
        ("FilteredDeckConfigDialog", {"search": "deck:Parent cake"})
    ]
