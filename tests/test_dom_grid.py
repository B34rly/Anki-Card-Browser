"""Level-3 DOM tests: measuring cards and giving them their grid spans."""
from __future__ import annotations

import re
from contextlib import contextmanager
from pathlib import Path

import pytest
from PyQt6.QtGui import QImage

from conftest import add_basic_note, addon_module, deck_node, make_tray
from webview_harness import DomPage, spin

builder_mod = addon_module("tray.builder")

# Wraps, so it is tall in one column and much shorter across several.
PROSE = "lorem ipsum dolor sit amet " * 150
# Tall enough to try two columns.
SHORT_PROSE = "lorem ipsum dolor sit amet " * 45
# Tall in any number of columns.
LINES = "<br>".join(["line"] * 40)
IMAGE = '<img src="tall.png">'
IMAGE_HEIGHT = 500


@contextmanager
def _open_page(tray, **kwargs):
    page = DomPage(tray._web.page_html, **kwargs)
    try:
        page.wait_loaded()
        yield page
    finally:
        page.close()


@pytest.fixture
def grid_tray(fake_mw, fake_webview_cls, monkeypatch):
    """Deck Grid: six short cards around one long card of wrapping text."""
    for i in range(7):
        add_basic_note(fake_mw.col, "Grid", f"card {i}", PROSE if i == 3 else "x")
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.set_deck_tree(deck_node(fake_mw.col, "Grid"), "Grid")
    yield tray
    tray.cleanup()


def _units(page) -> list[dict]:
    """Every unit's box relative to its chunk, and its spans, in document order."""
    return page.run_js(
        """Array.from(document.querySelectorAll('.card-chunk > *')).map(function(unit) {
            var r = unit.getBoundingClientRect();
            var c = unit.parentNode.getBoundingClientRect();
            return {id: _selId(unit), left: r.left - c.left, top: r.top - c.top,
                    width: r.width, height: r.height, chunkWidth: c.width,
                    row: unit.style.gridRow, column: unit.style.gridColumn};
        })"""
    )


def test_a_card_spans_no_more_columns_than_the_grid_has(grid_tray):
    """In a window two columns wide, a card long enough for three spans the
    two there are, and no card is pushed into a sliver beside them."""
    with _open_page(grid_tray, width=700) as page:
        grid_tray._web.evals.clear()
        page.pump_bridge(grid_tray)
        units = _units(page)
        min_column = page.run_js(
            "parseFloat(getComputedStyle(document.body).getPropertyValue('--grid-min-col'))"
        )
        assert len(units) == 7
        assert units[0]["chunkWidth"] < 3 * min_column
        long_card = max(units, key=lambda u: u["height"] * u["width"])
        assert long_card["width"] == pytest.approx(long_card["chunkWidth"])
        assert min(u["width"] for u in units) >= min_column


@pytest.fixture
def notes_tray(fake_mw, fake_webview_cls, monkeypatch):
    """Deck Pairs in notes mode: three notes of two cards each."""
    col = fake_mw.col
    for i in range(3):
        note = col.new_note(col.models.by_name("Basic (and reversed card)"))
        note["Front"], note["Back"] = f"front {i}", "back"
        col.add_note(note, col.decks.id("Pairs"))
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.display_mode = "notes"
    tray.set_deck_tree(deck_node(col, "Pairs"), "Pairs")
    yield tray
    tray.cleanup()


_CLIPPED_JS = """Array.from(document.querySelectorAll('.card-chunk > *')).filter(function(unit) {
    return unit.scrollHeight > unit.getBoundingClientRect().height;
}).length"""


def test_showing_and_hiding_a_note_groups_cards_resizes_the_group(notes_tray):
    with _open_page(notes_tray) as page:
        notes_tray._web.evals.clear()
        page.pump_bridge(notes_tray)
        collapsed = _units(page)[0]["height"]

        page.run_js("document.querySelector('.note-cards-toggle').click(); true")
        page.pump_bridge(notes_tray)
        assert page.run_js(
            "document.querySelectorAll('.note-cards-body.open .card-frame').length"
        ) == 2
        assert _units(page)[0]["height"] > collapsed
        assert page.run_js(_CLIPPED_JS) == 0

        page.run_js("document.querySelector('.note-cards-toggle').click(); true")
        assert _units(page)[0]["height"] == collapsed


