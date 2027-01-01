"""Level-3 DOM tests: a deck's cards laid out in several chunks (CHUNK_UNITS).

The chunks are a layout detail: order, selection, navigation, moves and
scrolling have to work across their boundaries as if the deck were one grid.
"""
from __future__ import annotations

from contextlib import contextmanager

import pytest

from conftest import add_basic_note, addon_module, deck_node, make_tray
from webview_harness import DomPage, js_str, spin

builder_mod = addon_module("tray.builder")

CHUNK = 3
TALL = "<br>".join(["line"] * 15)


@pytest.fixture
def chunked_tray(fake_mw, fake_webview_cls, monkeypatch):
    """Deck Big with subdecks One and Two: 7 cards, so 3 chunks, in each."""
    monkeypatch.setattr(builder_mod, "CHUNK_UNITS", CHUNK)
    for deck in ("Big::One", "Big::Two"):
        for i in range(7):
            add_basic_note(fake_mw.col, deck, f"{deck} {i}", TALL if i == 4 else "x")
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


def _chunks(page, did: int) -> list[list[int]]:
    """The unit ids in each chunk of a deck section, in document order."""
    ids = page.run_js(
        f"""Array.from(document.querySelectorAll(
            '[data-deck-id="{did}"] > .deck-body > .deck-cards > *'
        )).map(function(chunk) {{ return Array.from(chunk.children).map(_selId); }})"""
    )
    return [[int(i) for i in chunk] for chunk in ids]


def _flat(chunks: list[list[int]]) -> list[int]:
    return [cid for chunk in chunks for cid in chunk]


def _unit(cid: int) -> str:
    return (
        f"document.querySelector('[data-cid=\"{cid}\"], [data-group-lead=\"{cid}\"],"
        f" [data-lazy=\"{cid}\"]')"
    )


def _press(page, key: str) -> None:
    page.run_js(
        "document.dispatchEvent(new KeyboardEvent('keydown', "
        f"{{key: {js_str(key)}, bubbles: true, cancelable: true}})); true"
    )


# ── Order and layout ──


def test_cards_keep_deck_order_across_stacked_chunks(chunked_tray, fake_mw):
    col = fake_mw.col
    did = _did(col, "Big::One")
    with _open_page(chunked_tray) as page:
        chunked_tray._web.evals.clear()
        page.pump_bridge(chunked_tray)
        chunks = _chunks(page, did)
        assert [len(c) for c in chunks] == [3, 3, 1]
        assert _flat(chunks) == _cids(col, "Big::One")
        # Chunk boxes overlap where a chunk ends ragged (48_interlock.js); what
        # is seen is that no cards do, and that every later chunk starts right
        # under a card of an earlier one.
        overlapping, resting, row_gap = page.run_js(
            f"""(function() {{
                var chunks = Array.from(document.querySelectorAll(
                    '[data-deck-id="{did}"] .card-chunk'));
                var boxes = chunks.map(function(c) {{
                    return Array.from(c.children).map(function(u) {{
                        return u.getBoundingClientRect();
                    }});
                }});
                function sideBySide(a, b) {{ return a.left < b.right && b.left < a.right; }}
                var all = [].concat.apply([], boxes), overlapping = 0;
                all.forEach(function(a, i) {{
                    all.slice(i + 1).forEach(function(b) {{
                        if (sideBySide(a, b) && a.top < b.bottom && b.top < a.bottom) {{
                            overlapping++;
                        }}
                    }});
                }});
                var resting = boxes.slice(1).map(function(units, i) {{
                    var top = units.reduce(function(a, b) {{ return b.top < a.top ? b : a; }});
                    var earlier = [].concat.apply([], boxes.slice(0, i + 1));
                    return Math.min.apply(null, earlier.filter(function(e) {{
                        return sideBySide(e, top) && e.bottom <= top.top;
                    }}).map(function(e) {{ return top.top - e.bottom; }}));
                }});
                return [overlapping, resting,
                        parseFloat(getComputedStyle(chunks[0]).rowGap)];
            }})()"""
        )
        assert row_gap > 0
        assert overlapping == 0
        assert resting == pytest.approx([row_gap, row_gap])


