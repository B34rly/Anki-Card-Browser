"""Level-3 tests for the card menu's scheduling actions that prompt or reset:
set due date, forget, reposition, review now, bury. Each goes from the menu
button through the bridge into a real collection and back into the page.
"""
from __future__ import annotations

import anki.lang
import aqt.operations.scheduling
import pytest
from anki.cards import CardId
from anki.consts import (
    CARD_TYPE_NEW,
    CARD_TYPE_REV,
    QUEUE_TYPE_MANUALLY_BURIED,
    QUEUE_TYPE_NEW,
    QUEUE_TYPE_REV,
)
from aqt.qt import QInputDialog

from conftest import addon_module
from webview_harness import DomPage

actions = addon_module("tray.actions")


@pytest.fixture
def page(qapp, tray):
    """The tray's page in edit mode, with its cards filled."""
    page = DomPage(tray._web.page_html, connected=True)
    page.wait_loaded()
    page.run_js("setEditMode(true); true")
    page.pump_bridge(tray)
    yield page
    page.close()


def _click_menu(page, tray, cid: int, action: str) -> None:
    page.run_js(
        f"document.querySelector('#menu-{cid} button[onclick*=\"\\'{action}\\'\"]')"
        ".click(); true"
    )
    page.pump_bridge(tray)


def _state_class(page, cid: int) -> str:
    return page.run_js(
        f"Array.from(document.querySelector('.card-frame[data-cid=\"{cid}\"]').classList)"
        ".filter(function(c) { return c.indexOf('state-') === 0; }).join(' ')"
    )


def _toast(page) -> str:
    return page.run_js("document.getElementById('toast').textContent")


@pytest.fixture
def due_prompt(monkeypatch):
    """Stands in for the text prompt inside Anki's Set Due Date dialog: answers
    with `days`, or as a cancelled prompt while `days` is None."""
    class Prompt:
        days = None

    # Anki's dialog words its prompt through the global translator, which
    # Anki's startup sets.
    anki.lang.set_lang("en")
    monkeypatch.setattr(
        aqt.operations.scheduling, "getText",
        lambda **_kw: (Prompt.days or "", Prompt.days is not None),
    )
    return Prompt


def test_set_due_date_reschedules_the_card_and_undo_takes_it_back(
    tray, fake_mw, page, due_prompt
):
    col = fake_mw.col
    apple = col._test_cids["apple"]  # a new card

    _click_menu(page, tray, apple, "set_due")  # the prompt gets cancelled
    assert col.get_card(CardId(apple)).type == CARD_TYPE_NEW

    due_prompt.days = "3"
    _click_menu(page, tray, apple, "set_due")
    card = col.get_card(CardId(apple))
    assert (card.type, card.queue) == (CARD_TYPE_REV, QUEUE_TYPE_REV)
    assert card.due == col.sched.today + 3
    assert _state_class(page, apple) == "state-review-soon"
    assert _toast(page) == "Set due date of 1 card"
    assert col.undo_status().undo == "Set Due Date"

    actions.undo_redo(tray)
    card = col.get_card(CardId(apple))
    assert (card.type, card.queue) == (CARD_TYPE_NEW, QUEUE_TYPE_NEW)


def test_a_bulk_set_due_date_keeps_the_selection_when_cancelled(
    tray, fake_mw, page, due_prompt
):
    col = fake_mw.col
    apple = col._test_cids["apple"]
    page.run_js(f"toggleSelect(document.querySelector('[data-cid=\"{apple}\"]')); true")

    tray._on_bridge_cmd(f"bulk:set_due:{apple}")
    page.pump_bridge(tray)
    assert page.run_js("_selected.size") == 1

    due_prompt.days = "0"
    tray._on_bridge_cmd(f"bulk:set_due:{apple}")
    page.pump_bridge(tray)
    assert col.get_card(CardId(apple)).due == col.sched.today
    assert page.run_js("_selected.size") == 0


def test_review_now_makes_the_card_due_today(tray, fake_mw, page):
    col = fake_mw.col
    cherry = col._test_cids["cherry"]  # a review card due in 5 days
    assert _state_class(page, cherry) == "state-review-mid"

    _click_menu(page, tray, cherry, "review_now")
    assert col.get_card(CardId(cherry)).due == col.sched.today
    assert _state_class(page, cherry) == "state-review-due"
    assert _toast(page) == "1 card due now"


def test_forget_resets_the_card_to_new_and_undo_takes_it_back(tray, fake_mw, page):
    col = fake_mw.col
    cherry = col._test_cids["cherry"]

    _click_menu(page, tray, cherry, "forget")
    card = col.get_card(CardId(cherry))
    assert (card.type, card.queue) == (CARD_TYPE_NEW, QUEUE_TYPE_NEW)
    assert _state_class(page, cherry) == "state-new"
    assert _toast(page) == "Reset 1 card to new"

    actions.undo_redo(tray)
    assert col.get_card(CardId(cherry)).type == CARD_TYPE_REV


def test_reposition_moves_the_new_card_unless_the_prompt_is_cancelled(
    tray, fake_mw, page, monkeypatch
):
    col = fake_mw.col
    apple = col._test_cids["apple"]
    before = col.get_card(CardId(apple)).due
    answer = [(40, False)]
    monkeypatch.setattr(QInputDialog, "getInt", lambda *_a, **_kw: answer[0])

    _click_menu(page, tray, apple, "reposition")  # cancelled
    assert col.get_card(CardId(apple)).due == before

    answer[0] = (40, True)
    _click_menu(page, tray, apple, "reposition")
    assert col.get_card(CardId(apple)).due == 40
    assert _toast(page) == "Repositioned 1 card"


def test_bury_and_unbury_from_the_menu(tray, fake_mw, page):
    col = fake_mw.col
    apple = col._test_cids["apple"]

    _click_menu(page, tray, apple, "bury")
    assert col.get_card(CardId(apple)).queue == QUEUE_TYPE_MANUALLY_BURIED
    assert page.run_js(
        f"document.querySelector('.card-frame[data-cid=\"{apple}\"]').classList.contains('buried')"
    )

    _click_menu(page, tray, apple, "unbury")  # the refreshed menu offers Unbury
    assert col.get_card(CardId(apple)).queue == QUEUE_TYPE_NEW
    assert _toast(page) == "Unburied 1 card"
