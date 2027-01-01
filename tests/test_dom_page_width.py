"""Level-3 tests: the page is no wider than its window, so that it never
scrolls sideways.
"""
from __future__ import annotations

from contextlib import contextmanager

import pytest
from PyQt6.QtCore import QPoint
from PyQt6.QtTest import QTest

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


# ── A hovered card, and what else reaches out of the cards' box ──

# Wraps, so its card spans every column of a wide page.
PROSE = "lorem ipsum dolor sit amet " * 150


@pytest.fixture
def wide_tray(fake_mw, fake_webview_cls, monkeypatch):
    """Deck Wide: a card of long prose among six short ones, and a subdeck."""
    for i in range(7):
        add_basic_note(fake_mw.col, "Wide", f"card {i}", PROSE if i == 3 else "x")
    add_basic_note(fake_mw.col, "Wide::Sub", "subdeck card", "y")
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.set_deck_tree(deck_node(fake_mw.col, "Wide"), "Wide")
    yield tray
    tray.cleanup()


def _card_box(page, cid: int) -> dict:
    return page.run_js(
        f"(function() {{ var card = document.getElementById('card-{cid}');"
        " var r = card.getBoundingClientRect();"
        " var cards = card.closest('.deck-cards').getBoundingClientRect();"
        " return {left: r.left, right: r.right, top: r.top, width: r.width,"
        " hovered: card.matches(':hover'),"
        " cardsLeft: cards.left, cardsRight: cards.right,"
        " content: document.documentElement.scrollWidth,"
        " window: document.documentElement.clientWidth}; })()"
    )


def _hover(page, cid: int) -> dict:
    """Move the mouse onto card *cid*; its box once it has grown."""
    box = _card_box(page, cid)
    QTest.mouseMove(
        page.view.focusProxy(),
        QPoint(int(box["left"] + box["width"] / 2), int(box["top"] + 40)),
    )
    spin(500)  # the growth is a 0.2 s transition
    return _card_box(page, cid)


def test_hovering_a_card_as_wide_as_the_page_does_not_scroll_it_sideways(
    qapp, wide_tray, fake_mw
):
    cid = fake_mw.col.find_cards("deck:Wide -deck:Wide::*")[3]
    with _open_page(wide_tray, 1100) as page:
        before = _card_box(page, cid)
        hovered = _hover(page, cid)

    assert before["width"] > 1000  # it spans the page
    assert hovered["hovered"]
    assert hovered["width"] > before["width"] * 1.02  # and still grows
    assert hovered["right"] > hovered["window"]  # past the window's edge
    assert hovered["content"] <= hovered["window"]


def test_a_hovered_card_of_one_column_grows_inside_the_cards_box(
    qapp, wide_tray, fake_mw
):
    first = fake_mw.col.find_cards("deck:Wide -deck:Wide::*")[0]
    with _open_page(wide_tray, 1100) as page:
        before = _card_box(page, first)
        hovered = _hover(page, first)

    assert before["left"] - before["cardsLeft"] < 30  # at the left edge
    assert hovered["hovered"]
    assert hovered["width"] > before["width"] * 1.02
    assert hovered["left"] >= hovered["cardsLeft"]  # nothing of it is cut


# What is on screen at the middle of each edge of an element: the element
# itself (true) unless it is cut off there or under something else.
_EDGES_ARE_ITS_OWN = """
(function(el) {
    var r = el.getBoundingClientRect();
    var x = (r.left + r.right) / 2, y = (r.top + r.bottom) / 2;
    return [[r.left + 2, y], [r.right - 2, y], [x, r.top + 2], [x, r.bottom - 2]]
        .map(function(p) {
            var at = document.elementFromPoint(p[0], p[1]);
            return !!at && el.contains(at);
        });
})(%s)
"""


@pytest.mark.parametrize("density", ["compact", "comfortable", "spacious"])
def test_menus_and_rings_at_the_edges_of_the_cards_box_are_not_cut(
    qapp, wide_tray, fake_mw, density
):
    cids = fake_mw.col.find_cards("deck:Wide -deck:Wide::*")
    with _open_page(wide_tray, 1100) as page:
        page.run_js(f"setDensity({density!r}); true")
        page.pump_bridge(wide_tray)
        edges = page.run_js(
            "(function() { var cards = document.querySelector('.deck-cards');"
            " var box = cards.getBoundingClientRect();"
            " var units = Array.from(cards.querySelectorAll('.card-frame'))"
            ".map(function(u) { return u.getBoundingClientRect(); });"
            " return {left: Math.min.apply(null, units.map(function(r) {"
            " return r.left; })) - box.left,"
            " right: box.right - Math.max.apply(null, units.map(function(r) {"
            " return r.right; })),"
            " down: getComputedStyle(cards).overflowY}; })()"
        )
        menus = []
        # The last card of the parent deck: its menu reaches below the cards'
        # box, over the subdeck's header. The first: at the left edge.
        for cid in (cids[-1], cids[0]):
            page.run_js(
                f"(function() {{ var card = document.getElementById('card-{cid}');"
                " card.scrollIntoView({block: 'center'});"
                " card.querySelector('.card-menu-btn').click(); return true; })()"
            )
            menus.append(page.run_js(
                _EDGES_ARE_ITS_OWN % f"document.getElementById('menu-{cid}')"
            ))
            page.run_js("closeAllCardMenus(); true")
        # The subdeck header's plus menu hangs over the subdeck's cards.
        page.run_js(
            "(function() { var button = document.querySelector("
            "'.deck-header .header-plus-btn');"
            " button.scrollIntoView({block: 'center'}); button.click();"
            " return true; })()"
        )
        plus = page.run_js(
            _EDGES_ARE_ITS_OWN % "document.querySelector('.plus-menu.open')"
        )

    # The selection's glow is 4 px wide and the keyboard ring ends 4 px out
    # (2 px wide, 2 px away): both fit between a card and the box's edge.
    assert edges["left"] >= 4
    assert edges["right"] >= 4
    assert edges["down"] == "visible"
    assert menus == [[True] * 4] * 2
    assert plus == [True] * 4
