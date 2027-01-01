"""Level-3 tests: on a tree above SECTION_DEFER_LIMIT an action on a card
updates that card where it stands, as on a small tree. No page is rendered,
whether the card is filled, still a placeholder, or in a section whose cards
are not on the page yet.

The limit is lowered (a module constant, monkeypatched) so that the sample
tree crosses it; most of its cards are the root deck's own, as in one big
deck with a few small subdecks.
"""
from __future__ import annotations

import pytest
from anki.cards import CardId

from conftest import add_basic_note, addon_module
from webview_harness import DomPage, js_str

builder_mod = addon_module("tray.builder")
actions = addon_module("tray.actions")

FILLERS = 150


@pytest.fixture
def large(qapp, tray, fake_mw, monkeypatch):
    """The sample tree with a pair of sibling cards and FILLERS more cards in
    the root deck, rendered above the defer limit, changed a minute ago."""
    col = fake_mw.col
    pair = col.new_note(col.models.by_name("Basic (and reversed card)"))
    pair["Front"], pair["Back"] = "pair front", "pair back"
    col.add_note(pair, col.decks.id("Parent"))
    col._test_pair = pair.card_ids()
    col._test_fillers = [
        add_basic_note(col, "Parent", f"filler {i}", "x").card_ids()[0]
        for i in range(FILLERS)
    ]
    col.db.execute("UPDATE cards SET mod = mod - 60")
    col.db.execute("UPDATE notes SET mod = mod - 60")
    monkeypatch.setattr(builder_mod, "SECTION_DEFER_LIMIT", 20)
    monkeypatch.setattr(actions, "confirm_delete", lambda parent, count: True)
    tray.refresh_tree()
    return tray


@pytest.fixture
def page(large):
    """The page in edit mode, its first cards filled, scrolled a little."""
    page = _open(large)
    yield page
    page.close()


def _open(tray) -> DomPage:
    page = DomPage(tray._web.page_html, height=240)
    page.wait_loaded()
    page.run_js("setEditMode(true); true")
    page.pump_bridge(tray)
    page.run_js("window.scrollTo(0, 40); true")
    page.pump_bridge(tray)
    return page


class Watch:
    """What must not change when one card is updated in place: the page, the
    nodes of other cards, and the scroll position."""

    def __init__(self, page, tray, others):
        self.page, self.tray = page, tray
        self.others = [str(c) for c in others]
        self.pages = len(tray._web.pages)
        page.run_js(
            f"window._kept = {self.others!r}.map(function(id) {{"
            " return unitEl(id); }); true"
        )
        self.scrolled = page.run_js("window.scrollY")
        assert self.scrolled > 0

    def assert_updated_in_place(self):
        assert len(self.tray._web.pages) == self.pages  # no page render
        assert self.page.run_js(
            f"{self.others!r}.every(function(id, i) {{"
            " return window._kept[i] !== null && window._kept[i] === unitEl(id); })"
        )
        assert self.page.run_js("window.scrollY") == self.scrolled


def _did(col, name: str) -> int:
    return col.decks.id_for_name(name)


def _click_menu(page, tray, cid: int, call: str) -> None:
    """Click the button of card *cid*'s menu whose handler starts with *call*."""
    selector = f'#menu-{cid} button[onclick^="{call}"]'
    page.run_js(f"document.querySelector({js_str(selector)}).click(); true")
    page.pump_bridge(tray)


def _has_class(page, cid: int, cls: str) -> bool:
    return page.run_js(f"unitEl({str(cid)!r}).classList.contains({cls!r})")


def _is_filled(page, cid: int) -> bool:
    return page.run_js(f"!!document.getElementById('card-{cid}')")


def _is_unit(page, cid: int) -> bool:
    return page.run_js(f"hasUnit({str(cid)!r})")


def _deck_of_node(page, cid: int):
    """The id of the section the node of unit *cid* is in, or None."""
    return page.run_js(
        f"(function() {{ var el = unitEl({str(cid)!r});"
        " var sec = el && el.closest('.deck-section');"
        " return sec ? Number(sec.getAttribute('data-deck-id')) : null; })()"
    )


def _header_counts(page, did: int) -> str:
    return page.run_js(
        f"document.querySelector('[data-deck-id=\"{did}\"] > .deck-header"
        " .card-count').textContent"
    )


