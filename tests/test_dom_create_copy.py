"""Level-3 tests for Create copy: the card menu and Ctrl+Alt+E hand the note
to Anki's Add dialog, pre-filled, for the deck its card is in.

The dialog itself needs Anki's main window, so `aqt.dialogs.open` is the
boundary: the tests assert on what it is asked to open and given.
"""
from __future__ import annotations

import json

import aqt
import pytest
from anki.cards import CardId

from webview_harness import DomPage


class _AddDialog:
    def __init__(self):
        self.copies = []

    def set_note(self, note, deck_id=None):
        self.copies.append((note.id, list(note.fields), list(note.tags), deck_id))


@pytest.fixture
def add_dialog(monkeypatch):
    """Stands in for Anki's Add dialog; `opened` lists the dialogs asked for."""
    dialog = _AddDialog()
    dialog.opened = []
    monkeypatch.setattr(
        aqt.dialogs, "open",
        lambda name, *args, **kw: dialog.opened.append(name) or dialog,
    )
    return dialog


def _edit_page(tray) -> DomPage:
    page = DomPage(tray._web.page_html, connected=True)
    page.wait_loaded()
    page.run_js("setEditMode(true); true")
    page.pump_bridge(tray)
    return page


def _press(page, **key) -> None:
    opts = {"bubbles": True, "cancelable": True, **key}
    page.run_js(
        f"document.dispatchEvent(new KeyboardEvent('keydown', {json.dumps(opts)})); true"
    )


def test_card_menu_opens_add_dialog_with_the_note(qapp, tray, fake_mw, add_dialog):
    col = fake_mw.col
    date = col._test_cids["date"]  # in Parent::Alpha, tagged baking
    card = col.get_card(CardId(date))
    page = _edit_page(tray)
    try:
        page.run_js(
            f"document.querySelector('#menu-{date} button[onclick*=\"create_copy\"]')"
            ".click(); true"
        )
        page.pump_bridge(tray)
        assert add_dialog.opened == ["AddCards"]
        assert add_dialog.copies == [
            (card.nid, ["date scone", "crumbly"], ["baking"], card.did)
        ]
        assert col.note_count() == 5  # nothing is added until the dialog's Add
    finally:
        page.close()


# With Alt held a Mac reports E as a dead key; the key's position still says E.
@pytest.mark.parametrize("key", [{"key": "e"}, {"key": "Dead", "code": "KeyE"}])
def test_ctrl_alt_e_copies_the_focused_unit(qapp, tray, fake_mw, add_dialog, key):
    col = fake_mw.col
    page = _edit_page(tray)
    try:
        _press(page, key="ArrowRight")
        focused = int(page.run_js("_kbFocusId"))
        _press(page, ctrlKey=True, altKey=True, **key)
        page.pump_bridge(tray)
        assert [c[0] for c in add_dialog.copies] == [col.get_card(CardId(focused)).nid]
    finally:
        page.close()
