"""Level-3 tests: the plus menu of a deck header holds its rows."""
from __future__ import annotations

import pytest

from webview_harness import DomPage


@pytest.fixture
def page(qapp, tray):
    page = DomPage(tray._web.page_html)
    page.wait_loaded()
    page.run_js("setEditMode(true); true")
    page.pump_bridge(tray)
    yield page
    page.close()


def test_the_rows_of_a_plus_menu_end_inside_it(page):
    menus = page.run_js(
        "Array.from(document.querySelectorAll('.header-plus-btn')).map("
        "function(button) {"
        " button.click();"
        " var menu = document.querySelector('.plus-menu.open');"
        " var box = menu.getBoundingClientRect();"
        " return {right: box.right, rows: Array.from("
        " menu.querySelectorAll('button')).map(function(row) {"
        " return row.getBoundingClientRect().right; })}; })"
    )

    assert len(menus) == 3  # the root's and the two subdecks'
    for menu in menus:
        assert len(menu["rows"]) >= 3
        assert max(menu["rows"]) <= menu["right"]