def _is_mounted(page, did: int) -> bool:
    return page.run_js(
        f"!document.querySelector('.deck-cards.deferred[data-mount=\"{did}\"]')"
    )


def _scroll_to_section(page, tray, did: int) -> None:
    """Bring a section into view, which mounts and fills its cards."""
    page.run_js(
        f"document.querySelector('[data-deck-id=\"{did}\"]')"
        ".scrollIntoView(); true"
    )
    page.pump_bridge(tray)
    assert _is_mounted(page, did)


def test_the_tree_is_above_the_limit_with_far_sections_unmounted(page, large, fake_mw):
    """What the tests below start from."""
    col = fake_mw.col
    assert large._deferred
    assert _is_filled(page, col._test_cids["apple"])
    assert not _is_filled(page, col._test_fillers[-1])
    assert not _is_mounted(page, _did(col, "Parent::Alpha"))
    assert not _is_mounted(page, _did(col, "Parent::Beta"))


def test_suspending_a_filled_card_replaces_only_that_card(page, large, fake_mw):
    col = fake_mw.col
    apple, banana = col._test_cids["apple"], col._test_cids["banana"]
    watch = Watch(page, large, [banana, *col._test_fillers[:3]])

    _click_menu(page, large, apple, "cardAction(event,'suspend'")

    assert _has_class(page, apple, "suspended")
    assert _is_filled(page, apple)
    watch.assert_updated_in_place()


def test_suspending_a_card_of_a_mounted_section_updates_its_header(
    page, large, fake_mw
):
    col = fake_mw.col
    alpha = _did(col, "Parent::Alpha")
    cherry, date = col._test_cids["cherry"], col._test_cids["date"]
    _scroll_to_section(page, large, alpha)
    assert _header_counts(page, alpha) == "2 (0N 0L 1U 0D) cards"
    watch = Watch(page, large, [date])

    _click_menu(page, large, cherry, "cardAction(event,'suspend'")

    assert _has_class(page, cherry, "suspended")
    assert _header_counts(page, alpha) == "2 (0N 0L 0U 0D) cards"
    watch.assert_updated_in_place()


def test_suspending_an_unfilled_card_shows_it_suspended(page, large, fake_mw):
    col = fake_mw.col
    last = col._test_fillers[-1]
    watch = Watch(page, large, [col._test_cids["apple"], col._test_fillers[-2]])

    large._on_bridge_cmd(f"suspend:{last}")
    page.pump_bridge(large)

    assert _has_class(page, last, "suspended")
    watch.assert_updated_in_place()


def test_suspending_a_card_of_an_unmounted_section_updates_its_header(
    page, large, fake_mw
):
    col = fake_mw.col
    beta = _did(col, "Parent::Beta")
    elder = col._test_cids["elder"]
    assert _header_counts(page, beta) == "1 (1N 0L 0U 0D) cards"
    watch = Watch(page, large, [col._test_cids["apple"]])

    large._on_bridge_cmd(f"suspend:{elder}")
    # No card is built for a section that has none on the page.
    assert large._web.evals_matching("replaceCard(") == []
    page.pump_bridge(large)

    assert _header_counts(page, beta) == "1 (0N 0L 0U 0D) cards"
    assert not _is_mounted(page, beta)
    watch.assert_updated_in_place()
    _scroll_to_section(page, large, beta)
    assert _has_class(page, elder, "suspended")


def test_tagging_a_note_replaces_each_of_its_cards(page, large, fake_mw, monkeypatch):
    from aqt.qt import QInputDialog

    col = fake_mw.col
    first, second = col._test_pair
    monkeypatch.setattr(
        QInputDialog, "getText", staticmethod(lambda *a, **k: ("fresh", True))
    )
    watch = Watch(page, large, [col._test_cids["apple"], col._test_fillers[0]])

    _click_menu(page, large, first, "cardAction(event,'add_tag'")

    for cid in (first, second):
        assert page.run_js(
            f"document.querySelector('#card-{cid} .card-tag').textContent"
        ) == "fresh"
    watch.assert_updated_in_place()


def test_deleting_a_card_takes_only_that_card_off_the_page(page, large, fake_mw):
    col = fake_mw.col
    apple = col._test_cids["apple"]
    total = col.card_count()
    watch = Watch(page, large, [col._test_cids["banana"], col._test_fillers[0]])

    _click_menu(page, large, apple, "deleteCard(")

    assert not _is_unit(page, apple)
    assert page.run_js(f"unitEl({str(apple)!r})") is None
    assert large.title == f"Parent  ({total - 1} cards)"
    watch.assert_updated_in_place()


