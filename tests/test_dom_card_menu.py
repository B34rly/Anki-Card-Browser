"""Level-3 tests: a card's menu, opened from its button, is on screen in full
and no wider than its box, wherever in the window the button is.
"""
from __future__ import annotations

import pytest

from conftest import add_basic_note, deck_node, make_tray
from webview_harness import DomPage

# The height of the page in an Anki window of the default size.
PAGE_HEIGHT = 726


@pytest.fixture
def menu_tray(fake_mw, fake_webview_cls, monkeypatch):
    """Deck Menus: forty short cards, several windows' height of them."""
    for i in range(40):
        add_basic_note(fake_mw.col, "Menus", f"card {i}", "line<br>" * 6)
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.set_deck_tree(deck_node(fake_mw.col, "Menus"), "Menus")
    yield tray
    tray.cleanup()


@pytest.fixture
def page(qapp, menu_tray):
    page = DomPage(menu_tray._web.page_html, width=1000, height=PAGE_HEIGHT)
    page.wait_loaded()
    page.run_js("setEditMode(true); true")
    page.pump_bridge(menu_tray)
    yield page
    page.close()


def _open_menu_with_button_at(page, tray, cid: int, fraction: float) -> dict:
    """Open card *cid*'s menu with its button *fraction* of the way down the
    window; the menu's box and the window's height."""
    place = (
        f"(function() {{ var button = document.querySelector("
        f"'#card-{cid} .card-menu-btn');"
        f" window.scrollBy(0, button.getBoundingClientRect().top"
        f" - window.innerHeight * {fraction}); return true; }})()"
    )
    page.run_js(place)
    page.pump_bridge(tray)  # cards filled above the button move it
    page.run_js(place)
    page.run_js(f"document.querySelector('#card-{cid} .card-menu-btn').click(); true")
    return page.run_js(
        f"(function() {{ var menu = document.getElementById('menu-{cid}');"
        " var box = menu.getBoundingClientRect();"
        " return {open: menu.classList.contains('open'), top: box.top,"
        " bottom: box.bottom, window: window.innerHeight,"
        " contentWidth: menu.scrollWidth, width: menu.clientWidth}; })()"
    )


def _middle_card(fake_mw) -> int:
    """A card with more than a window's height of cards above and below it."""
    return fake_mw.col.find_cards("deck:Menus")[20]


_CUT_OFF = pytest.mark.xfail(
    strict=True,
    reason="defect 1 of #17: a menu that fits neither below nor above its "
           "button is opened above it anyway and is cut off at the top",
)


# From a button near the bottom the page first jumps to bring the card's foot
# into view, and the menu then reaches the top edge to within a few pixels:
# on or off screen by the height the font gives its rows.
_CUT_OFF_BY_SOME_FONTS = pytest.mark.xfail(
    strict=False,
    reason="defect 1 of #17, as above: cut off by 2 px with CI's font, on "
           "screen by 1 px with others",
)


@pytest.mark.parametrize("fraction", [
    0.05,
    pytest.param(0.25, marks=_CUT_OFF),
    pytest.param(0.5, marks=_CUT_OFF),
    pytest.param(0.92, marks=_CUT_OFF_BY_SOME_FONTS),
])
def test_the_menu_is_on_screen_in_full(page, menu_tray, fake_mw, fraction):
    box = _open_menu_with_button_at(page, menu_tray, _middle_card(fake_mw), fraction)

    assert box["open"]
    assert box["top"] >= 0
    assert box["bottom"] <= box["window"]


@pytest.mark.xfail(
    strict=True,
    reason="defect 2 of #17: Anki's `button { margin: 0 4px }` makes the "
           "menu's full-width entries 8 px wider than the menu",
)
def test_the_menu_does_not_scroll_sideways(page, menu_tray, fake_mw):
    box = _open_menu_with_button_at(page, menu_tray, _middle_card(fake_mw), 0.05)

    assert box["open"]
    assert box["contentWidth"] <= box["width"]