def test_filling_a_card_leaves_other_chunks_alone(chunked_tray, fake_mw):
    """The tall fifth card lands in the second chunk: the cards above it stay
    where they are, and nothing outside its chunk is laid out again."""
    cids = _cids(fake_mw.col, "Big::One")
    first, tall = cids[0], cids[4]
    # Too short for the page, so that no scrollbar appears along with the fill.
    with _open_page(chunked_tray, connected=False, height=300) as page:
        page.run_js(
            f"""window._restyled = new Set();
            new MutationObserver(function(records) {{
                records.forEach(function(r) {{ _restyled.add(_selId(r.target)); }});
            }}).observe(document.querySelector('.deck-section'),
                {{attributes: true, attributeFilter: ['style'], subtree: true}});
            window._rect = function(el) {{
                var r = el.getBoundingClientRect();
                return [r.left, r.top, r.width, r.height];
            }};
            window._before = [_rect({_unit(first)}), _rect({_unit(tall)})]; true"""
        )
        chunked_tray._web.evals.clear()
        chunked_tray._on_bridge_cmd(f"lazy_load:{tall}")
        _replay_evals(page, chunked_tray)
        restyled = {int(i) for i in page.run_js("Array.from(_restyled)")}
        assert tall in restyled
        assert restyled <= set(cids[3:6])
        assert int(page.run_js(f"_selId({_unit(tall)})")) == tall
        before, after = page.run_js(
            f"[_before, [_rect({_unit(first)}), _rect({_unit(tall)})]]"
        )
        assert after[0] == before[0]
        assert after[1][3] > before[1][3]  # the fill did change its own chunk


def test_note_group_counts_as_one_unit(chunked_tray, fake_mw, monkeypatch):
    """A note's cards stay in one frame even when a chunk holds fewer units
    than the note has cards."""
    monkeypatch.setattr(builder_mod, "CHUNK_UNITS", 1)
    col = fake_mw.col
    groups = []
    for i in range(2):
        note = col.new_note(col.models.by_name("Basic (and reversed card)"))
        note["Front"], note["Back"] = f"front {i}", "back"
        col.add_note(note, col.decks.id("Pairs"))
        groups.append(set(note.card_ids()))
    chunked_tray.display_mode = "notes"
    chunked_tray.set_deck_tree(deck_node(col, "Pairs"), "Pairs")
    _assert_one_group_per_chunk(chunked_tray, groups, "2 (2N")


def test_image_occlusion_group_counts_as_one_unit(chunked_tray, fake_mw, monkeypatch):
    monkeypatch.setattr(builder_mod, "CHUNK_UNITS", 1)
    col = fake_mw.col
    col.add_image_occlusion_notetype()
    groups = []
    for _ in range(2):
        note = col.new_note(col.models.by_name("Image Occlusion"))
        note.fields[0] = "".join(
            "{{c%d::image-occlusion:rect:left=.%d:top=.1:width=.1:height=.1}}<br>" % (n, n)
            for n in (1, 2, 3)
        )
        note.fields[1] = '<img src="map.png">'
        col.add_note(note, col.decks.id("Maps"))
        groups.append(set(note.card_ids()))
    chunked_tray.set_deck_tree(deck_node(col, "Maps"), "Maps")
    _assert_one_group_per_chunk(chunked_tray, groups, "3 occlusion cards")


def _assert_one_group_per_chunk(tray, groups: list[set[int]], label: str) -> None:
    with _open_page(tray, connected=False) as page:
        chunks = page.run_js(
            "Array.from(document.querySelectorAll('.card-chunk')).map(function(c) {"
            " return [c.childElementCount, _selId(c.firstElementChild), c.textContent]; })"
        )
        assert len(chunks) == len(groups)
        for (units, lead, text), members in zip(chunks, groups):
            assert units == 1
            assert int(lead) in members
            assert label in text


# ── Selection and navigation ──


def test_selection_gestures_cross_chunks(chunked_tray, fake_mw):
    cids = _cids(fake_mw.col, "Big::One")
    with _open_page(chunked_tray, connected=False) as page:
        page.run_js(
            f"setEditMode(true); toggleSelect({_unit(cids[1])});"
            f" maybeSelect({{shiftKey: true}}, {_unit(cids[6])}); true"
        )
        marked = "Array.from(document.querySelectorAll('.selected')).map(_selId)"
        assert [int(i) for i in page.run_js(marked)] == cids[1:]

        page.run_js("clearSelection(); selectAll(); true")
        everything = cids + _cids(fake_mw.col, "Big::Two")
        assert [int(i) for i in page.run_js(marked)] == everything


def test_arrow_keys_cross_chunks(chunked_tray, fake_mw):
    cids = _cids(fake_mw.col, "Big::One")
    last_of_first, first_of_second = cids[CHUNK - 1], cids[CHUNK]
    with _open_page(chunked_tray, connected=False) as page:
        def focus_after(key: str, start: int) -> int:
            page.run_js(f"_kbSetFocus({_unit(start)}); true")
            _press(page, key)
            return int(page.run_js("_kbFocusId"))

        assert focus_after("ArrowRight", last_of_first) == first_of_second
        assert focus_after("ArrowLeft", first_of_second) == last_of_first
        # Three columns at this width: the same column one chunk down or up.
        assert focus_after("ArrowDown", cids[1]) == cids[CHUNK + 1]
        assert focus_after("ArrowUp", cids[CHUNK + 1]) == cids[1]


