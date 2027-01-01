"""Level-3 tests for Grade now: the card menu and Ctrl+Shift+G answer cards
with the chosen rating, through the bridge into a real collection and back
into the page, without the reviewer.

The rating dialog is modal, so `actions._get_grade_now_rating` is the
boundary: the tests choose the rating it returns.
"""
from __future__ import annotations

import json

import pytest
from anki.cards import CardId
from anki.scheduler_pb2 import CardAnswer

from conftest import addon_module
from webview_harness import DomPage, visible_toast

actions = addon_module("tray.actions")


@pytest.fixture
def grade_dialog(monkeypatch):
    """Stands in for the Grade Now dialog: answers with `rating` (None = the
    dialog was closed) and counts how often it was `shown`."""
    class Dialog:
        rating = None
        shown = 0

    def ask(_parent):
        Dialog.shown += 1
        return Dialog.rating

    monkeypatch.setattr(actions, "_get_grade_now_rating", ask)
    return Dialog


def _answers(col, cid: int) -> list[int]:
    """The ease of every review logged for the card, oldest first."""
    return col.db.list("select ease from revlog where cid = ? order by id", cid)


def _state_class(page, cid: int) -> str:
    return page.run_js(
        f"Array.from(document.querySelector('.card-frame[data-cid=\"{cid}\"]').classList)"
        ".filter(function(c) { return c.indexOf('state-') === 0; }).join(' ')"
    )


def _press(page, key: str, **mods) -> None:
    opts = {"key": key, "bubbles": True, "cancelable": True, **mods}
    page.run_js(
        f"document.dispatchEvent(new KeyboardEvent('keydown', {json.dumps(opts)})); true"
    )


def _edit_page(tray) -> DomPage:
    """The tray's current page in edit mode, with its cards filled."""
    page = DomPage(tray._web.page_html, connected=True)
    page.wait_loaded()
    page.run_js("setEditMode(true); true")
    page.pump_bridge(tray)
    return page


@pytest.fixture
def parent_browser(qapp, fake_mw, fake_webview_cls, monkeypatch):
    """The whole browser widget showing deck Parent. Answering a card counts
    towards its deck's day, and a deck change is the viewer's to render."""
    monkeypatch.setattr(addon_module("tray.tray"), "TrayWebView", fake_webview_cls)
    widget = addon_module("viewer.widget").CardBrowserWidget()
    monkeypatch.setattr(widget, "isVisible", lambda: True)
    monkeypatch.setattr(widget.tray, "isVisible", lambda: True)
    widget._populate_combo()  # normally deferred via QTimer.singleShot
    widget._combo.setCurrentIndex(widget._combo.findText("Parent"))
    yield widget
    widget.cleanup()


def test_card_menu_grades_the_card_and_undo_takes_it_back(
    parent_browser, fake_mw, grade_dialog
):
    col = fake_mw.col
    tray = parent_browser.tray
    apple = col._test_cids["apple"]  # a new card
    grade_dialog.rating = CardAnswer.GOOD
    page = _edit_page(tray)
    try:
        assert _state_class(page, apple) == "state-new"
        page.run_js(
            f"document.querySelector('#menu-{apple} button[onclick*=\"grade_now\"]')"
            ".click(); true"
        )
        page.pump_bridge(tray)
        assert _answers(col, apple) == [3]
        assert col.get_card(CardId(apple)).reps == 1
        assert col.undo_status().undo == "Grade Now"
        assert page.run_js("document.getElementById('toast').textContent") == "Graded 1 card"
    finally:
        page.close()

    page = _edit_page(tray)  # the page rendered in answer to the op
    try:
        assert _state_class(page, apple) == "state-learn"
    finally:
        page.close()

    actions.undo_redo(tray)
    assert _answers(col, apple) == []
    assert col.get_card(CardId(apple)).reps == 0


def test_the_toast_for_a_grade_is_on_the_page_rendered_in_answer_to_it(
    parent_browser, fake_mw, grade_dialog
):
    """Regression: the toast went to the page the grade was made on, which
    the render for the deck's changed counts then replaced."""
    tray = parent_browser.tray
    apple = fake_mw.col._test_cids["apple"]
    grade_dialog.rating = CardAnswer.GOOD
    page = _edit_page(tray)
    pages = len(tray._web.pages)
    try:
        page.run_js(
            f"document.querySelector('#menu-{apple} button[onclick*=\"grade_now\"]')"
            ".click(); true"
        )
        page.pump_bridge(tray)
    finally:
        page.close()
    assert len(tray._web.pages) > pages

    page = DomPage(tray._web.page_html)
    try:
        page.wait_loaded()
        assert visible_toast(page) == "Graded 1 card"
    finally:
        page.close()


def test_ctrl_shift_g_grades_the_selection_unless_the_dialog_is_closed(
    qapp, tray, fake_mw, grade_dialog
):
    col = fake_mw.col
    apple, banana = col._test_cids["apple"], col._test_cids["banana"]
    page = _edit_page(tray)
    try:
        for cid in (apple, banana):
            page.run_js(
                f"toggleSelect(document.querySelector('[data-cid=\"{cid}\"]')); true"
            )
        _press(page, "ArrowRight")  # the keys act once a unit has the focus ring

        _press(page, "G", ctrlKey=True, shiftKey=True)  # the dialog gets closed
        page.pump_bridge(tray)
        assert grade_dialog.shown == 1
        assert _answers(col, apple) == [] and _answers(col, banana) == []
        assert page.run_js("_selected.size") == 2

        grade_dialog.rating = CardAnswer.EASY
        _press(page, "G", ctrlKey=True, shiftKey=True)
        page.pump_bridge(tray)
        assert _answers(col, apple) == [4] and _answers(col, banana) == [4]
        assert page.run_js("_selected.size") == 0
    finally:
        page.close()