# ── Kept measurements ──
#
# The decks below mix every shape the grid treats differently: short cards,
# text that earns two or three columns, text that is tall at any width, and
# images that load after their card was first measured.

CHUNK = 6
SHAPES = [PROSE, "x", SHORT_PROSE, IMAGE, LINES, "y"]


def _mixed_tray(fake_mw, fake_webview_cls, monkeypatch, display_mode: str):
    """Deck Mixed: 26 units in chunks of CHUNK; in notes mode each is a note
    group of two cards."""
    monkeypatch.setattr(builder_mod, "CHUNK_UNITS", CHUNK)
    col = fake_mw.col
    image = QImage(300, IMAGE_HEIGHT, QImage.Format.Format_RGB32)
    image.fill(0x888888)
    assert image.save(str(Path(col.media.dir()) / "tall.png"))
    notetype = "Basic" if display_mode == "cards" else "Basic (and reversed card)"
    for i in range(26):
        note = col.new_note(col.models.by_name(notetype))
        note["Front"], note["Back"] = SHAPES[i % len(SHAPES)], f"back {i}"
        col.add_note(note, col.decks.id("Mixed"))
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.display_mode = display_mode
    tray.set_deck_tree(deck_node(col, "Mixed"), "Mixed")
    return tray


@pytest.fixture
def mixed_tray(fake_mw, fake_webview_cls, monkeypatch):
    tray = _mixed_tray(fake_mw, fake_webview_cls, monkeypatch, "cards")
    yield tray
    tray.cleanup()


# A scrollbar that appears when a fill makes the page taller narrows every
# chunk, and all their units are then measured again for that reason alone.
# With one from the start, a test sees only the cause it is about.
_SCROLLBAR = "<style>html { overflow-y: scroll; }</style>"


@contextmanager
def _open_mixed(tray, col, **kwargs):
    """The Mixed deck's page. Its own lazy-load requests are never answered:
    a test fills exactly the units it names."""
    page = DomPage(
        _SCROLLBAR + tray._web.page_html, media_dir=Path(col.media.dir()), **kwargs
    )
    try:
        page.wait_loaded()
        tray._web.evals.clear()
        yield page
    finally:
        page.close()


def _lazy_keys(tray) -> list[str]:
    return re.findall(r'data-lazy="(\d+)"', tray._web.page_html)


def _fill(tray, pages, keys) -> None:
    tray._on_bridge_cmd("lazy_load:" + ",".join(keys))
    _replay(tray, pages)


def _replay(tray, pages) -> None:
    for js in tray._web.evals:
        for page in pages:
            page.run_js(js + "; true")
    tray._web.evals.clear()


def _wait_for_images(page) -> None:
    for _ in range(100):
        if page.run_js(
            "Array.from(document.images).every(function(i) { return i.complete; })"
        ):
            break
        spin(50)
    else:
        raise TimeoutError("images did not load")
    spin(100)  # the load handlers lay out after the last one


def _unit_js(key) -> str:
    return (
        f"document.querySelector('.card-chunk > [data-cid=\"{key}\"],"
        f" .card-chunk > [data-group-lead=\"{key}\"], .card-chunk > [data-lazy=\"{key}\"]')"
    )


# The units whose spans change when every unit is measured again.
_STALE_JS = """(function() {
    function spans() {
        return Array.from(document.querySelectorAll('.card-chunk > *')).map(function(unit) {
            return [_selId(unit), unit.style.gridRow, unit.style.gridColumn].join(' | ');
        });
    }
    var kept = spans();
    remeasureAllGrids();
    var fresh = spans();
    return kept.filter(function(s, i) { return s !== fresh[i]; });
})()"""


def _stale_units(page) -> list[str]:
    """Units whose spans are not the ones a fresh measurement gives them.
    Measures every unit, so it ends the part of a test that is about kept
    measurements."""
    return page.run_js(_STALE_JS)


