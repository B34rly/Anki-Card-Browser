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
        " var button = document.querySelector("
        f"'#card-{cid} .card-menu-btn').getBoundingClientRect();"
        " return {open: menu.classList.contains('open'), top: box.top,"
        " bottom: box.bottom, window: window.innerHeight,"
        " buttonBottom: button.bottom,"
        " contentWidth: menu.scrollWidth, width: menu.clientWidth,"
        " contentHeight: menu.scrollHeight, height: menu.clientHeight}; })()"
    )


def _middle_card(fake_mw) -> int:
    """A card with more than a window's height of cards above and below it."""
    return fake_mw.col.find_cards("deck:Menus")[20]


@pytest.mark.parametrize("fraction", [0.05, 0.25, 0.5, 0.75, 0.92])
def test_the_menu_is_on_screen_in_full(page, menu_tray, fake_mw, fraction):
    box = _open_menu_with_button_at(page, menu_tray, _middle_card(fake_mw), fraction)

    assert box["open"]
    assert box["top"] >= 0
    assert box["bottom"] <= box["window"]
    assert box["contentHeight"] <= box["height"]  # nothing to scroll to


def test_the_menu_does_not_scroll_sideways(page, menu_tray, fake_mw):
    box = _open_menu_with_button_at(page, menu_tray, _middle_card(fake_mw), 0.05)

    assert box["open"]
    assert box["contentWidth"] <= box["width"]


def test_a_menu_opened_again_elsewhere_is_placed_anew(page, menu_tray, fake_mw):
    cid = _middle_card(fake_mw)
    _open_menu_with_button_at(page, menu_tray, cid, 0.5)  # moved up to fit
    page.run_js("closeAllCardMenus(); true")

    box = _open_menu_with_button_at(page, menu_tray, cid, 0.05)

    assert box["top"] >= box["buttonBottom"]  # below its button again


def test_in_a_window_shorter_than_the_menu_every_entry_can_be_scrolled_to(
    qapp, menu_tray, fake_mw
):
    page = DomPage(menu_tray._web.page_html, width=1000, height=400)
    try:
        page.wait_loaded()
        page.run_js("setEditMode(true); true")
        page.pump_bridge(menu_tray)
        cid = _middle_card(fake_mw)
        box = _open_menu_with_button_at(page, menu_tray, cid, 0.5)
        entries = page.run_js(
            f"(function() {{ var menu = document.getElementById('menu-{cid}');"
            " var first = menu.querySelector('.flag-swatch');"
            " var last = menu.querySelector('.card-menu-danger');"
            " menu.scrollTop = 0;"
            " var firstTop = first.getBoundingClientRect().top;"
            " menu.scrollTop = menu.scrollHeight;"
            " return {firstTop: firstTop, last: last.textContent,"
            " lastBottom: last.getBoundingClientRect().bottom}; })()"
        )
    finally:
        page.close()

    assert box["top"] >= 0
    assert box["bottom"] <= box["window"]
    assert box["contentHeight"] > box["height"]  # the menu scrolls inside
    assert entries["firstTop"] >= box["top"]
    assert entries["last"].startswith("Delete card")
    assert entries["lastBottom"] <= box["bottom"]
