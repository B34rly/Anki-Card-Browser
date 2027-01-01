"""Level-3 DOM tests: chunks that interlock (web/js/48_interlock.js).

A deck's chunks have to look like the one dense grid they replaced: the cards
of a chunk fill the holes the chunk before left. The boxes of such chunks
overlap, so everything that goes by position or by the pointer is checked
across a seam here.
"""
from __future__ import annotations

import re
from contextlib import contextmanager
from pathlib import Path

import pytest

from conftest import addon_module, deck_node, make_tray
from webview_harness import DomPage, js_str, spin

builder_mod = addon_module("tray.builder")

CHUNK = 8
# Wraps: tall in one column, much shorter across two or three.
WIDE = "lorem ipsum dolor sit amet " * 150
HALF_WIDE = "lorem ipsum dolor sit amet " * 45


def _lines(count: int) -> str:
    return "<br>".join(["line"] * count)


# Every chunk ends in its widest cards, which leaves the columns beside them
# empty: the holes that only the next chunk's cards can fill.
SHAPES = ["x", _lines(3), "y", _lines(6), _lines(2), WIDE, _lines(9), HALF_WIDE]
CARDS = 4 * CHUNK + 3

# Every chunk within reach of the window at once, so a pass reaches them all.
_TALL_WINDOW = 2600


@pytest.fixture
def seam_tray(fake_mw, fake_webview_cls, monkeypatch):
    """Deck Seam: CARDS cards whose chunks end ragged."""
    monkeypatch.setattr(builder_mod, "CHUNK_UNITS", CHUNK)
    col = fake_mw.col
    for i in range(CARDS):
        note = col.new_note(col.models.by_name("Basic"))
        note["Front"], note["Back"] = SHAPES[i % len(SHAPES)], f"back {i}"
        col.add_note(note, col.decks.id("Seam"))
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.set_deck_tree(deck_node(col, "Seam"), "Seam")
    yield tray
    tray.cleanup()


@contextmanager
def _open(tray, col, html=None, width=1000, height=_TALL_WINDOW):
    """The deck's page. Its own lazy-load requests are never answered: a test
    fills exactly the units it names."""
    page = DomPage(
        html or tray._web.page_html, media_dir=Path(col.media.dir()),
        width=width, height=height,
    )
    try:
        page.wait_loaded()
        tray._web.evals.clear()
        yield page
    finally:
        page.close()


def _keys(tray) -> list[str]:
    return re.findall(r'data-lazy="(\d+)"', tray._web.page_html)


def _replay(tray, pages) -> None:
    for js in tray._web.evals:
        for page in pages:
            page.run_js(js + "; true")
    tray._web.evals.clear()


def _fill(tray, pages, keys) -> None:
    tray._on_bridge_cmd("lazy_load:" + ",".join(keys))
    _replay(tray, pages)


def _fill_in_reading_order(tray, pages, keys) -> None:
    """Fill chunk after chunk with the reader at the chunk being filled, as
    the page's own requests would; ends back at the top."""
    for i in range(0, len(keys), CHUNK):
        for page in pages:
            page.run_js(f"{_unit_js(keys[i])}.scrollIntoView({{block: 'center'}}); true")
        spin(150)
        _fill(tray, pages, keys[i:i + CHUNK])
    for page in pages:
        page.run_js("window.scrollTo(0, 0); true")
    spin(150)


def _unit_js(key) -> str:
    return f"unitEl({js_str(str(key))})"


def _boxes(page) -> dict[str, list[int]]:
    """Every unit's box on the page, from the top left of its deck's cards."""
    return page.run_js(
        """(function() {
            var boxes = {};
            document.querySelectorAll('.card-chunk > *').forEach(function(unit) {
                var r = unit.getBoundingClientRect();
                var o = unit.closest('.deck-cards').getBoundingClientRect();
                boxes[_selId(unit)] = [r.left - o.left, r.top - o.top, r.width, r.height]
                    .map(Math.round);
            });
            return boxes;
        })()"""
    )


def _intersecting(page) -> list[list[str]]:
    """The pairs of units whose boxes intersect."""
    return page.run_js(
        """(function() {
            var units = Array.from(document.querySelectorAll('.card-chunk > *'));
            var boxes = units.map(function(u) { return u.getBoundingClientRect(); });
            var pairs = [];
            for (var i = 0; i < units.length; i++) {
                for (var j = i + 1; j < units.length; j++) {
                    var a = boxes[i], b = boxes[j];
                    if (a.left < b.right - 1 && b.left < a.right - 1
                            && a.top < b.bottom - 1 && b.top < a.bottom - 1) {
                        pairs.push([_selId(units[i]), _selId(units[j])]);
                    }
                }
            }
            return pairs;
        })()"""
    )


def _interleaved(page) -> list[str]:
    """The units that sit above the end of the chunk before theirs, and are
    so inside that chunk's box."""
    return page.run_js(
        """Array.from(document.querySelectorAll('.card-chunk + .card-chunk > *'))
            .filter(function(unit) {
                var before = unit.parentNode.previousElementSibling;
                return unit.getBoundingClientRect().top
                    < before.getBoundingClientRect().bottom;
            }).map(_selId)"""
    )


