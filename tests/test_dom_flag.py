"""Level-3 tests: flagging cards updates those cards where they stand. Anki
leaves a card's mod time alone when it sets a flag, so the tray cannot find
the card by what changed since the page was rendered.
"""
from __future__ import annotations

import pytest
from anki.cards import CardId

from conftest import addon_module
from webview_harness import DomPage

actions = addon_module("tray.actions")


@pytest.fixture
def page(qapp, tray, fake_mw):
    """The tray's page in edit mode with its cards filled, over cards that
    were last changed a minute before it was rendered, and short enough to
    scroll."""
    col = fake_mw.col
    col.db.execute("UPDATE cards SET mod = mod - 60")
    col.db.execute("UPDATE notes SET mod = mod - 60")
    tray.refresh_tree()
    page = DomPage(tray._web.page_html, height=240)
    page.wait_loaded()
    page.run_js("setEditMode(true); true")
    page.pump_bridge(tray)
    yield page
    page.close()


def _flag_shown(page, cid: int):
    """The title of the flag dot on card *cid*, or None without one."""
    return page.run_js(
        f"(function() {{ var dot = document.querySelector("
        f"'.card-frame[data-cid=\"{cid}\"] .card-flag');"
        " return dot ? dot.title : null; })()"
    )


def _keep_nodes(page, cids) -> None:
    page.run_js(
        f"window._kept = {[str(c) for c in cids]!r}.map(function(cid) {{"
        " return document.getElementById('card-' + cid); }); true"
    )


def _kept_nodes_are_still_the_cards(page, cids) -> bool:
    return page.run_js(
        f"{[str(c) for c in cids]!r}.every(function(cid, i) {{"
        " return window._kept[i] !== null"
        " && window._kept[i] === document.getElementById('card-' + cid); })"
    )


def test_flagging_a_card_from_its_menu_replaces_only_that_card(
    page, tray, fake_mw
):
    col = fake_mw.col
    cids = col._test_cids
    apple = cids["apple"]
    others = [cid for name, cid in cids.items() if name != "apple"]
    _keep_nodes(page, others)
    page.run_js("window.scrollTo(0, 60); true")
    page.pump_bridge(tray)  # the page reports where it is
    scrolled = page.run_js("window.scrollY")
    assert scrolled > 0
    pages_before = len(tray._web.pages)

    page.run_js(
        f"document.querySelector('#menu-{apple} button[onclick*=\"flag_3\"]')"
        ".click(); true"
    )
    page.pump_bridge(tray)

    assert col.get_card(CardId(apple)).user_flag() == 3
    assert _flag_shown(page, apple) == "Flag 3"
    assert len(tray._web.pages) == pages_before  # no page render
    assert _kept_nodes_are_still_the_cards(page, others)
    assert page.run_js("window.scrollY") == scrolled


def test_flagging_a_selection_replaces_only_the_selected_cards(
    page, tray, fake_mw
):
    col = fake_mw.col
    cids = col._test_cids
    picked = [cids["apple"], cids["cherry"]]
    others = [cid for cid in cids.values() if cid not in picked]
    _keep_nodes(page, others)
    pages_before = len(tray._web.pages)

    page.run_js(f"selectUnits({[str(c) for c in picked]!r}); true")
    page.run_js(
        "document.querySelector('#selection-bar button[onclick*=\"flag_4\"]')"
        ".click(); true"
    )
    page.pump_bridge(tray)

    assert [_flag_shown(page, cid) for cid in picked] == ["Flag 4", "Flag 4"]
    assert len(tray._web.pages) == pages_before
    assert _kept_nodes_are_still_the_cards(page, others)


def test_undoing_a_flag_takes_it_off_the_page(page, tray, fake_mw):
    """Undo puts the old row back, mod time included, and names no card: the
    tray renders the page again."""
    apple = fake_mw.col._test_cids["apple"]
    tray._on_bridge_cmd(f"flag_3:{apple}")
    page.pump_bridge(tray)
    assert _flag_shown(page, apple) == "Flag 3"
    pages_before = len(tray._web.pages)

    actions.undo_redo(tray)

    assert len(tray._web.pages) == pages_before + 1
    again = DomPage(tray._web.page_html)
    try:
        again.wait_loaded()
        again.pump_bridge(tray)
        assert again.run_js(
            f"document.querySelectorAll('.card-frame[data-cid=\"{apple}\"]').length"
        ) == 1
        assert _flag_shown(again, apple) is None
    finally:
        again.close()
