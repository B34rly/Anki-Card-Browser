"""Level-3 DOM tests: the page's unit order (web/js/35_units.js).

Which units a page has, and in what order, is data the page holds beside the
DOM. The tests read it the way a user meets it: the ids select-all and a
shift-click range hand to the bridge, and the unit the detail overlay steps to.
"""
from __future__ import annotations

from contextlib import contextmanager

import pytest

from conftest import add_basic_note, addon_module, deck_node, make_tray
from webview_harness import DomPage, js_str

builder_mod = addon_module("tray.builder")

CHUNK = 3


@pytest.fixture
def big_tray(fake_mw, fake_webview_cls, monkeypatch):
    """Deck Big with subdecks One and Two: 7 cards, so 3 chunks, in each."""
    monkeypatch.setattr(builder_mod, "CHUNK_UNITS", CHUNK)
    for deck in ("Big::One", "Big::Two"):
        for i in range(7):
            add_basic_note(fake_mw.col, deck, f"{deck} card {i}", "x")
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.set_deck_tree(deck_node(fake_mw.col, "Big"), "Big")
    yield tray
    tray.cleanup()


@contextmanager
def _open_page(tray, **kwargs):
    page = DomPage(tray._web.page_html, **kwargs)
    try:
        page.wait_loaded()
        yield page
    finally:
        page.close()


def _replay_evals(page, tray) -> None:
    for js in tray._web.evals:
        page.run_js(js + "; true")
    tray._web.evals.clear()


def _did(col, name: str) -> int:
    return col.decks.id_for_name(name)


def _cids(col, name: str) -> list[int]:
    return list(col.decks.cids(_did(col, name)))


def _add_pair(col, deck: str, front: str) -> list[int]:
    """Add a note with two cards; returns their ids."""
    note = col.new_note(col.models.by_name("Basic (and reversed card)"))
    note["Front"] = front
    note["Back"] = "back"
    col.add_note(note, col.decks.id(deck))
    return list(note.card_ids())


def _sent_selection(page) -> list[int]:
    """The selection, as the bar's Suspend button hands it to the bridge."""
    page.drain_pycmds()
    page.run_js("document.querySelector('#selection-bar .sel-btn').click(); true")
    sent = [c for c in page.drain_pycmds() if c.startswith("bulk:suspend:")]
    return [int(i) for i in sent[0].split(":", 2)[2].split(",")] if sent else []


def _page_order(page) -> list[int]:
    """Every visible unit in page order: what select-all selects."""
    page.run_js("setEditMode(true); clearSelection(); selectAll(); true")
    order = _sent_selection(page)
    page.run_js("clearSelection(); true")
    return order


def _overlay_step(page, cid: int, step: int = 1) -> int | None:
    """The unit the open detail of *cid* steps to, or None at an end."""
    page.run_js(f"showCardDetail('<p>x</p>', {cid}, false); true")
    page.drain_pycmds()
    page.run_js(f"overlayNav({step}); true")
    asked = [c for c in page.drain_pycmds() if c.startswith("card_detail:")]
    return int(asked[0].split(":")[1]) if asked else None


def _click(page, cid: int, **mods) -> None:
    page.run_js(
        f"document.querySelector('[data-cid=\"{cid}\"]').dispatchEvent("
        f"new MouseEvent('click', {js_str(dict(mods, bubbles=True))})); true"
    )


def _drop_chunk(page, did: int, index: int) -> None:
    """Take one chunk of a deck, nodes and all, out of the document."""
    page.run_js(
        f"document.querySelectorAll('[data-deck-id=\"{did}\"] .card-chunk')"
        f"[{index}].remove(); true"
    )


# ── Order does not come from the nodes ──