def _first_units_with_room_above(page) -> list[str]:
    """The chunks' first units that would fit higher up, in a hole among the
    cards of the chunks before: what dense packing across a seam rules out."""
    chunks = page.run_js(
        "Array.from(document.querySelectorAll('.card-chunk'))"
        ".map(function(c) { return Array.from(c.children).map(_selId); })"
    )
    boxes = _boxes(page)
    gap, row = page.run_js(
        "(function(s) { return [parseFloat(s.rowGap), parseFloat(s.rowGap) + 10]; })"
        "(getComputedStyle(document.querySelector('.card-chunk')))"
    )
    lefts = sorted({box[0] for box in boxes.values()})
    right = max(box[0] + box[2] for box in boxes.values())
    found = []
    earlier: list[list[int]] = []
    for chunk in chunks:
        left, top, width, height = boxes[chunk[0]]
        for y in range(int(gap), top, int(row)):
            if earlier and any(
                x + width <= right and not any(
                    x < b[0] + b[2] + gap and b[0] < x + width + gap
                    and y < b[1] + b[3] + gap and b[1] < y + height + gap
                    for b in earlier
                )
                for x in lefts
            ):
                found.append(chunk[0])
                break
        earlier += [boxes[k] for k in chunk]
    return found


def _chunk_sizes(page) -> list[int]:
    return page.run_js(
        "Array.from(document.querySelectorAll('.card-chunk'))"
        ".map(function(c) { return c.childElementCount; })"
    )


# ── The look of one grid ──


@pytest.mark.parametrize("width, density", [
    (700, ""), (1000, ""), (1500, ""), (1000, "compact"), (1000, "spacious"),
])
def test_chunks_pack_like_one_grid(seam_tray, fake_mw, monkeypatch, width, density):
    """Filled in reading order, every card of the chunked deck is where the
    browser puts it when the whole deck is one grid: in two, three and five
    columns, and in each density."""
    col = fake_mw.col
    keys = _keys(seam_tray)
    chunked = seam_tray._web.page_html
    monkeypatch.setattr(builder_mod, "CHUNK_UNITS", CARDS)
    seam_tray.set_deck_tree(deck_node(col, "Seam"), "Seam")
    with _open(seam_tray, col, chunked, width) as page, \
            _open(seam_tray, col, width=width) as one_grid:
        assert _chunk_sizes(page) == [CHUNK] * 4 + [3]
        assert _chunk_sizes(one_grid) == [CARDS]
        for p in (page, one_grid):
            p.run_js(f"setDensity({js_str(density)}); true")
        _fill_in_reading_order(seam_tray, (page, one_grid), keys)
        assert len(_interleaved(page)) >= 2
        assert _first_units_with_room_above(page) == []
        assert _boxes(page) == _boxes(one_grid)


def test_placeholders_pack_like_one_grid_before_any_fill(seam_tray, fake_mw, monkeypatch):
    col = fake_mw.col
    chunked = seam_tray._web.page_html
    monkeypatch.setattr(builder_mod, "CHUNK_UNITS", CARDS)
    seam_tray.set_deck_tree(deck_node(col, "Seam"), "Seam")
    with _open(seam_tray, col, chunked) as page, _open(seam_tray, col) as one_grid:
        assert _boxes(page) == _boxes(one_grid)


def test_chunk_far_from_the_window_interlocks_when_it_comes_near(seam_tray, fake_mw):
    """Only chunks near the window are packed around their predecessor.
    Scrolling brings the others in before they are seen."""
    keys = _keys(seam_tray)
    last_chunk = set(keys[4 * CHUNK:])
    with _open(seam_tray, fake_mw.col, width=700, height=300) as page:
        _fill(seam_tray, [page], keys[:3 * CHUNK])
        before_last = _unit_js(keys[3 * CHUNK])
        assert page.run_js(f"{before_last}.getBoundingClientRect().top") > 300 + 2000
        _fill(seam_tray, [page], keys[3 * CHUNK:4 * CHUNK])
        assert not set(_interleaved(page)) & last_chunk

        page.run_js(f"{_unit_js(keys[-1])}.scrollIntoView(); true")
        spin(300)
        assert set(_interleaved(page)) & last_chunk
        assert _intersecting(page) == []


@pytest.mark.parametrize("expand", [
    "toggleSection(%s)",  # a click on the header: the section opens in 0.3 s
    "expandSectionPath(document.getElementById('body-' + %s))",  # at once
])
def test_chunk_changed_in_a_collapsed_section_interlocks_when_it_is_expanded(
    fake_mw, fake_webview_cls, monkeypatch, expand
):
    """A card is removed from a section while it is collapsed, where no chunk
    is packed around another. Expanded again, the section looks as it does
    when the card is removed while it is open."""
    monkeypatch.setattr(builder_mod, "CHUNK_UNITS", CHUNK)
    col = fake_mw.col
    for i in range(CARDS):
        note = col.new_note(col.models.by_name("Basic"))
        note["Front"], note["Back"] = SHAPES[i % len(SHAPES)], f"back {i}"
        col.add_note(note, col.decks.id("Top::Seam"))
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.set_deck_tree(deck_node(col, "Top"), "Top")
    keys = _keys(tray)
    deck = js_str(str(col.decks.id("Top::Seam")))
    height = f"document.getElementById('body-' + {deck}).getBoundingClientRect().height"
    with _open(tray, col) as page, _open(tray, col) as left_open:
        _fill(tray, [page, left_open], keys)
        page.run_js(f"toggleSection({deck}); true")
        spin(600)  # the section closes in 0.3 s
        assert page.run_js(height) == 0
        for p in (page, left_open):
            p.run_js(f"removeCard({js_str(keys[5])}); true")
        spin(200)
        page.run_js(expand % deck + "; true")
        spin(1000)
        assert page.run_js(height) > 1000
        assert _intersecting(page) == []
        assert _boxes(page) == _boxes(left_open)
    tray.cleanup()