def test_overlay_navigation_crosses_chunks(chunked_tray, fake_mw):
    cids = _cids(fake_mw.col, "Big::One")
    last_of_first, first_of_second = cids[CHUNK - 1], cids[CHUNK]
    with _open_page(chunked_tray) as page:
        for start, step, expected in (
            (last_of_first, 1, first_of_second),
            (first_of_second, -1, last_of_first),
        ):
            page.run_js(f"showCardDetail('<p>x</p>', {start}, false); true")
            page.drain_pycmds()
            page.run_js(f"overlayNav({step}); true")
            assert f"card_detail:{expected}" in page.drain_pycmds()


# ── Targeted updates ──


def test_moved_card_lands_in_order_inside_a_later_chunk(chunked_tray, fake_mw):
    col = fake_mw.col
    one, two = _did(col, "Big::One"), _did(col, "Big::Two")
    moved = _cids(col, "Big::Two")[5]
    # Sorted by id, the card returns to the middle of its old deck.
    with _open_page(chunked_tray, connected=False) as page:
        for target in (one, two):
            chunked_tray._web.evals.clear()
            chunked_tray._on_bridge_cmd(f"move_cards:{target}:{moved}")
            assert not chunked_tray._web.evals_matching("replaceSection(")
            _replay_evals(page, chunked_tray)
            for name, did in (("Big::One", one), ("Big::Two", two)):
                assert _flat(_chunks(page, did)) == _cids(col, name)


def test_moving_cards_one_by_one_keeps_chunks_bounded(chunked_tray, fake_mw):
    """Every card of One lands ahead of Two's first card, all in one chunk: it
    splits before it grows past twice the built size, and One keeps no empty
    chunks."""
    col = fake_mw.col
    one, two = _did(col, "Big::One"), _did(col, "Big::Two")
    pages = len(chunked_tray._web.pages)
    with _open_page(chunked_tray, connected=False) as page:
        for cid in reversed(_cids(col, "Big::One")):
            chunked_tray._web.evals.clear()
            chunked_tray._on_bridge_cmd(f"move_cards:{two}:{cid}")
            _replay_evals(page, chunked_tray)
            assert max(len(c) for c in _chunks(page, two)) <= 2 * CHUNK
            assert [] not in _chunks(page, one)
        assert len(chunked_tray._web.pages) == pages  # all moves were targeted
        assert _chunks(page, one) == []
        assert _flat(_chunks(page, two)) == _cids(col, "Big::Two")

        # A deck without chunks can take cards again.
        back = _cids(col, "Big::Two")[0]
        chunked_tray._on_bridge_cmd(f"move_cards:{one}:{back}")
        _replay_evals(page, chunked_tray)
        assert _chunks(page, one) == [[back]]


def test_splitting_a_chunk_does_not_fade_its_cards_in_again(chunked_tray, fake_mw):
    col = fake_mw.col
    two = _did(col, "Big::Two")
    with _open_page(chunked_tray) as page:
        chunked_tray._web.evals.clear()
        page.pump_bridge(chunked_tray)
        for cid in reversed(_cids(col, "Big::One")):
            chunked_tray._on_bridge_cmd(f"move_cards:{two}:{cid}")
            # Only the moves: cards this new also count as modified, and being
            # replaced would end their fade.
            fading = page.run_js(
                "; ".join(chunked_tray._web.evals_matching("moveUnit("))
                + "; document.getAnimations().filter(function(a) {"
                " return a.animationName === 'card-fade-in'; })"
                ".map(function(a) { return _selId(a.effect.target); })"
            )
            chunked_tray._web.evals.clear()
            assert {int(i) for i in fading} <= {cid}
            spin(200)  # let the moved card's own fade end
        assert len(_chunks(page, two)) > 3  # one of the moves split a chunk


def _is_placeholder(page, cid: int) -> bool:
    return page.run_js(f"{_unit(cid)}.classList.contains('card-placeholder')")


def _is_suspended(page, cid: int) -> bool:
    return page.run_js(f"{_unit(cid)}.classList.contains('suspended')")


def _fill_suspend_delete(page, tray, col, cid: int) -> None:
    """Python fills, replaces and removes one card, each seen on the page."""
    tray._web.evals.clear()
    tray._on_bridge_cmd(f"lazy_load:{cid}")
    _replay_evals(page, tray)
    assert not _is_placeholder(page, cid)
    assert not _is_suspended(page, cid)

    tray._on_bridge_cmd(f"bulk:suspend:{cid}")
    assert tray._web.evals_matching(f"replaceCard({cid}")
    _replay_evals(page, tray)
    assert _is_suspended(page, cid)

    col.remove_notes_by_card([cid])
    tray.sync_external_changes(col)
    assert tray._web.evals_matching(f"removeCard({cid})")
    _replay_evals(page, tray)
    assert page.run_js(f"{_unit(cid)} === null")


