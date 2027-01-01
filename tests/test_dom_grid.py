"""Level-3 DOM tests: measuring cards and giving them their grid spans."""
from __future__ import annotations

from contextlib import contextmanager

import pytest

from conftest import add_basic_note, deck_node, make_tray
from webview_harness import DomPage

# Wraps, so it is tall in one column and much shorter across several.
PROSE = "lorem ipsum dolor sit amet " * 150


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