def _build_chunks(page, chunks) -> None:
    """Replace the deck's cards by chunks of bare units with given spans:
    (id, rows), (id, rows, columns) or (id, rows, columns, placeholder) each.
    They count as measured."""
    page.run_js(
        f"""(function(chunks) {{
            var cards = document.querySelector('.deck-cards');
            var width = String(cards.firstElementChild.clientWidth);
            cards.replaceChildren.apply(cards, chunks.map(function(units) {{
                var chunk = document.createElement('div');
                chunk.className = 'card-chunk';
                units.forEach(function(u) {{
                    var unit = document.createElement('div');
                    unit.className = 'card-frame' + (u[3] ? ' card-placeholder' : '');
                    unit.id = 'card-' + u[0];
                    unit.setAttribute('data-cid', u[0]);
                    unit.style.gridRow = 'span ' + u[1];
                    if (u[2]) unit.style.gridColumn = 'span ' + u[2];
                    /* A placeholder's own height is not in the way. */
                    unit.style.minHeight = '0';
                    unit.setAttribute('data-measured-width', width);
                    chunk.appendChild(unit);
                }});
                return chunk;
            }}));
            cards.querySelectorAll('.card-chunk').forEach(chunkChanged);
        }})({js_str(chunks)}); true"""
    )


def test_hole_beside_a_long_card_is_found(seam_tray, fake_mw):
    """The browser skips rows when a card does not fit: from a hole that is
    too short it goes on where the nearest card crossing that row ends. In
    the first chunk here a long card runs down column one and the third column
    has a short hole over a long one; the second chunk's card is too tall for
    the short hole and belongs in the long one."""
    with _open(seam_tray, fake_mw.col) as page:
        # long: column 1, rows 0-44. m1: column 2, rows 0-10. s1: column 3,
        # rows 0-4. y: columns 2-3, rows 11-16, which leaves rows 5-10 of
        # column 3 open. m2: column 2, rows 17-26. z: columns 2-3, rows 27-32,
        # which leaves rows 17-26 of column 3 open.
        _build_chunks(page, [
            [("long", 45), ("m1", 11), ("s1", 5), ("y", 6, 2), ("m2", 10), ("z", 6, 2)],
            [("n", 8)],
        ])
        boxes = _boxes(page)
        assert boxes["n"][1] == boxes["m2"][1]
        assert boxes["n"][0] == boxes["s1"][0]
        assert _intersecting(page) == []


def test_place_of_a_removed_card_goes_to_the_next_chunk(seam_tray, fake_mw):
    """The first chunk is filled and ends in its half-wide card, with the
    second chunk's placeholders around that. When the card is removed they
    move up into its place."""
    keys = _keys(seam_tray)
    with _open(seam_tray, fake_mw.col) as page:
        _fill(seam_tray, [page], keys[:CHUNK])
        removed = _boxes(page)[keys[CHUNK - 1]]
        page.run_js(f"removeCard({js_str(keys[CHUNK - 1])}); true")
        boxes = _boxes(page)
        assert keys[CHUNK - 1] not in boxes
        assert any(
            box[0] >= removed[0] and box[0] + box[2] <= removed[0] + removed[2]
            and box[1] >= removed[1] and box[1] + box[3] <= removed[1] + removed[3]
            for key, box in boxes.items() if key in keys[CHUNK:2 * CHUNK]
        )
        assert _intersecting(page) == []


# ── No overlap ──


def test_units_never_overlap_through_fills_edits_and_resizes(seam_tray, fake_mw):
    col = fake_mw.col
    keys = _keys(seam_tray)
    with _open(seam_tray, col) as page:
        def check(step: str) -> None:
            spin(300)  # resize is debounced
            assert _intersecting(page) == [], step
            assert len(_boxes(page)) == CARDS - removed, step

        removed = 0
        check("placeholders")
        _fill(seam_tray, [page], keys[2 * CHUNK:3 * CHUNK])
        check("a chunk in the middle filled first")
        _fill(seam_tray, [page], keys[:CHUNK] + keys[3 * CHUNK:])
        check("the chunks around it filled")
        _fill(seam_tray, [page], keys[CHUNK:2 * CHUNK])
        check("everything filled")
        assert _interleaved(page)

        nid = col.get_card(int(keys[1])).nid
        note = col.get_note(nid)
        note["Front"] = _lines(30)
        col.update_note(note)
        seam_tray.refresh_note(col, nid, note.card_ids())
        _replay(seam_tray, [page])
        check("a short card of the first chunk replaced by a tall one")

        page.run_js(
            f"placeUnit(document.querySelector('.deck-cards'), {_unit_js(keys[7])},"
            f" {_unit_js(keys[20])}); true"
        )
        check("a wide card moved from the first chunk's end into the third")

        page.run_js(f"removeCard({js_str(keys[14])}); true")
        removed = 1
        check("a half-wide card removed from the second chunk's end")

        for key in keys[:CHUNK - 1] + keys[CHUNK:CHUNK + 3]:
            page.run_js(
                f"placeUnit(document.querySelector('.deck-cards'), {_unit_js(key)},"
                f" {_unit_js(keys[3 * CHUNK])}); true"
            )
        assert max(_chunk_sizes(page)) <= 2 * CHUNK
        assert len(_chunk_sizes(page)) == 5  # one emptied and dropped, one split
        check("cards moved until a chunk ran empty and another was split")

        page.view.resize(1500, _TALL_WINDOW)
        check("five columns")
        assert _interleaved(page)
        page.view.resize(700, _TALL_WINDOW)
        check("two columns")
        page.run_js("setDensity('compact'); true")
        check("compact density")
        assert _interleaved(page)
        page.view.resize(1000, _TALL_WINDOW)
        page.run_js("setDensity('spacious'); true")
        check("spacious density")
        assert _interleaved(page)
        page.run_js("setDensity(''); true")
        check("back to the first width and density")
        assert _interleaved(page)


