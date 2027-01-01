"""Level-3 tests: the page is no wider than its window, so that it never
scrolls sideways.
"""
from __future__ import annotations

from contextlib import contextmanager

import pytest

from conftest import add_basic_note, deck_node, make_tray
from webview_harness import DomPage, spin


@pytest.fixture
def subdeck_tray(fake_mw, fake_webview_cls, monkeypatch):
    """Deck Narrow with a subdeck, whose header has the count and buttons, and
    enough cards below that header to scroll it to the top of a page."""
    add_basic_note(fake_mw.col, "Narrow", "own card", "x")
    for i in range(12):
        add_basic_note(fake_mw.col, "Narrow::Sub", f"subdeck card {i}", "y")
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.set_deck_tree(deck_node(fake_mw.col, "Narrow"), "Narrow")
    yield tray
    tray.cleanup()


@contextmanager
def _open_page(tray, width: int, edit_mode: bool = True):
    page = DomPage(tray._web.page_html, width=width, height=600)
    try:
        page.wait_loaded()
        page.run_js(f"setEditMode({'true' if edit_mode else 'false'}); true")
        page.pump_bridge(tray)
        yield page
    finally:
        page.close()


def _sideways_overflow(page) -> dict:
    return page.run_js(
        "({columns: getComputedStyle(document.querySelector('.card-chunk'))"
        ".gridTemplateColumns.split(' ').length,"
        " buttons: document.querySelectorAll('.deck-header .deck-btn').length,"
        " content: document.documentElement.scrollWidth,"
        " window: document.documentElement.clientWidth})"
    )


def _header(page) -> dict:
    """The subdeck header's box, and those of its name and of its count and
    buttons together."""
    return page.run_js(
        "(function() { function box(el) { var r = el.getBoundingClientRect();"
        " return {top: r.top, bottom: r.bottom, left: r.left, right: r.right,"
        " width: r.width, height: r.height}; }"
        " var header = document.querySelector('.deck-header');"
        " return {header: box(header),"
        " name: box(header.querySelector('.deck-name')),"
        " info: box(header.querySelector('.deck-info')),"
        " parts: Array.from(header.querySelectorAll("
        "'.deck-info > button, .deck-info > .card-count')).map(box)}; })()"
    )


@pytest.mark.parametrize("width", [330, 380, 420])
@pytest.mark.parametrize("edit_mode", [True, False])
def test_a_one_column_page_does_not_scroll_sideways(
    qapp, subdeck_tray, width, edit_mode
):
    with _open_page(subdeck_tray, width, edit_mode) as page:
        found = _sideways_overflow(page)

    assert found["columns"] == 1
    assert found["buttons"] == 2  # the subdeck's header with both its buttons
    assert found["content"] <= found["window"]


@pytest.mark.parametrize("width", [330, 420])
def test_a_narrow_header_puts_its_count_and_buttons_below_the_name(
    qapp, subdeck_tray, width
):
    with _open_page(subdeck_tray, width) as page:
        found = _header(page)

    assert found["info"]["top"] >= found["name"]["bottom"]
    assert found["name"]["width"] >= 120
    assert len(found["parts"]) == 4  # plus button, count, two buttons
    for part in found["parts"]:
        assert part["left"] >= found["header"]["left"]
        assert part["right"] <= found["header"]["right"]


def test_a_header_with_room_stays_on_one_line(qapp, subdeck_tray):
    found = {}
    for width in (700, 1000, 1400):
        with _open_page(subdeck_tray, width) as page:
            found[width] = _header(page)

    for header in found.values():
        # The count and buttons are beside the name, at the header's right end.
        assert header["info"]["left"] >= header["name"]["right"]
        assert header["info"]["top"] < header["name"]["bottom"]
        assert header["name"]["top"] < header["info"]["bottom"]
        assert header["header"]["right"] - header["info"]["right"] == 12
        assert len({part["top"] for part in header["parts"][2:]}) == 1
    assert len({header["header"]["height"] for header in found.values()}) == 1


def test_jumping_to_a_deck_on_a_narrow_page_puts_its_header_at_the_top(
    qapp, subdeck_tray, fake_mw
):
    sub = fake_mw.col.decks.id("Narrow::Sub")
    with _open_page(subdeck_tray, 330) as page:
        page.run_js(f"scrollToSection({sub}); true")
        scrolled = -1
        for _ in range(40):  # the scroll is animated
            spin(100)
            now = page.run_js("window.scrollY")
            if now == scrolled and now > 0:
                break
            scrolled = now
        found = _header(page)
        first_card = page.run_js(
            f"document.querySelector('[data-deck-id=\"{sub}\"] .card-frame')"
            ".getBoundingClientRect().top"
        )

    assert scrolled > 0
    assert found["info"]["top"] >= found["name"]["bottom"]  # the tall header
    assert abs(found["header"]["top"]) < 1
    assert first_card >= found["header"]["bottom"]
