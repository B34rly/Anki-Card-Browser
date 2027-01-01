"""Level-3 tests: a button focused from the keyboard shows the tray's focus
ring, under Anki's stylesheet too, and a button focused by a click does not.
"""
from __future__ import annotations

import pytest
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest

from webview_harness import DomPage, spin


@pytest.fixture
def page(qapp, tray, fake_mw):
    """The tray's page in edit mode, its cards filled and one selected, so
    that the selection bar is open."""
    page = DomPage(tray._web.page_html)
    page.wait_loaded()
    page.run_js("setEditMode(true); true")
    page.pump_bridge(tray)
    apple = fake_mw.col._test_cids["apple"]
    page.run_js(f"toggleSelect(document.getElementById('card-{apple}')); true")
    yield page
    page.close()


_FOCUSED = """
(function() {
    var el = document.activeElement;
    var style = getComputedStyle(el);
    return {matches: el.matches(%s), style: style.outlineStyle,
            width: style.outlineWidth, color: style.outlineColor};
})()
"""


def _tab_to(page, selector: str) -> dict:
    """Press Tab until a *selector* element has the focus; its outline."""
    found = {"matches": False}
    for _ in range(80):
        QTest.keyClick(page.view.focusProxy(), Qt.Key.Key_Tab)
        spin(20)
        found = page.run_js(_FOCUSED % repr(selector))
        if found["matches"]:
            break
    return found


@pytest.mark.parametrize("selector", [
    ".deck-btn", ".card-menu-btn", "#selection-bar .sel-btn",
])
def test_a_button_reached_with_tab_shows_the_focus_ring(page, selector):
    found = _tab_to(page, selector)

    assert found["matches"]
    assert found["style"] == "solid"
    assert found["width"] == "2px"
    assert not found["color"].endswith(", 0)")  # not transparent


@pytest.mark.parametrize("selector", [".deck-btn", ".card-menu-btn"])
def test_a_clicked_button_shows_no_focus_ring(page, selector):
    box = page.run_js(
        f"(function() {{ var r = document.querySelector({selector!r})"
        ".getBoundingClientRect();"
        " return [r.left + r.width / 2, r.top + r.height / 2]; })()"
    )

    QTest.mouseClick(
        page.view.focusProxy(), Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier, QPoint(int(box[0]), int(box[1])),
    )
    spin(100)
    found = page.run_js(_FOCUSED % repr(selector))

    assert found["matches"]  # the click did focus it
    assert found["style"] == "none"