def test_note_group_showing_its_cards_pushes_the_next_chunk_clear(
    fake_mw, fake_webview_cls, monkeypatch
):
    monkeypatch.setattr(builder_mod, "CHUNK_UNITS", 4)
    col = fake_mw.col
    for i in range(10):
        note = col.new_note(col.models.by_name("Basic (and reversed card)"))
        note["Front"], note["Back"] = SHAPES[i % 6], f"back {i}"
        col.add_note(note, col.decks.id("Notes"))
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.display_mode = "notes"
    tray.set_deck_tree(deck_node(col, "Notes"), "Notes")
    keys = _keys(tray)
    with _open(tray, col) as page:
        _fill(tray, [page], keys)
        before = _boxes(page)
        page.run_js(f"{_unit_js(keys[3])}.querySelector('.note-cards-toggle').click(); true")
        request, = [c for c in page.drain_pycmds() if c.startswith("lazy_load_note_cards:")]
        tray._on_bridge_cmd(request)
        _replay(tray, [page])
        after = _boxes(page)
        assert after[keys[3]][3] > before[keys[3]][3]
        assert _intersecting(page) == []
    tray.cleanup()


# ── What may move ──


def _grow(tray, col, page, key, lines: int) -> None:
    """Replace the card's front by *lines* lines, as an edit would."""
    nid = col.get_card(int(key)).nid
    note = col.get_note(nid)
    note["Front"] = _lines(lines)
    col.update_note(note)
    tray.refresh_note(col, nid, note.card_ids())
    _replay(tray, [page])


def test_change_in_the_chunk_before_moves_no_filled_card_against_the_others(
    seam_tray, fake_mw
):
    """The second chunk's cards are filled and interleaved with the first
    chunk's end. When a card of the first chunk grows, they move down as one
    group, just clear of it; the third chunk's placeholders are packed anew."""
    col = fake_mw.col
    keys = _keys(seam_tray)
    second = keys[CHUNK:2 * CHUNK]
    with _open(seam_tray, col) as page:
        _fill(seam_tray, [page], keys[:2 * CHUNK])
        before = _boxes(page)
        assert set(_interleaved(page)) & set(second)

        _grow(seam_tray, col, page, keys[3], 40)

        after = _boxes(page)
        assert after[keys[3]][3] > before[keys[3]][3] + 300
        steps = {(after[k][0] - before[k][0], after[k][1] - before[k][1]) for k in second}
        assert len(steps) == 1
        (across, down), = steps
        assert across == 0 and down > 0
        assert _intersecting(page) == []
        # One row higher and the group would be in the first chunk's cards.
        row = page.run_js(
            "parseFloat(getComputedStyle(document.querySelector('.card-chunk')).rowGap) + 10"
        )
        first = [after[k] for k in keys[:CHUNK]]
        assert any(
            a[0] < b[0] + b[2] and b[0] < a[0] + a[2]
            and a[1] - row < b[1] + b[3] and b[1] < a[1] - row + a[3]
            for a in (after[k] for k in second) for b in first
        )


def test_image_that_arrives_in_the_chunk_before_moves_the_filled_cards_as_one(
    seam_tray, fake_mw
):
    """A picture in a card of the first chunk loads after both chunks are
    filled and makes its card taller. The second chunk's cards, interleaved
    with the first chunk's end, go down together and keep their arrangement."""
    keys = _keys(seam_tray)
    second = keys[CHUNK:2 * CHUNK]
    picture = (
        "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg'"
        " width='200' height='400'/%3E"
    )
    with _open(seam_tray, fake_mw.col) as page:
        _fill(seam_tray, [page], keys[:2 * CHUNK])
        before = _boxes(page)
        assert set(_interleaved(page)) & set(second)
        page.run_js(
            f"""(function(unit) {{
                var img = document.createElement('img');
                img.src = {js_str(picture)};
                unit.querySelector('.card-content').appendChild(img);
                layoutGridOnImages(unit.parentNode);
            }})({_unit_js(keys[3])}); true"""
        )
        spin(300)
        after = _boxes(page)
        assert after[keys[3]][3] > before[keys[3]][3] + 300
        steps = {(after[k][0] - before[k][0], after[k][1] - before[k][1]) for k in second}
        assert len(steps) == 1
        (across, down), = steps
        assert across == 0 and down > 0
        assert _intersecting(page) == []


@pytest.mark.parametrize("scale", [1.03, 0.9])
def test_card_drawn_larger_or_smaller_is_kept_in_the_cells_it_has(
    seam_tray, fake_mw, scale
):
    """A card under the pointer is drawn scaled. When the chunk before
    changes while it is, the card keeps its own cells: drawn as it is laid
    out again, it has the size it had and lies on no other card."""
    col = fake_mw.col
    keys = _keys(seam_tray)
    second = keys[CHUNK:2 * CHUNK]
    with _open(seam_tray, col) as page:
        _fill(seam_tray, [page], keys[:2 * CHUNK])
        before = _boxes(page)
        tallest = max(second, key=lambda k: before[k][3])
        # Without the stylesheet's transition: the scale is there at once.
        page.run_js(
            f"(function(s) {{ s.transition = 'none'; s.transform = 'scale({scale})'; }})"
            f"({_unit_js(tallest)}.style); true"
        )
        _grow(seam_tray, col, page, keys[3], 40)
        assert page.run_js("document.querySelectorAll('.interlock-pinned').length") == CHUNK
        page.run_js(f"{_unit_js(tallest)}.style.transform = ''; true")
        after = _boxes(page)
        assert after[keys[3]][3] > before[keys[3]][3] + 300
        assert {k: after[k][2:] for k in second} == {k: before[k][2:] for k in second}
        assert _intersecting(page) == []