# layoutGrid as it was when it measured every unit of the chunk on every call,
# but for reporting the chunk to the interlock like the one it stands in for.
# It lets a card span three columns whatever the grid has, so the test below
# keeps to windows at least three columns wide. The row height and the gap
# were constants then, right for the default density only; here they are the
# grid's own, as the step in compact density needs.
_MEASURE_EVERYTHING_JS = """layoutGrid = function(container) {
    chunkChanged(container);
    var cards = container.querySelectorAll('.card-frame, .note-group, .card-placeholder');
    var grid = getComputedStyle(container);
    var _gridRowH = parseFloat(grid.gridAutoRows), _gridGap = parseFloat(grid.rowGap);

    /* ── Pass 1: reset to 1-col, measure natural heights ── */
    cards.forEach(function(card) {
        card.style.gridRow = '';
        card.style.gridColumn = '';
    });
    container.offsetHeight; /* reflow at 1-column width */

    var measurements = [];
    cards.forEach(function(card) {
        var h1 = card.scrollHeight;
        var colSpan = 1;
        if (h1 > _gridColSpan3) colSpan = 3;
        else if (h1 > _gridColSpan2) colSpan = 2;
        measurements.push({ el: card, h1: h1, colSpan: colSpan });
    });

    /* ── Pass 2: apply candidate column spans, re-measure, validate ── */
    measurements.forEach(function(m) {
        if (m.colSpan > 1) {
            m.el.style.gridColumn = 'span ' + m.colSpan;
        }
    });
    if (measurements.some(function(m) { return m.colSpan > 1; })) {
        container.offsetHeight; /* reflow at wider widths */
    }

    measurements.forEach(function(m) {
        var hFinal = m.h1;
        if (m.colSpan > 1) {
            var h2 = m.el.scrollHeight;
            var shrink = (m.h1 - h2) / m.h1;
            if (shrink < _gridShrinkMin) {
                /* Widening didn't help — content is just text-tall, revert */
                m.colSpan = 1;
                m.el.style.gridColumn = '';
                hFinal = m.h1;
            } else {
                hFinal = h2;
            }
        }
        var rowSpan = Math.ceil((hFinal + _gridGap) / (_gridRowH + _gridGap));
        m.el.style.gridRow = 'span ' + rowSpan;
    });

    /* ── Pass 3: final reflow for any reverted cards ── */
    if (measurements.some(function(m) { return m.colSpan === 1; })) {
        container.offsetHeight;
        measurements.forEach(function(m) {
            if (m.colSpan === 1) {
                var h = m.el.scrollHeight;
                var rowSpan = Math.ceil((h + _gridGap) / (_gridRowH + _gridGap));
                m.el.style.gridRow = 'span ' + rowSpan;
            }
        });
    }
}; layoutAllGrids(); true"""


@pytest.mark.parametrize("display_mode", ["cards", "notes"])
def test_kept_measurements_give_the_layout_of_measuring_everything(
    fake_mw, fake_webview_cls, monkeypatch, display_mode
):
    """Two pages get the same fills, image loads, replacement, expanded note
    group, move, resize and density change. One measures every unit of a
    chunk each time; the other is the page as shipped. Every unit must end up
    in the same place with the same spans after each step."""
    tray = _mixed_tray(fake_mw, fake_webview_cls, monkeypatch, display_mode)
    col = fake_mw.col
    keys = _lazy_keys(tray)
    assert len(keys) == 26
    with _open_mixed(tray, col) as page, _open_mixed(tray, col) as reference:
        reference.run_js(_MEASURE_EVERYTHING_JS)
        pages = (page, reference)

        def check(step: str) -> None:
            spin(300)  # resize is debounced; image handlers run after a load
            for p in pages:
                _wait_for_images(p)
            ours, theirs = _units(page), _units(reference)
            assert len(ours) == 26, step
            assert ours == theirs, step

        check("placeholders")
        _fill(tray, pages, keys[0:9])
        check("first fill")
        _fill(tray, pages, keys[12:20] + keys[9:11])
        check("second fill, in two chunks that already hold filled units")
        assert {u["column"] for u in _units(page)} == {"", "span 2", "span 3"}

        nid = col.get_card(int(keys[1])).nid
        note = col.get_note(nid)
        note["Front"] = PROSE
        col.update_note(note)
        tray.refresh_note(col, nid, note.card_ids())
        assert tray._web.evals
        _replay(tray, pages)
        check("a short unit replaced by a long one")

        if display_mode == "notes":
            for p in pages:
                p.run_js(f"{_unit_js(keys[2])}.querySelector('.note-cards-toggle').click(); true")
            request, = [
                c for c in page.drain_pycmds() if c.startswith("lazy_load_note_cards:")
            ]
            tray._on_bridge_cmd(request)
            _replay(tray, pages)
            assert page.run_js(
                "document.querySelectorAll('.note-cards-body.open .card-frame').length"
            ) == 2
            check("a note group expanded")

        for p in pages:
            p.run_js(
                f"placeUnit(document.querySelector('.deck-cards'), {_unit_js(keys[0])},"
                f" {_unit_js(keys[15])}); true"
            )
        check("a long unit moved to another chunk")

        for p in pages:
            p.view.resize(1300, 800)
        check("a wider window")
        assert len({u["left"] for u in _units(page)}) == 4  # columns

        for p in pages:
            p.run_js("setDensity('compact'); true")
        check("compact density")
        _fill(tray, pages, keys[20:] + keys[11:12])
        check("a fill after the resize and the density change")
        for p in pages:
            p.run_js("setDensity(''); true")
            p.view.resize(1000, 800)
        check("back to the first width and density")
    tray.cleanup()


