"""Level-3 tests for Toggle mark: the card menu, the selection bar and Ctrl+K
add or remove Anki's `marked` tag on the notes, through the bridge into a real
collection and back into the page.
"""
from __future__ import annotations

import json

from anki.cards import CardId

from conftest import addon_module
from webview_harness import DomPage

actions = addon_module("tray.actions")


def _is_marked(col, cid: int) -> bool:
    return col.get_card(CardId(cid)).note().has_tag("marked")


def _shows_mark(page, cid: int) -> bool:
    return page.run_js(
        f"!!document.querySelector('[data-cid=\"{cid}\"] .card-tag[data-tag=\"marked\"]')"
    )


def _select(page, *cids: int) -> None:
    for cid in cids:
        page.run_js(
            f"toggleSelect(document.querySelector('[data-cid=\"{cid}\"]')); true"
        )


def _press(page, key: str, **mods) -> None:
    opts = {"key": key, "bubbles": True, "cancelable": True, **mods}
    page.run_js(
        f"document.dispatchEvent(new KeyboardEvent('keydown', {json.dumps(opts)})); true"
    )


def _edit_page(tray) -> DomPage:
    """The tray's page in edit mode, with its cards filled."""
    page = DomPage(tray._web.page_html, connected=True)
    page.wait_loaded()
    page.run_js("setEditMode(true); true")
    page.pump_bridge(tray)
    return page


def test_card_menu_toggles_mark_and_undo_restores(qapp, tray, fake_mw):
    col = fake_mw.col
    apple = col._test_cids["apple"]
    page = _edit_page(tray)
    try:
        button = f"document.querySelector('#menu-{apple} button[onclick*=\"toggle_mark\"]')"
        assert not _shows_mark(page, apple)

        page.run_js(f"{button}.click(); true")
        page.pump_bridge(tray)
        assert _is_marked(col, apple)
        assert _shows_mark(page, apple)
        assert page.run_js("document.getElementById('toast').textContent") == "Marked 1 note"

        page.run_js(f"{button}.click(); true")
        page.pump_bridge(tray)
        assert not _is_marked(col, apple)
        assert not _shows_mark(page, apple)

        actions.undo_redo(tray)  # takes back the unmarking
        assert _is_marked(col, apple)
    finally:
        page.close()


def test_selection_bar_and_ctrl_k_toggle_the_selection(qapp, tray, fake_mw):
    """A selection with an unmarked note in it gets marked; one that is marked
    throughout gets unmarked. Either way the selection is used up."""
    col = fake_mw.col
    apple, banana = col._test_cids["apple"], col._test_cids["banana"]
    note = col.get_card(CardId(banana)).note()
    note.add_tag("marked")
    col.update_note(note)
    page = _edit_page(tray)
    try:
        _select(page, apple, banana)
        page.run_js(
            "document.querySelector("
            "'#selection-bar button[onclick*=\"toggle_mark\"]').click(); true"
        )
        page.pump_bridge(tray)
        assert _is_marked(col, apple) and _is_marked(col, banana)
        assert _shows_mark(page, apple)
        assert page.run_js("_selected.size") == 0

        _select(page, apple, banana)
        _press(page, "ArrowRight")  # the keys act once a unit has the focus ring
        _press(page, "k", ctrlKey=True)
        page.pump_bridge(tray)
        assert not _is_marked(col, apple) and not _is_marked(col, banana)
        assert not _shows_mark(page, apple) and not _shows_mark(page, banana)
    finally:
        page.close()