def test_window_that_only_changes_height_moves_nothing(seam_tray, fake_mw):
    """The second chunk's cards are pinned after a change in the first. A
    window made lower changes no chunk's width: the cards stay pinned, and
    where they are."""
    col = fake_mw.col
    keys = _keys(seam_tray)
    with _open(seam_tray, col) as page:
        _fill(seam_tray, [page], keys[:2 * CHUNK])
        _grow(seam_tray, col, page, keys[3], 40)
        pinned = "document.querySelectorAll('.interlock-pinned').length"
        assert page.run_js(pinned) == CHUNK
        before = _boxes(page)
        page.view.resize(1000, _TALL_WINDOW - 100)
        spin(400)  # a change of width is acted on after a wait
        assert page.run_js("innerHeight") == _TALL_WINDOW - 100
        assert page.run_js(pinned) == CHUNK
        assert _boxes(page) == before


def test_group_that_lost_its_holes_is_packed_anew(seam_tray, fake_mw):
    """The same change in a window so low that the group would have to go
    down by more than its height: it would leave a blank window behind, and
    the second chunk is packed around the first one's new end instead."""
    col = fake_mw.col
    keys = _keys(seam_tray)
    second = keys[CHUNK:2 * CHUNK]
    with _open(seam_tray, col, height=300) as page:
        _fill(seam_tray, [page], keys[:2 * CHUNK])
        before = _boxes(page)
        _grow(seam_tray, col, page, keys[3], 40)
        after = _boxes(page)
        steps = {(after[k][0] - before[k][0], after[k][1] - before[k][1]) for k in second}
        assert len(steps) > 1
        assert keys[CHUNK] not in _first_units_with_room_above(page)
        assert _intersecting(page) == []
        assert page.run_js("document.querySelectorAll('.interlock-pinned').length") == 0


def test_filled_chunk_follows_a_chunk_that_got_shorter(seam_tray, fake_mw):
    """The second chunk is two full-width cards under the first chunk's longest. When
    that one is removed there is no placeholder to put in its place, and the
    two go up as one group until the upper one touches."""
    with _open(seam_tray, fake_mw.col) as page:
        _build_chunks(page, [
            [("top", 5, 3), ("longest", 20), ("short", 10), ("shorter", 6)],
            [("wide", 6, 3), ("under", 5, 3)],
        ])
        before = _boxes(page)
        assert before["wide"][1] > before["longest"][1] + before["longest"][3]
        page.run_js("removeCard('longest'); true")
        after = _boxes(page)
        steps = {after[k][1] - before[k][1] for k in ("wide", "under")}
        assert len(steps) == 1 and steps.pop() < 0
        assert after["under"][1] > after["wide"][1]
        gap = page.run_js(
            "parseFloat(getComputedStyle(document.querySelector('.card-chunk')).rowGap)"
        )
        assert after["wide"][1] - (after["short"][1] + after["short"][3]) == gap
        assert _intersecting(page) == []


def test_filled_chunk_stays_put_when_placeholders_before_it_are_packed_anew(
    seam_tray, fake_mw
):
    """Three chunks, each under a full-width unit, in three columns. A fourth
    unit of the first chunk goes into the hole at its end. The second chunk,
    all placeholders, is packed anew around that and starts at another row
    of the first. The third chunk's filled card goes by where the units
    before it are, not by where their chunk starts, and does not move."""
    with _open(seam_tray, fake_mw.col) as page:
        _build_chunks(page, [
            [("a1", 10, 3), ("a2", 10), ("a3", 10)],
            [("b1", 6, 3, True), ("b2", 12, 1, True)],
            [("c1", 6, 3), ("c2", 5, 1, True)],
        ])
        spin(100)
        before = _boxes(page)
        page.run_js(
            """(function(first) {
                var unit = first.lastElementChild.cloneNode();
                unit.id = 'card-a4';
                unit.setAttribute('data-cid', 'a4');
                first.appendChild(unit);
                chunkChanged(first);
            })(document.querySelector('.card-chunk')); true"""
        )
        spin(100)
        after = _boxes(page)
        assert after["a4"][1] == before["a3"][1] and after["a4"][0] > before["a3"][0]
        assert after["c1"] == before["c1"]
        assert _intersecting(page) == []


def test_reading_down_moves_no_card_that_was_shown(seam_tray, fake_mw):
    """The page fills itself as it is scrolled; a filled card seen at one
    stop is at the same place on the page at every later one."""
    with _open(seam_tray, fake_mw.col, height=500) as page:
        seen: dict[str, list[int]] = {}
        moved = []
        for _ in range(60):
            page.pump_bridge(seam_tray, settle_ms=120)
            shown = page.run_js(
                """(function() {
                    var shown = {};
                    document.querySelectorAll('.card-chunk > :not(.card-placeholder)')
                        .forEach(function(unit) {
                            var r = unit.getBoundingClientRect();
                            if (r.bottom <= 0 || r.top >= innerHeight) return;
                            shown[_selId(unit)] = [Math.round(r.left),
                                                   Math.round(r.top + scrollY)];
                        });
                    return shown;
                })()"""
            )
            moved += [k for k, at in shown.items() if seen.get(k, at) != at]
            seen.update(shown)
            if page.run_js("scrollY + innerHeight >= document.documentElement.scrollHeight"):
                break
            page.run_js("window.scrollBy(0, 300); true")
        else:
            pytest.fail("never reached the end of the page")
        assert len(seen) == CARDS
        assert moved == []
        assert _interleaved(page)
        assert _intersecting(page) == []


