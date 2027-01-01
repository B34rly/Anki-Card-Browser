"""Level-3 tests for opening the browser during a review: the page comes up
at the card being reviewed, scrolled to and with the focus ring on its unit.

Anki's main window is the boundary: its state, its reviewer's card and the
layout the embedded browser is put in are set on the fake `mw`. Everything
from `open_card_browser()` down to the page runs.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from anki.cards import CardId
from aqt import gui_hooks

from conftest import FakeAddonManager, add_basic_note, addon_module
from webview_harness import DomPage

hosts = addon_module("viewer.hosts")


@pytest.fixture
def anki(qapp, fake_mw, fake_webview_cls, monkeypatch):
    """The fake main window, with a place for the embedded browser and a deck
    long enough that Parent::Beta starts far below the first screen."""
    from aqt.qt import QVBoxLayout, QWidget

    monkeypatch.setattr(addon_module("tray.tray"), "TrayWebView", fake_webview_cls)
    # The fake main window is no QWidget, so the browser gets no Qt parent.
    browser_cls = hosts.CardBrowserWidget
    monkeypatch.setattr(hosts, "CardBrowserWidget", lambda _mw: browser_cls())
    fake_mw.window = QWidget()
    fake_mw.mainLayout = QVBoxLayout(fake_mw.window)
    fake_mw.web, fake_mw.bottomWeb = QWidget(), QWidget()
    fake_mw.state = "deckBrowser"
    fake_mw.reviewer = SimpleNamespace(card=None)
    for n in range(60):
        add_basic_note(fake_mw.col, "Parent::Alpha", f"filler {n}", "x")
    yield fake_mw
    embedded = hosts.EmbeddedBrowser._instance
    if embedded is not None:
        embedded.teardown()
        gui_hooks.state_will_change.remove(embedded._on_state_will_change)
        gui_hooks.deck_browser_did_render.remove(embedded._reassert)
        gui_hooks.overview_did_refresh.remove(embedded._reassert)
        hosts.EmbeddedBrowser._instance = None


def _review(mw, cid: int) -> None:
    mw.state = "review"
    mw.reviewer.card = mw.col.get_card(CardId(cid))


def _open() -> tuple:
    """Open the browser as the toolbar button does; the widget and its page
    once the page has taken everything Python sent it."""
    hosts.open_card_browser()
    widget = hosts.EmbeddedBrowser._instance._widget
    page = DomPage(widget.tray._web.page_html, connected=True, height=600)
    page.wait_loaded()
    page.pump_bridge(widget.tray)
    return widget, page


def _focused(page):
    return page.run_js("_kbFocusId")


def _in_view(page, unit_id) -> bool:
    return page.run_js(
        f"(function() {{ var r = unitEl('{unit_id}').getBoundingClientRect();"
        " return r.height > 0 && r.top >= 0 && r.bottom <= window.innerHeight; })()"
    )


def _toast(page) -> str:
    return page.run_js("(document.getElementById('toast') || {}).textContent || ''")


def test_opening_during_a_review_shows_the_card_being_reviewed(anki):
    elder = anki.col._test_cids["elder"]  # in Parent::Beta, below all of Alpha
    _review(anki, elder)
    widget, page = _open()
    try:
        assert widget._combo.currentText() == "Parent"
        assert _focused(page) == str(elder)
        assert _in_view(page, elder)
        assert page.run_js(f"unitEl('{elder}').classList.contains('kb-focus')")
        assert _toast(page) == ""
    finally:
        page.close()


def test_opening_outside_a_review_goes_to_no_card(anki):
    anki.reviewer.card = anki.col.get_card(CardId(anki.col._test_cids["elder"]))
    _widget, page = _open()  # the reviewer's last card is not being reviewed
    try:
        assert _focused(page) is None
        assert page.run_js("window.scrollY") == 0
    finally:
        page.close()


def test_a_collapsed_section_is_opened_for_the_card(anki):
    col = anki.col
    elder = col._test_cids["elder"]
    beta = col.decks.id("Parent::Beta")
    hosts.open_card_browser()
    widget = hosts.EmbeddedBrowser._instance._widget
    widget._combo.setCurrentIndex(widget._combo.findText("Parent"))
    widget.tray._on_bridge_cmd(f"set_collapsed:{beta}:1")
    widget._refresh_current_deck()

    _review(anki, elder)
    widget, page = _open()
    try:
        assert not page.run_js(
            f"document.getElementById('body-{beta}').classList.contains('collapsed')"
        )
        assert _focused(page) == str(elder)
        assert _in_view(page, elder)
    finally:
        page.close()


def test_filters_are_cleared_only_when_they_hide_the_card(anki):
    elder = anki.col._test_cids["elder"]
    hosts.open_card_browser()
    widget = hosts.EmbeddedBrowser._instance._widget
    widget._combo.setCurrentIndex(widget._combo.findText("Parent"))
    _review(anki, elder)

    widget.set_search_query("jam")  # elderberry jam matches
    widget, page = _open()
    try:
        assert widget.current_search() == "jam"
        assert _focused(page) == str(elder)
        assert _toast(page) == ""
    finally:
        page.close()

    widget.set_search_query("filler")
    widget, page = _open()
    try:
        assert widget.current_search() == ""
        assert _focused(page) == str(elder)
        assert _in_view(page, elder)
        assert _toast(page) == "Cleared the filters to show the card"
    finally:
        page.close()


def test_a_card_in_a_note_group_brings_up_its_group(anki):
    col = anki.col
    anki.addonManager = FakeAddonManager({"display_mode": "notes"})
    note = col.new_note(col.models.by_name("Basic (and reversed card)"))
    note["Front"], note["Back"] = "fig roll", "chewy"
    col.add_note(note, col.decks.id("Parent::Beta"))
    lead, second = note.card_ids()
    _review(anki, second)
    _widget, page = _open()
    try:
        assert _focused(page) == str(lead)
        assert _in_view(page, lead)
    finally:
        page.close()


def test_a_section_not_yet_in_the_page_is_mounted_for_the_card(anki, monkeypatch):
    """A tree above the defer limit ships its sections empty; the card's
    section is asked for, and the card is gone to once it is in."""
    monkeypatch.setattr(addon_module("tray.builder"), "SECTION_DEFER_LIMIT", 10)
    elder = anki.col._test_cids["elder"]
    beta = anki.col.decks.id("Parent::Beta")
    _review(anki, elder)
    hosts.open_card_browser()
    widget = hosts.EmbeddedBrowser._instance._widget
    page = DomPage(widget.tray._web.page_html, connected=True, height=600)
    try:
        page.wait_loaded()
        assert page.run_js(
            f"!!document.querySelector('.deck-cards.deferred[data-mount=\"{beta}\"]')"
        )
        page.pump_bridge(widget.tray)
        assert _focused(page) == str(elder)
        assert _in_view(page, elder)
    finally:
        page.close()