def test_range_and_select_all_cover_units_without_filled_or_present_nodes(
    big_tray, fake_mw
):
    """Only the two clicked cards are filled; between them lie placeholders, a
    chunk boundary, a section boundary, and a chunk with no nodes at all."""
    col = fake_mw.col
    one, two = _cids(col, "Big::One"), _cids(col, "Big::Two")
    with _open_page(big_tray) as page:
        big_tray._web.evals.clear()
        big_tray._on_bridge_cmd(f"lazy_load:{one[1]},{two[5]}")
        _replay_evals(page, big_tray)
        assert page.run_js(
            "document.querySelectorAll('.card-frame:not(.card-placeholder)').length"
        ) == 2
        _drop_chunk(page, _did(col, "Big::One"), 1)
        assert page.run_js(f"document.querySelector('[data-lazy=\"{one[4]}\"]')") is None

        page.run_js("setEditMode(true); true")
        _click(page, one[1], ctrlKey=True)
        _click(page, two[5], shiftKey=True)
        assert _sent_selection(page) == one[1:] + two[:6]
        assert page.run_js("document.getElementById('selection-count').textContent") \
            == "12 selected"
        # The nodes that exist are marked, placeholders included.
        assert page.run_js("document.querySelectorAll('.selected').length") == 12 - CHUNK

        assert _page_order(page) == one + two


def test_updates_for_a_unit_without_a_node_change_nothing(big_tray, fake_mw):
    """Python fills, replaces and removes a card whose chunk is not in the
    document: the page keeps its nodes and its order, and nothing throws."""
    col = fake_mw.col
    one = _cids(col, "Big::One")
    absent = one[4]
    with _open_page(big_tray, connected=False) as page:
        _drop_chunk(page, _did(col, "Big::One"), 1)
        order = _page_order(page)
        nodes = page.run_js("document.querySelector('.deck-section').outerHTML")
        big_tray._web.evals.clear()
        big_tray._on_bridge_cmd(f"lazy_load:{absent}")
        fill = big_tray._web.evals_matching("fillCards(")
        assert fill
        html = fill[0][len("fillCards("):-1]
        for call in (
            fill[0],
            f"replaceCard({absent}, {html}[{absent}])",
            f"removeCard({absent})",
        ):
            outcome = page.run_js(
                f"(function() {{ try {{ {call}; return 'done'; }}"
                " catch (e) { return String(e); } })()"
            )
            assert outcome == "done"
        assert page.run_js("document.querySelector('.deck-section').outerHTML") == nodes
        assert _page_order(page) == order


def test_overlay_steps_through_units_without_nodes(big_tray, fake_mw):
    col = fake_mw.col
    one, two = _cids(col, "Big::One"), _cids(col, "Big::Two")
    with _open_page(big_tray) as page:
        _drop_chunk(page, _did(col, "Big::One"), 1)
        assert _overlay_step(page, one[2]) == one[3]
        assert _overlay_step(page, one[3]) == one[4]
        assert _overlay_step(page, one[6], -1) == one[5]
        assert _overlay_step(page, one[6]) == two[0]
        assert _overlay_step(page, one[0], -1) is None
        assert _overlay_step(page, two[6]) is None


def test_collapsed_section_is_stepped_into_by_the_overlay_but_not_by_arrows(
    big_tray, fake_mw
):
    col = fake_mw.col
    one, two = _cids(col, "Big::One"), _cids(col, "Big::Two")
    with _open_page(big_tray) as page:
        page.run_js(f"toggleSection({_did(col, 'Big::Two')}); true")
        page.run_js(
            f"_kbSetFocus(document.querySelector('[data-lazy=\"{one[5]}\"]')); true"
        )
        for expected in (one[6], one[6]):
            page.run_js(
                "document.dispatchEvent(new KeyboardEvent('keydown',"
                " {key: 'ArrowRight', bubbles: true, cancelable: true})); true"
            )
            assert int(page.run_js("_kbFocusId")) == expected
        assert _overlay_step(page, one[6]) == two[0]
        assert _page_order(page) == one


# ── The order follows every change to the page ──


