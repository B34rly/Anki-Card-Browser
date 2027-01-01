"""Level-3 tests: the page is no wider than its window, so that it never
scrolls sideways.
"""
from __future__ import annotations

import pytest

from conftest import add_basic_note, deck_node, make_tray
from webview_harness import DomPage


@pytest.fixture
def subdeck_tray(fake_mw, fake_webview_cls, monkeypatch):
    """Deck Narrow with a subdeck, whose header has the count and buttons."""
    add_basic_note(fake_mw.col, "Narrow", "own card", "x")
    add_basic_note(fake_mw.col, "Narrow::Sub", "subdeck card", "y")
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.set_deck_tree(deck_node(fake_mw.col, "Narrow"), "Narrow")
    yield tray
    tray.cleanup()


def _sideways_overflow(page) -> dict:
    return page.run_js(
        "({columns: getComputedStyle(document.querySelector('.card-chunk'))"
        ".gridTemplateColumns.split(' ').length,"
        " buttons: document.querySelectorAll('.deck-header .deck-btn').length,"
        " content: document.documentElement.scrollWidth,"
        " window: document.documentElement.clientWidth})"
    )


@pytest.mark.xfail(
    strict=True,
    reason="defect 3 of #17: a subdeck header's count and buttons do not "
           "shrink or wrap and reach past the edge of a narrow page",
)
@pytest.mark.parametrize("width", [330, 380, 420])
@pytest.mark.parametrize("edit_mode", [True, False])
def test_a_one_column_page_does_not_scroll_sideways(
    qapp, subdeck_tray, width, edit_mode
):
    page = DomPage(subdeck_tray._web.page_html, width=width, height=600)
    try:
        page.wait_loaded()
        page.run_js(f"setEditMode({'true' if edit_mode else 'false'}); true")
        page.pump_bridge(subdeck_tray)
        found = _sideways_overflow(page)
    finally:
        page.close()

    assert found["columns"] == 1
    assert found["buttons"] == 2  # the subdeck's header with both its buttons
    assert found["content"] <= found["window"]