def test_fill_above_the_window_keeps_the_readers_place(seam_tray, fake_mw):
    """The reader is in the last chunks, which are filled; the chunks above
    are then filled and grow. The card at the top of the window stays put."""
    keys = _keys(seam_tray)
    with _open(seam_tray, fake_mw.col, height=500) as page:
        _fill(seam_tray, [page], keys[3 * CHUNK:])
        anchor = _unit_js(keys[3 * CHUNK + 5])
        page.run_js(f"{anchor}.scrollIntoView(); window.scrollBy(0, -40); true")
        spin(300)
        top = page.run_js(f"{anchor}.getBoundingClientRect().top")
        assert 0 <= top < 100
        scrolled = page.run_js("scrollY")

        _fill(seam_tray, [page], keys[2 * CHUNK:3 * CHUNK])
        assert page.run_js(f"{anchor}.getBoundingClientRect().top") == pytest.approx(top, abs=1)
        _fill(seam_tray, [page], keys[:2 * CHUNK])
        spin(300)
        assert page.run_js(f"{anchor}.getBoundingClientRect().top") == pytest.approx(top, abs=1)
        assert page.run_js("scrollY") > scrolled + 500
        assert _intersecting(page) == []


# The filled units on screen, by where they are in the window.
_SHOWN_JS = """(function() {
    var shown = {};
    document.querySelectorAll('.card-chunk > :not(.card-placeholder)').forEach(function(unit) {
        var r = unit.getBoundingClientRect();
        if (r.bottom > 0 && r.top < innerHeight) shown[_selId(unit)] = Math.round(r.top);
    });
    return shown;
})()"""


def test_fill_at_the_readers_place_does_not_scroll_the_page(seam_tray, fake_mw):
    """The reader is at the seam: the first chunk is filled but for its last
    card, and a placeholder of the second chunk is at the middle of the
    window. One fill brings that last card and cards of the second chunk,
    which are packed into the holes of the first, some near the top of the
    page. The page stays where it is, and so does every card that was shown."""
    keys = _keys(seam_tray)
    with _open(seam_tray, fake_mw.col, height=700) as page:
        _fill(seam_tray, [page], keys[:CHUNK - 1])
        at_seam = [k for k in _interleaved(page) if k in keys[CHUNK:2 * CHUNK]]
        page.run_js(f"{_unit_js(at_seam[0])}.scrollIntoView({{block: 'center'}}); true")
        spin(300)
        scrolled = page.run_js("scrollY")
        assert scrolled > 300
        shown = page.run_js(_SHOWN_JS)
        assert shown

        _fill(seam_tray, [page], keys[CHUNK - 1:CHUNK + 6])
        spin(200)
        assert page.run_js("scrollY") == scrolled
        after = page.run_js(_SHOWN_JS)
        assert {k: after.get(k) for k in shown} == shown


def test_fill_of_the_chunk_the_reader_is_in_does_not_scroll_the_page(seam_tray, fake_mw):
    """As above, but the second chunk's first card was filled earlier and is
    in place. The fill packs that chunk anew, its own change; nothing above
    the reader grew, and the page stays where it is."""
    keys = _keys(seam_tray)
    first = keys[:CHUNK - 1]
    with _open(seam_tray, fake_mw.col, height=700) as page:
        _fill(seam_tray, [page], first)
        _fill(seam_tray, [page], [keys[CHUNK]])
        at_seam = [k for k in _interleaved(page) if k in keys[CHUNK:2 * CHUNK]]
        page.run_js(f"{_unit_js(at_seam[0])}.scrollIntoView({{block: 'center'}}); true")
        spin(300)
        scrolled = page.run_js("scrollY")
        assert scrolled > 300
        shown = {k: top for k, top in page.run_js(_SHOWN_JS).items() if k in first}
        assert shown

        _fill(seam_tray, [page], keys[CHUNK - 1:CHUNK + 6])
        spin(200)
        assert page.run_js("scrollY") == scrolled
        after = page.run_js(_SHOWN_JS)
        assert {k: after.get(k) for k in shown} == shown


# ── A page width that changes ──


def test_scrollbar_that_appears_changes_no_width(seam_tray, fake_mw):
    """No window is resized here. The page is just wide enough for three
    columns and has no scrollbar until the first chunk is filled. The
    scrollbar takes no width from the cards: three columns stay, every
    measurement stays good, and no card lies on another."""
    keys = _keys(seam_tray)
    columns = (
        "Array.from(document.querySelectorAll('.card-chunk')).map(function(c) {"
        " return getComputedStyle(c).gridTemplateColumns.split(' ').length; })"
    )
    scrolls = "document.documentElement.scrollHeight > innerHeight"
    with _open(seam_tray, fake_mw.col, width=908, height=1700) as page:
        assert not page.run_js(scrolls)
        assert page.run_js(columns) == [3] * 5
        _fill(seam_tray, [page], keys[:CHUNK])
        spin(400)
        assert page.run_js(scrolls)
        assert page.run_js(columns) == [3] * 5
        assert page.run_js(
            "Array.from(document.querySelectorAll('.card-chunk > *')).filter(function(u) {"
            " return u.getAttribute('data-measured-width') !== String(u.parentNode.clientWidth);"
            " }).map(_selId)"
        ) == []
        assert set(_interleaved(page)) & set(keys[CHUNK:2 * CHUNK])
        assert _intersecting(page) == []


