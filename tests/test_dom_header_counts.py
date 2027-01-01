"""Level-3 tests: when a card is moved, deleted or added, the headers of the
decks that lost or gained it, and of the decks above those, show the new
counts. Every other header is left as it is: same node, same text.

    Parent            apple, banana
    ├── Alpha         cherry, date
    │   └── Deep      fig
    ├── Beta          elderberry
    └── Gamma         grape
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from aqt import gui_hooks

from conftest import add_basic_note, addon_module, deck_node
from webview_harness import DomPage

actions = addon_module("tray.actions")

DECKS = ("Alpha", "Alpha::Deep", "Beta", "Gamma")


@pytest.fixture
def page(qapp, tray, fake_mw, monkeypatch):
    col = fake_mw.col
    col._test_cids["fig"] = add_basic_note(
        col, "Parent::Alpha::Deep", "fig tart", "x"
    ).card_ids()[0]
    col._test_cids["grape"] = add_basic_note(
        col, "Parent::Gamma", "grape jelly", "x"
    ).card_ids()[0]
    monkeypatch.setattr(actions, "confirm_delete", lambda parent, count: True)
    # Last changed a minute ago: an op is then seen to change its own cards.
    col.db.execute("UPDATE cards SET mod = mod - 60")
    col.db.execute("UPDATE notes SET mod = mod - 60")
    tray.set_deck_tree(deck_node(col, "Parent"), "Parent")
    page = DomPage(tray._web.page_html)
    page.wait_loaded()
    page.pump_bridge(tray)
    page.run_js(
        "window._headers = {}; document.querySelectorAll('.deck-section')"
        ".forEach(function(sec) { window._headers[sec.dataset.deckId] ="
        " sec.querySelector(':scope > .deck-header .card-count'); }); true"
    )
    yield page
    page.close()


def _did(col, name: str) -> int:
    return col.decks.id_for_name(f"Parent::{name}")


def _counts(page, col) -> dict[str, str]:
    """The count text of every section header, by deck name below Parent."""
    return {
        name: page.run_js(
            f"document.querySelector('[data-deck-id=\"{_did(col, name)}\"]"
            " > .deck-header .card-count').textContent"
        )
        for name in DECKS
    }


def _untouched(page, col) -> set[str]:
    """The decks whose header still shows the count node it was built with."""
    return {
        name for name in DECKS
        if page.run_js(
            f"window._headers[{_did(col, name)}] === document.querySelector("
            f"'[data-deck-id=\"{_did(col, name)}\"] > .deck-header .card-count')"
        )
    }


def test_the_sample_tree_counts(page, fake_mw):
    """What the tests below start from."""
    assert _counts(page, fake_mw.col) == {
        "Alpha": "3 (1N 0L 1U 0D) cards",
        "Alpha::Deep": "1 (1N 0L 0U 0D) cards",
        "Beta": "1 (1N 0L 0U 0D) cards",
        "Gamma": "1 (1N 0L 0U 0D) cards",
    }


def test_a_move_recounts_both_decks_and_nothing_else(page, tray, fake_mw):
    col = fake_mw.col
    tray._on_bridge_cmd(f"move_cards:{_did(col, 'Beta')}:{col._test_cids['cherry']}")
    page.pump_bridge(tray)

    assert _counts(page, col) == {
        "Alpha": "2 (1N 0L 0U 0D) cards",
        "Alpha::Deep": "1 (1N 0L 0U 0D) cards",
        "Beta": "2 (1N 0L 1U 0D) cards",
        "Gamma": "1 (1N 0L 0U 0D) cards",
    }
    assert _untouched(page, col) == {"Alpha::Deep", "Gamma"}


def test_a_move_into_a_nested_deck_recounts_the_decks_above_it(page, tray, fake_mw):
    col = fake_mw.col
    tray._on_bridge_cmd(
        f"move_cards:{_did(col, 'Alpha::Deep')}:{col._test_cids['elder']}"
    )
    page.pump_bridge(tray)

    assert _counts(page, col) == {
        "Alpha": "4 (2N 0L 1U 0D) cards",
        "Alpha::Deep": "2 (2N 0L 0U 0D) cards",
        "Beta": "0 (0N 0L 0U 0D) cards",
        "Gamma": "1 (1N 0L 0U 0D) cards",
    }
    assert _untouched(page, col) == {"Gamma"}


def test_deleting_a_nested_card_recounts_its_deck_and_the_decks_above(
    page, tray, fake_mw
):
    col = fake_mw.col
    tray._on_bridge_cmd(f"delete_card:{col._test_cids['fig']}")
    page.pump_bridge(tray)

    assert _counts(page, col) == {
        "Alpha": "2 (0N 0L 1U 0D) cards",
        "Alpha::Deep": "0 (0N 0L 0U 0D) cards",
        "Beta": "1 (1N 0L 0U 0D) cards",
        "Gamma": "1 (1N 0L 0U 0D) cards",
    }
    assert _untouched(page, col) == {"Beta", "Gamma"}


def test_deleting_a_card_of_the_root_deck_changes_the_title_only(
    page, tray, fake_mw
):
    col = fake_mw.col
    assert tray.title == "Parent  (7 cards)"
    tray._on_bridge_cmd(f"delete_card:{col._test_cids['apple']}")
    page.pump_bridge(tray)

    assert tray.title == "Parent  (6 cards)"
    assert _untouched(page, col) == set(DECKS)


def test_a_card_added_from_outside_is_counted_in_its_deck(page, tray, fake_mw):
    col = fake_mw.col
    add_basic_note(col, "Parent::Alpha::Deep", "honey cake", "x")
    gui_hooks.operation_did_execute(
        SimpleNamespace(card=True, note=True, deck=False, notetype=False,
                        study_queues=False),
        None,
    )
    page.pump_bridge(tray)

    assert _counts(page, col) == {
        "Alpha": "4 (2N 0L 1U 0D) cards",
        "Alpha::Deep": "2 (2N 0L 0U 0D) cards",
        "Beta": "1 (1N 0L 0U 0D) cards",
        "Gamma": "1 (1N 0L 0U 0D) cards",
    }
    assert _untouched(page, col) == {"Beta", "Gamma"}