def test_moved_unit_takes_its_place_in_the_order(big_tray, fake_mw):
    col = fake_mw.col
    one, two = _did(col, "Big::One"), _did(col, "Big::Two")
    moved = _cids(col, "Big::Two")[5]
    with _open_page(big_tray) as page:
        # Sorted by id, the card lands after One's cards, then returns to the
        # middle of its old deck.
        for target in (one, two):
            big_tray._web.evals.clear()
            big_tray._on_bridge_cmd(f"move_cards:{target}:{moved}")
            assert big_tray._web.evals_matching("moveUnit(")
            _replay_evals(page, big_tray)
            expected = _cids(col, "Big::One") + _cids(col, "Big::Two")
            assert _page_order(page) == expected
            at = expected.index(moved)
            assert _overlay_step(page, moved) == expected[at + 1]
            assert _overlay_step(page, moved, -1) == expected[at - 1]


def test_moved_note_group_takes_its_place_in_the_order(big_tray, fake_mw):
    col = fake_mw.col
    pair = _add_pair(col, "Big::One", "pair")
    big_tray.display_mode = "notes"
    big_tray.set_deck_tree(deck_node(col, "Big"), "Big")
    with _open_page(big_tray) as page:
        big_tray._web.evals.clear()
        big_tray._on_bridge_cmd(f"move_cards:{_did(col, 'Big::Two')}:{pair[0]}")
        assert big_tray._web.evals_matching(f'moveUnit({pair[0]}, "group"')
        _replay_evals(page, big_tray)
        assert _page_order(page) == (
            _cids(col, "Big::One") + _cids(col, "Big::Two")[:7] + [pair[0]]
        )


def test_removed_unit_leaves_the_order(big_tray, fake_mw):
    col = fake_mw.col
    gone = _cids(col, "Big::One")[3]
    with _open_page(big_tray) as page:
        big_tray._web.evals.clear()
        col.remove_notes_by_card([gone])
        big_tray.sync_external_changes(col)
        assert big_tray._web.evals_matching(f"removeCard({gone})")
        _replay_evals(page, big_tray)
        one = _cids(col, "Big::One")
        assert gone not in one
        assert _page_order(page) == one + _cids(col, "Big::Two")
        assert _overlay_step(page, one[2]) == one[3]


def test_rebuilt_section_brings_its_order(big_tray, fake_mw):
    """An added card rebuilds its section; the sections around it keep theirs."""
    col = fake_mw.col
    with _open_page(big_tray) as page:
        big_tray._web.evals.clear()
        added = add_basic_note(col, "Big::One", "new", "x").card_ids()[0]
        big_tray.sync_external_changes(col)
        assert big_tray._web.evals_matching("replaceSection(")
        _replay_evals(page, big_tray)
        one, two = _cids(col, "Big::One"), _cids(col, "Big::Two")
        assert one[-1] == added
        assert _page_order(page) == one + two
        assert _overlay_step(page, added) == two[0]
        assert _overlay_step(page, added, -1) == one[-2]


def test_section_mounted_later_joins_the_order(big_tray, fake_mw, monkeypatch):
    col = fake_mw.col
    monkeypatch.setattr(builder_mod, "SECTION_DEFER_LIMIT", 2)
    big_tray.refresh_tree()
    with _open_page(big_tray, connected=False) as page:
        assert page.run_js("document.querySelectorAll('.deck-cards.deferred').length") == 2
        assert page.run_js("setEditMode(true); selectAll(); _selected.size") == 0
        page.connect_bridge()
        big_tray._web.evals.clear()
        handled = page.pump_bridge(big_tray)
        assert sum(c.startswith("mount_section:") for c in handled) == 2
        one, two = _cids(col, "Big::One"), _cids(col, "Big::Two")
        assert _page_order(page) == one + two
        assert _overlay_step(page, one[6]) == two[0]


