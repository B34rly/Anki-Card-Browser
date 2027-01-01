"""Level-3 tests for export: the card menu and Ctrl+Shift+E hand the notes to
Anki's Export dialog, and a deck header's menu hands it the deck.

The dialog needs Anki's main window, so it is the boundary: the tests assert
on what it is opened with.
"""
from __future__ import annotations

import json

import aqt.import_export.exporting
import pytest
from anki.cards import CardId

from webview_harness import DomPage


@pytest.fixture
def note_exports(monkeypatch):
    """The Export dialogs opened for notes: (note ids, parent) each."""
    opened = []

    def dialog(mw, did=None, nids=None, parent=None):
        opened.append((list(nids), parent))

    monkeypatch.setattr(aqt.import_export.exporting, "ExportDialog", dialog)
    return opened


@pytest.fixture
def deck_exports(fake_mw):
    """The deck ids Anki's main window was asked to export."""
    opened = []
    fake_mw.onExport = lambda did=None: opened.append(did)
    return opened


@pytest.fixture
def page(qapp, tray):
    """The tray's page in edit mode, with its cards filled."""
    page = DomPage(tray._web.page_html, connected=True)
    page.wait_loaded()
    page.run_js("setEditMode(true); true")
    page.pump_bridge(tray)
    yield page
    page.close()


def _nid(col, cid: int) -> int:
    return col.get_card(CardId(cid)).nid


def test_card_menu_exports_the_cards_note(tray, fake_mw, page, note_exports):
    col = fake_mw.col
    date = col._test_cids["date"]
    page.run_js(
        f"document.querySelector('#menu-{date} button[onclick*=\"export_notes\"]')"
        ".click(); true"
    )
    page.pump_bridge(tray)
    assert note_exports == [([_nid(col, date)], tray)]


def test_ctrl_shift_e_exports_the_selection_and_keeps_it(
    tray, fake_mw, page, note_exports
):
    col = fake_mw.col
    apple, banana = col._test_cids["apple"], col._test_cids["banana"]
    for cid in (apple, banana):
        page.run_js(
            f"toggleSelect(document.querySelector('[data-cid=\"{cid}\"]')); true"
        )
    opts = {"key": "E", "ctrlKey": True, "shiftKey": True,
            "bubbles": True, "cancelable": True}
    page.run_js(
        "document.dispatchEvent(new KeyboardEvent('keydown', "
        f"{json.dumps({'key': 'ArrowRight', 'bubbles': True})})); true"
    )  # the keys act once a unit has the focus ring
    page.run_js(
        f"document.dispatchEvent(new KeyboardEvent('keydown', {json.dumps(opts)})); true"
    )
    page.pump_bridge(tray)
    assert note_exports == [(sorted([_nid(col, apple), _nid(col, banana)]), tray)]
    assert page.run_js("_selected.size") == 2


def test_deck_menus_export_their_deck(tray, fake_mw, page, deck_exports):
    col = fake_mw.col
    alpha, parent = col.decks.id("Parent::Alpha"), col.decks.id("Parent")
    for deck_id in (alpha, parent):  # a section header, then the root header
        page.run_js(
            f"document.querySelector('#plus-menu-{deck_id} button[onclick*=\"export_deck\"]')"
            ".click(); true"
        )
        page.pump_bridge(tray)
    assert deck_exports == [alpha, parent]