def test_open_detail_overlay_changes_no_width(seam_tray, fake_mw):
    """The page does not scroll under the open overlay and shows no
    scrollbar. Its room is kept all the same: at a width that is just enough
    for three columns, no chunk gets narrower and no card moves, when the
    overlay opens and when it closes."""
    keys = _keys(seam_tray)
    widths = (
        "Array.from(document.querySelectorAll('.card-chunk'))"
        ".map(function(c) { return c.clientWidth; })"
    )
    with _open(seam_tray, fake_mw.col, width=908, height=600) as page:
        _fill(seam_tray, [page], keys[:2 * CHUNK])
        before = page.run_js(widths), _boxes(page)
        assert page.run_js(
            "getComputedStyle(document.querySelector('.card-chunk')).gridTemplateColumns"
        ) == "280px 280px 280px"
        page.run_js(f"{_unit_js(keys[0])}.click(); true")
        spin(200)
        request, = [c for c in page.drain_pycmds() if c.startswith("card_detail:")]
        seam_tray._on_bridge_cmd(request)
        _replay(seam_tray, [page])
        spin(500)
        assert page.run_js("getComputedStyle(document.body).overflowY") == "hidden"
        assert (page.run_js(widths), _boxes(page)) == before
        page.run_js("closeOverlay(); true")
        spin(500)
        assert page.run_js("document.body.classList.contains('overlay-open')") is False
        assert (page.run_js(widths), _boxes(page)) == before


# ── Pointer and keyboard across a seam ──

# The element the pointer is over at the middle of a unit, scrolled into view.
_UNDER_POINTER_JS = """(function(unit) {
    unit.scrollIntoView({block: 'center'});
    var r = unit.getBoundingClientRect();
    return document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
})"""


def _seam_units(page, keys) -> list[str]:
    """The units inside two chunk boxes at once: the second chunk's own that
    sit in the first chunk, and the first chunk's from there down."""
    interleaved = [k for k in _interleaved(page) if k in keys[CHUNK:2 * CHUNK]]
    assert len(interleaved) >= 2
    boxes = _boxes(page)
    top = min(boxes[k][1] for k in interleaved)
    under = [k for k in keys[:CHUNK] if boxes[k][1] + boxes[k][3] > top]
    assert under
    return interleaved + under


def _point_and(page, key, event_js: str) -> None:
    """Send an event to whatever is under the pointer at the unit's middle."""
    page.run_js(f"{_UNDER_POINTER_JS}({_unit_js(key)}).dispatchEvent({event_js}); true")


def test_pointer_reaches_every_card_in_overlapping_chunk_boxes(seam_tray, fake_mw):
    keys = _keys(seam_tray)
    with _open(seam_tray, fake_mw.col, height=600) as page:
        _fill_in_reading_order(seam_tray, [page], keys)
        page.run_js(f"{_unit_js(keys[-1])}.scrollIntoView(); true")
        spin(300)  # the chunks that were far follow
        units = _seam_units(page, keys)
        hit = {
            key: page.run_js(
                f"(function(el) {{ var u = el && el.closest('.card-chunk > *');"
                f" return u ? _selId(u) : String(el && el.className); }})"
                f"({_UNDER_POINTER_JS}({_unit_js(key)}))"
            )
            for key in units
        }
        assert hit == {key: key for key in units}


def test_clicks_select_and_open_cards_across_a_seam(seam_tray, fake_mw):
    keys = _keys(seam_tray)
    click = "new MouseEvent('click', {bubbles: true, cancelable: true, %s})"
    with _open(seam_tray, fake_mw.col) as page:
        _fill_in_reading_order(seam_tray, [page], keys)
        units = _seam_units(page, keys)
        inside, under = units[0], units[-1]
        page.drain_pycmds()

        _point_and(page, inside, click % "")
        assert page.drain_pycmds() == [f"card_detail:{inside}"]

        page.run_js("setEditMode(true); true")
        _point_and(page, under, click % "ctrlKey: true")
        selected = "Array.from(_selected).sort()"
        assert page.run_js(selected) == [under]
        _point_and(page, inside, click % "shiftKey: true")
        first, last = sorted((keys.index(under), keys.index(inside)))
        assert page.run_js(selected) == sorted(keys[first:last + 1])
        assert page.run_js(
            "Array.from(document.querySelectorAll('.selected')).map(_selId).sort()"
        ) == sorted(keys[first:last + 1])
        assert page.drain_pycmds() == []

        page.run_js("clearSelection(); true")
        page.run_js(
            f"{_UNDER_POINTER_JS}({_unit_js(inside)}); (function(btn) {{"
            f" var r = btn.getBoundingClientRect();"
            f" document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)"
            f".dispatchEvent({click % ''}); }})"
            f"({_unit_js(inside)}.querySelector('.card-menu-btn')); true"
        )
        assert page.run_js(
            "Array.from(document.querySelectorAll('.card-menu.open'))"
            ".map(function(m) { return _selId(m.closest('.card-chunk > *')); })"
        ) == [inside]
        assert page.drain_pycmds() == []


def test_card_in_a_seam_is_dragged_to_a_deck_header(seam_tray, fake_mw):
    keys = _keys(seam_tray)
    drag = "new DragEvent(%s, {bubbles: true, cancelable: true, dataTransfer: new DataTransfer()})"
    with _open(seam_tray, fake_mw.col) as page:
        _fill_in_reading_order(seam_tray, [page], keys)
        inside = _seam_units(page, keys)[0]
        page.run_js("setEditMode(true); true")
        page.drain_pycmds()
        _point_and(page, inside, drag % "'dragstart'")
        assert page.run_js("_dragCids") == inside
        # Over another card of the seam there is nothing to drop on.
        under = _seam_units(page, keys)[-1]
        page.run_js(
            f"window._over = {drag % repr('dragover')};"
            f" {_UNDER_POINTER_JS}({_unit_js(under)}).dispatchEvent(_over); true"
        )
        assert page.run_js("_over.dataTransfer.dropEffect") == "none"
        page.run_js(
            f"document.querySelector('.deck-header, .root-header').dispatchEvent({drag % repr('drop')});"
            " true"
        )
        moves = [c for c in page.drain_pycmds() if c.startswith("move_cards:")]
        assert len(moves) == 1 and moves[0].endswith(f":{inside}")