def test_moving_a_card_into_a_mounted_section_moves_its_node(page, large, fake_mw):
    col = fake_mw.col
    alpha = _did(col, "Parent::Alpha")
    apple = col._test_cids["apple"]
    _scroll_to_section(page, large, alpha)
    page.run_js("window.scrollTo(0, 40); true")
    page.pump_bridge(large)
    watch = Watch(page, large, [col._test_cids["banana"], col._test_cids["cherry"]])

    large._on_bridge_cmd(f"move_cards:{alpha}:{apple}")
    page.pump_bridge(large)

    assert _deck_of_node(page, apple) == alpha
    assert _header_counts(page, alpha).startswith("3 ")
    watch.assert_updated_in_place()


def test_moving_a_card_into_an_unmounted_section_takes_it_off_the_page(
    page, large, fake_mw
):
    col = fake_mw.col
    beta = _did(col, "Parent::Beta")
    apple = col._test_cids["apple"]
    watch = Watch(page, large, [col._test_cids["banana"]])

    large._on_bridge_cmd(f"move_cards:{beta}:{apple}")
    page.pump_bridge(large)

    assert not _is_unit(page, apple)
    assert page.run_js(f"unitEl({str(apple)!r})") is None
    assert _header_counts(page, beta).startswith("2 ")
    assert not _is_mounted(page, beta)
    watch.assert_updated_in_place()
    _scroll_to_section(page, large, beta)
    assert _deck_of_node(page, apple) == beta
    assert page.run_js(f"unitIds().filter(function(id) {{"
                       f" return id === {str(apple)!r}; }}).length") == 1


def test_moving_a_card_out_of_an_unmounted_section_shows_it_in_the_mounted_one(
    page, large, fake_mw
):
    col = fake_mw.col
    alpha, beta = _did(col, "Parent::Alpha"), _did(col, "Parent::Beta")
    elder = col._test_cids["elder"]
    # Alpha in view takes the top of Beta's header into the mount margin too:
    # a collapsed section is not mounted however near it is.
    large._on_bridge_cmd(f"set_collapsed:{beta}:1")
    large.refresh_tree()
    again = _open(large)
    try:
        _scroll_to_section(again, large, alpha)
        assert not _is_mounted(again, beta)
        watch = Watch(again, large, [col._test_cids["apple"]])

        large._on_bridge_cmd(f"move_cards:{alpha}:{elder}")
        again.pump_bridge(large)

        assert col.get_card(CardId(elder)).did == alpha
        assert _deck_of_node(again, elder) == alpha
        assert _header_counts(again, alpha).startswith("3 ")
        assert _header_counts(again, beta).startswith("0 ")
        watch.assert_updated_in_place()
    finally:
        again.close()


def _add_card_from_outside(col, deck: str) -> int:
    """Add a card as Anki's Add dialog does: an op the tray did not start."""
    from types import SimpleNamespace

    from aqt import gui_hooks

    cid = add_basic_note(col, deck, "fig roll", "x").card_ids()[0]
    gui_hooks.operation_did_execute(
        SimpleNamespace(card=True, note=True, deck=False, notetype=False,
                        study_queues=False),
        None,
    )
    return cid


def test_a_card_added_to_a_mounted_section_appears_there(page, large, fake_mw):
    col = fake_mw.col
    alpha = _did(col, "Parent::Alpha")
    _scroll_to_section(page, large, alpha)
    watch = Watch(page, large, [col._test_cids["apple"]])

    added = _add_card_from_outside(col, "Parent::Alpha")
    page.pump_bridge(large)

    assert _deck_of_node(page, added) == alpha
    assert _header_counts(page, alpha).startswith("3 ")
    watch.assert_updated_in_place()


def test_a_card_added_to_an_unmounted_section_comes_with_its_cards(
    page, large, fake_mw
):
    col = fake_mw.col
    beta = _did(col, "Parent::Beta")
    watch = Watch(page, large, [col._test_cids["apple"]])

    added = _add_card_from_outside(col, "Parent::Beta")
    page.pump_bridge(large)

    assert _header_counts(page, beta).startswith("2 ")
    assert not _is_mounted(page, beta)
    watch.assert_updated_in_place()
    _scroll_to_section(page, large, beta)
    assert _deck_of_node(page, added) == beta