_WATCH_MEASURING_JS = """(function() {
    var height = Object.getOwnPropertyDescriptor(Element.prototype, 'scrollHeight');
    window._measured = new Set();
    Object.defineProperty(Element.prototype, 'scrollHeight', {get: function() {
        if (this.parentNode && this.parentNode.classList.contains('card-chunk')) {
            _measured.add(_selId(this));
        }
        return height.get.call(this);
    }});
})(); true"""


def _measured(page) -> set[str]:
    """The units whose height was read since the last call."""
    return set(page.run_js(
        "(function() { var m = Array.from(_measured); _measured.clear(); return m; })()"
    ))


def test_a_fill_measures_only_the_units_it_fills(mixed_tray, fake_mw):
    keys = _lazy_keys(mixed_tray)
    with _open_mixed(mixed_tray, fake_mw.col) as page:
        _fill(mixed_tray, [page], keys[:15])  # two chunks and half of the third
        _wait_for_images(page)
        page.run_js(_WATCH_MEASURING_JS)

        _fill(mixed_tray, [page], keys[16:18])
        assert _measured(page) == set(keys[16:18])
        _fill(mixed_tray, [page], keys[15:16])  # an image card
        _wait_for_images(page)
        assert _measured(page) == {keys[15]}
        assert _stale_units(page) == []


def test_a_moved_unit_keeps_its_measurement(mixed_tray, fake_mw):
    keys = _lazy_keys(mixed_tray)
    with _open_mixed(mixed_tray, fake_mw.col) as page:
        _fill(mixed_tray, [page], keys)
        _wait_for_images(page)
        before = _units(page)[0]
        page.run_js(_WATCH_MEASURING_JS)

        page.run_js(
            f"placeUnit(document.querySelector('.deck-cards'), {_unit_js(keys[0])},"
            f" {_unit_js(keys[15])}); true"
        )
        assert _measured(page) == set()
        moved = _units(page)[14]
        assert moved["id"] == keys[0]
        assert (moved["row"], moved["column"]) == (before["row"], before["column"])
        assert (moved["width"], moved["height"]) == (before["width"], before["height"])


def test_a_replaced_card_is_measured_anew(mixed_tray, fake_mw):
    col = fake_mw.col
    keys = _lazy_keys(mixed_tray)
    with _open_mixed(mixed_tray, col) as page:
        _fill(mixed_tray, [page], keys)
        _wait_for_images(page)
        assert _units(page)[1]["column"] == ""

        note = col.get_note(col.get_card(int(keys[1])).nid)
        note["Front"] = PROSE
        col.update_note(note)
        mixed_tray.refresh_note(col, note.id, note.card_ids())
        _replay(mixed_tray, [page])
        assert _units(page)[1]["column"] == "span 3"
        assert _stale_units(page) == []