def test_updates_reach_a_card_moved_into_a_split_chunk(chunked_tray, fake_mw):
    """The card is in another deck than the page was built with, in a chunk
    that did not exist then."""
    col = fake_mw.col
    two = _did(col, "Big::Two")
    moved = _cids(col, "Big::One")
    with _open_page(chunked_tray, connected=False) as page:
        chunked_tray._web.evals.clear()
        for cid in reversed(moved):
            chunked_tray._on_bridge_cmd(f"move_cards:{two}:{cid}")
        # Only the moves: cards this new also count as modified, and being
        # replaced would fill them.
        page.run_js("; ".join(chunked_tray._web.evals_matching("moveUnit(")) + "; true")
        chunks = _chunks(page, two)
        assert len(chunks) > 3  # the moves split a chunk
        target = next(cid for cid in moved if cid not in chunks[0])
        assert _is_placeholder(page, target)

        _fill_suspend_delete(page, chunked_tray, col, target)
        chunks = [[cid for cid in chunk if cid != target] for chunk in chunks]
        assert _chunks(page, two) == [chunk for chunk in chunks if chunk]


def test_updates_reach_a_card_of_a_rebuilt_section(chunked_tray, fake_mw, monkeypatch):
    # A section this small would be rebuilt with its cards already filled.
    monkeypatch.setattr(builder_mod, "EAGER_RENDER_LIMIT", 0)
    col = fake_mw.col
    two = _did(col, "Big::Two")
    target = _cids(col, "Big::Two")[4]
    with _open_page(chunked_tray, connected=False) as page:
        chunked_tray._web.evals.clear()
        add_basic_note(col, "Big::Two", "new", "x")
        chunked_tray.sync_external_changes(col)
        rebuilt = chunked_tray._web.evals_matching(f"replaceSection({two}")
        assert rebuilt
        page.run_js("; ".join(rebuilt) + "; true")
        assert _is_placeholder(page, target)

        _fill_suspend_delete(page, chunked_tray, col, target)
        assert _flat(_chunks(page, two)) == _cids(col, "Big::Two")


def test_added_card_rebuilds_the_section_into_full_chunks(chunked_tray, fake_mw):
    col = fake_mw.col
    two = _did(col, "Big::Two")
    with _open_page(chunked_tray, connected=False) as page:
        moved = _cids(col, "Big::One")[0]
        chunked_tray._web.evals.clear()
        chunked_tray._on_bridge_cmd(f"move_cards:{two}:{moved}")
        _replay_evals(page, chunked_tray)
        assert [len(c) for c in _chunks(page, two)] == [4, 3, 1]

        add_basic_note(col, "Big::Two", "new", "x")
        chunked_tray.sync_external_changes(col)
        _replay_evals(page, chunked_tray)
        chunks = _chunks(page, two)
        assert [len(c) for c in chunks] == [3, 3, 3]
        assert _flat(chunks) == _cids(col, "Big::Two")


def test_deleted_last_card_takes_its_chunk_along(chunked_tray, fake_mw):
    col = fake_mw.col
    one = _did(col, "Big::One")
    with _open_page(chunked_tray, connected=False) as page:
        chunked_tray._web.evals.clear()
        col.remove_notes_by_card([_cids(col, "Big::One")[-1]])
        chunked_tray.sync_external_changes(col)
        _replay_evals(page, chunked_tray)
        chunks = _chunks(page, one)
        assert [len(c) for c in chunks] == [3, 3]
        assert _flat(chunks) == _cids(col, "Big::One")


def test_scroll_position_survives_a_rerender(chunked_tray, fake_mw):
    one = _did(fake_mw.col, "Big::One")
    depth_js = f"-document.querySelector('[data-deck-id=\"{one}\"]').getBoundingClientRect().top"
    with _open_page(chunked_tray, height=200) as page:
        page.drain_pycmds()
        # Past the section's first chunk.
        page.run_js(f"window.scrollBy(0, 150 - ({depth_js})); true")
        spin(300)  # the report is throttled
        reports = [c for c in page.drain_pycmds() if c.startswith("scroll:")]
        assert reports == [f"scroll:{one}:150"]
        chunked_tray._on_bridge_cmd(reports[0])

    chunked_tray._web.evals.clear()
    chunked_tray.refresh_tree()
    with _open_page(chunked_tray, height=200, connected=False) as page:
        _replay_evals(page, chunked_tray)
        assert page.run_js(depth_js) == pytest.approx(150, abs=1)