def _press(page, key: str) -> None:
    page.run_js(
        "document.dispatchEvent(new KeyboardEvent('keydown', "
        f"{{key: {js_str(key)}, bubbles: true, cancelable: true}})); true"
    )


def test_arrow_keys_follow_what_is_seen_across_a_seam(seam_tray, fake_mw):
    """Up and down go by position: from a card of the second chunk that sits
    in a hole of the first, up is the first chunk's card above it, and down
    from there comes back. Left and right go by deck order."""
    keys = _keys(seam_tray)
    with _open(seam_tray, fake_mw.col) as page:
        _fill_in_reading_order(seam_tray, [page], keys)
        boxes = _boxes(page)
        inside = _seam_units(page, keys)[0]

        def focus_after(key: str, start: str) -> str:
            page.run_js(f"_kbSetFocus({_unit_js(start)}); true")
            _press(page, key)
            return page.run_js("_kbFocusId")

        def column_mates(key: str) -> list[str]:
            left, _, width, _ = boxes[key]
            middle = left + width / 2
            return [k for k, b in boxes.items() if b[0] <= middle <= b[0] + b[2] and k != key]

        above = max(
            (k for k in column_mates(inside) if boxes[k][1] < boxes[inside][1]),
            key=lambda k: boxes[k][1],
        )
        assert above in keys[:CHUNK]
        assert focus_after("ArrowUp", inside) == above
        assert focus_after("ArrowDown", above) == inside
        assert page.run_js(
            "Array.from(document.querySelectorAll('.kb-focus')).map(_selId)"
        ) == [inside]

        assert focus_after("ArrowRight", keys[CHUNK - 1]) == keys[CHUNK]
        assert focus_after("ArrowLeft", keys[CHUNK]) == keys[CHUNK - 1]


# ── Chunk upkeep ──


def test_spacers_are_not_units_of_the_page(seam_tray, fake_mw):
    keys = _keys(seam_tray)
    with _open(seam_tray, fake_mw.col) as page:
        _fill_in_reading_order(seam_tray, [page], keys)
        assert page.run_js(
            "Array.from(document.querySelectorAll('.card-chunk + .card-chunk'))"
            ".every(function(c) { return c.shadowRoot.querySelectorAll('div').length > 0; })"
        )
        assert _chunk_sizes(page) == [CHUNK] * 4 + [3]
        assert page.run_js("Array.from(document.querySelectorAll('.card-chunk > *')).map(_selId)") == keys
        assert page.run_js("_detailUnits().map(_selId)") == keys
        assert page.run_js("unitIds(false)") == keys
        page.run_js("setEditMode(true); selectAll(); true")
        assert page.run_js("Array.from(_selected)") == keys
        assert page.run_js("document.querySelectorAll('.selected').length") == CARDS


def test_split_and_dropped_chunks_stay_interlocked(seam_tray, fake_mw):
    """Cards move out of the first two chunks into the fourth until the first
    is gone and the fourth is split. Nothing overlaps, and once every card is
    packed anew (a density change and back) every chunk that remains starts
    in the highest hole of the chunks before it."""
    col = fake_mw.col
    keys = _keys(seam_tray)
    moved = keys[:CHUNK] + keys[CHUNK:CHUNK + 3]
    order = keys[CHUNK + 3:3 * CHUNK] + moved + keys[3 * CHUNK:]
    with _open(seam_tray, col) as page:
        _fill_in_reading_order(seam_tray, [page], keys)
        for key in moved:
            page.run_js(
                f"placeUnit(document.querySelector('.deck-cards'), {_unit_js(key)},"
                f" {_unit_js(keys[3 * CHUNK])}); true"
            )
        assert _chunk_sizes(page) == [5, CHUNK, 9, 10, 3]
        assert page.run_js(
            "Array.from(document.querySelectorAll('.card-chunk > *')).map(_selId)"
        ) == order
        assert _intersecting(page) == []
        # The chunk that is now the first starts at the top like any first.
        assert _boxes(page)[order[0]][:2] == [14, 14]

        page.run_js("setDensity('compact'); true")
        page.run_js("setDensity(''); true")
        assert _intersecting(page) == []
        assert _interleaved(page)
        assert _first_units_with_room_above(page) == []


def test_chunk_whose_predecessor_ran_empty_starts_at_the_top(seam_tray, fake_mw):
    keys = _keys(seam_tray)
    with _open(seam_tray, fake_mw.col) as page:
        _fill_in_reading_order(seam_tray, [page], keys)
        assert _boxes(page)[keys[CHUNK]][1] > 14
        for key in keys[:CHUNK]:
            page.run_js(f"removeCard({js_str(key)}); true")
        assert _chunk_sizes(page) == [CHUNK] * 3 + [3]
        assert _boxes(page)[keys[CHUNK]][:2] == [14, 14]
        assert _intersecting(page) == []


def test_deck_of_one_chunk_is_left_as_it_was(seam_tray, fake_mw, monkeypatch):
    col = fake_mw.col
    monkeypatch.setattr(builder_mod, "CHUNK_UNITS", CARDS)
    seam_tray.set_deck_tree(deck_node(col, "Seam"), "Seam")
    with _open(seam_tray, col) as page:
        _fill_in_reading_order(seam_tray, [page], _keys(seam_tray))
        assert page.run_js(
            "(function(c) { return [document.querySelectorAll('.card-chunk').length,"
            " c.shadowRoot, c.getAttribute('style'),"
            " document.querySelectorAll('.interlock-pinned').length]; })"
            "(document.querySelector('.card-chunk'))"
        ) == [1, None, None, 0]