def test_a_card_grows_when_its_image_loads(mixed_tray, fake_mw):
    keys = _lazy_keys(mixed_tray)
    with _open_mixed(mixed_tray, fake_mw.col) as page:
        _fill(mixed_tray, [page], keys[:6])
        _wait_for_images(page)
        assert _units(page)[3]["height"] > IMAGE_HEIGHT
        assert _stale_units(page) == []


def test_a_resized_window_measures_every_card_again(mixed_tray, fake_mw):
    keys = _lazy_keys(mixed_tray)
    with _open_mixed(mixed_tray, fake_mw.col) as page:
        _fill(mixed_tray, [page], keys)
        _wait_for_images(page)
        narrow = _units(page)[0]["chunkWidth"]

        page.view.resize(1300, 800)
        spin(400)  # the resize handler waits for the window to settle
        assert _units(page)[0]["chunkWidth"] > narrow
        assert _stale_units(page) == []


def test_a_density_change_measures_every_card_again(mixed_tray, fake_mw):
    """Also where the chunk keeps its width. In the shipped stylesheet the
    padding around a deck's chunks changes with the density, which the test
    takes away so that only the cards' own padding and the gap change."""
    keys = _lazy_keys(mixed_tray)
    with _open_mixed(mixed_tray, fake_mw.col) as page:
        page.run_js(
            "document.head.insertAdjacentHTML('beforeend',"
            " '<style>.deck-cards { padding: 14px !important; }</style>'); true"
        )
        _fill(mixed_tray, [page], keys)
        _wait_for_images(page)
        before = _units(page)[0]

        page.run_js("setDensity('compact'); true")
        after = _units(page)[0]
        assert after["chunkWidth"] == before["chunkWidth"]
        assert after["row"] != before["row"]
        assert _stale_units(page) == []


def test_a_font_that_arrives_late_measures_filled_cards_again(mixed_tray, fake_mw):
    """Stands in for the font file with a style that changes the text size
    the same way, unseen by the grid, followed by the browser's own event."""
    keys = _lazy_keys(mixed_tray)
    with _open_mixed(mixed_tray, fake_mw.col) as page:
        _fill(mixed_tray, [page], keys[:12])
        _wait_for_images(page)
        before = _units(page)

        page.run_js(
            "document.head.insertAdjacentHTML('beforeend',"
            " '<style>.card-chunk .card-frame * { font-size: 30px !important; }</style>');"
            " document.fonts.dispatchEvent(new Event('loadingdone')); true"
        )
        after = _units(page)
        assert after[4]["height"] > before[4]["height"]  # forty lines of text
        assert _stale_units(page) == []



# ── Row spans ──
#
# A chunk's rows are grid-auto-rows high with the density's gap between them,
# so a unit spanning n rows is n * row + (n - 1) * gap high. The span a unit
# gets has to be the smallest whose box holds its content.

# Each unit's box, and the height its content has in the columns it spans.
_ROW_FIT_JS = """Array.from(document.querySelectorAll('.card-chunk > *')).map(function(unit) {
    var style = getComputedStyle(unit.parentNode);
    var box = unit.getBoundingClientRect().height;
    var span = unit.style.gridRow;
    unit.style.gridRow = '';  /* one row: shorter than any unit's content */
    var content = unit.scrollHeight;
    unit.style.gridRow = span;
    return {id: _selId(unit), box: box, content: content,
            row: parseFloat(style.gridAutoRows), gap: parseFloat(style.rowGap)};
})"""


@pytest.mark.parametrize(
    "density, gap", [("compact", 8), ("comfortable", 14), ("spacious", 22)]
)
def test_a_unit_gets_the_fewest_rows_that_hold_its_content(
    mixed_tray, fake_mw, density, gap
):
    keys = _lazy_keys(mixed_tray)
    with _open_mixed(mixed_tray, fake_mw.col) as page:
        page.run_js(f"setDensity('{density}'); true")
        _fill(mixed_tray, [page], keys)
        _wait_for_images(page)
        units = page.run_js(_ROW_FIT_JS)
        assert len(units) == 26
        assert {(u["row"], u["gap"]) for u in units} == {(10, gap)}
        cut_off = [u for u in units if u["content"] > u["box"]]
        assert cut_off == []
        # One row fewer would still hold the content.
        loose = [u for u in units if u["box"] - (u["row"] + u["gap"]) >= u["content"]]
        assert loose == []