def test_filtered_page_orders_only_the_matches(big_tray, fake_mw):
    col = fake_mw.col
    big_tray.set_filters(search_text="card 3")
    with _open_page(big_tray) as page:
        matches = [_cids(col, "Big::One")[3], _cids(col, "Big::Two")[3]]
        assert _page_order(page) == matches
        assert _overlay_step(page, matches[0]) == matches[1]
        assert _overlay_step(page, matches[1]) is None


def test_all_decks_page_orders_deck_after_deck(big_tray, fake_mw):
    col = fake_mw.col
    big_tray.set_deck_tree(col.decks.deck_tree(), "All decks")
    with _open_page(big_tray) as page:
        expected = [
            cid
            for name in ("Big::One", "Big::Two", "Parent", "Parent::Alpha", "Parent::Beta")
            for cid in _cids(col, name)
        ]
        assert _page_order(page) == expected


def test_table_orders_rows_as_sorted(big_tray, fake_mw):
    col = fake_mw.col
    big_tray.set_table_view(True, persist=False)
    big_tray.set_filters(sort_key="sort_field", sort_reverse=True)
    with _open_page(big_tray) as page:
        rows = [
            int(i) for i in page.run_js(
                "Array.from(document.querySelectorAll('.card-row'))"
                ".map(function(r) { return r.getAttribute('data-cid'); })"
            )
        ]
        everything = _cids(col, "Big::One") + _cids(col, "Big::Two")
        assert rows == everything[::-1]
        assert _page_order(page) == rows
        assert _overlay_step(page, rows[0]) == rows[1]


# ── Notes view: a note group is one unit ──


def test_notes_view_orders_one_unit_per_note(big_tray, fake_mw):
    col = fake_mw.col
    pair = _add_pair(col, "Big::One", "pair")
    singles = _cids(col, "Big::One")[:7]
    big_tray.display_mode = "notes"
    big_tray.set_deck_tree(deck_node(col, "Big"), "Big")
    with _open_page(big_tray) as page:
        assert _page_order(page) == singles + [pair[0]] + _cids(col, "Big::Two")
        # Stepping onto the group asks for what Python answers with the note
        # detail, as a placeholder and as the filled group.
        for filled in (False, True):
            if filled:
                big_tray._web.evals.clear()
                big_tray._on_bridge_cmd(f"lazy_load:{pair[0]}")
                _replay_evals(page, big_tray)
            assert page.run_js(
                f"document.querySelector('.note-group[data-group-lead=\"{pair[0]}\"]')"
                " !== null"
            ) is filled
            assert _overlay_step(page, singles[-1]) == pair[0]
            big_tray._on_bridge_cmd(f"card_detail:{pair[0]}")
            assert big_tray._open_detail == ("note", pair[0])

    big_tray.display_mode = "cards"
    big_tray.set_deck_tree(deck_node(col, "Big"), "Big")
    with _open_page(big_tray) as page:
        assert _page_order(page) == singles + pair + _cids(col, "Big::Two")


def test_removing_a_card_inside_a_note_group_keeps_the_group_in_the_order(
    big_tray, fake_mw
):
    col = fake_mw.col
    pair = _add_pair(col, "Big::One", "pair")
    big_tray.display_mode = "notes"
    big_tray.set_deck_tree(deck_node(col, "Big"), "Big")
    with _open_page(big_tray) as page:
        big_tray._web.evals.clear()
        page.pump_bridge(big_tray)
        big_tray._on_bridge_cmd(f"lazy_load_note_cards:{pair[0]},{pair[1]}")
        _replay_evals(page, big_tray)
        inner = f"document.querySelectorAll('.note-cards-body [data-cid=\"{pair[0]}\"]').length"
        assert page.run_js(inner) == 1
        before = _page_order(page)
        assert pair[0] in before

        page.run_js(f"removeCard({pair[0]}); true")
        assert page.run_js(inner) == 0
        assert _page_order(page) == before
