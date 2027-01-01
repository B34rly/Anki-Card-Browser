"""Steps shared by the scenarios."""
from __future__ import annotations

import json

from aqt import mw
from aqt.qt import QPoint, Qt, QTreeWidgetItemIterator
from PyQt6.QtTest import QTest

from ..steps import NotDriven, StepTimeout

# The page is showing what it is going to show: loaded, and either it has no
# cards at all or a filled one is on screen.
SETTLED_JS = """
(document.readyState === 'complete' && typeof layoutGrid === 'function' && (
    !document.querySelector('.card-frame, .card-row')
    || !!document.querySelector('.card-row')
    || !!(window._smoke && _smoke.firstCardsAt)))
"""
ORIGIN_JS = "performance.timeOrigin"
# closeOverlay() on a closed overlay would leave its close timer running, and
# an overlay opened in that time does not show.
_RESET_JS = (
    "(document.getElementById('overlay').classList.contains('open') && closeOverlay(),"
    " clearSelection(), closeAllCardMenus(), window.scrollTo(0, 0), true)"
)
_CTRL = Qt.KeyboardModifier.ControlModifier
_FILLED = ".card-frame[data-cid]:not(.card-placeholder)"
_TOAST_JS = (
    "(function(){var t = document.getElementById('toast');"
    " return t && t.classList.contains('visible') ? t.textContent : null;})()"
)

# How long to wait where a re-render of a very large page may be in the way.
SLOW = 600


def scenario(timeout: int = 900):
    def mark(function):
        function.timeout = timeout
        return function

    return mark


def open_browser(ctx, timeout: float = SLOW):
    """(yield from) Open the browser from Anki's toolbar unless it is open,
    and wait for its page."""
    if ctx.browser is None or not ctx.browser.isVisible():
        yield from ctx.click("#card-browser", web=mw.toolbar.web)
        yield ctx.until(lambda: ctx.browser is not None, 60, "the browser widget")
    yield from ctx.until_js(SETTLED_JS, timeout, "the page to load and show cards")


def ready(ctx, cards: int = 1):
    """(yield from) The browser open on its first deck with nothing left over
    from an earlier scenario: no filter, selection, overlay or table view.

    Returns the ids of the first *cards* filled cards, and gives the scenario
    up as not driven if the deck has fewer.
    """
    yield from open_browser(ctx)
    yield from settled(ctx)
    browser = ctx.browser
    if browser.tray.table_view:
        yield from rerender(ctx, browser._on_view_toggled)
    if filters_active(browser):
        yield from rerender(ctx, browser._clear_all_filters)
    yield ctx.js(_RESET_JS)
    yield ctx.wait(0.4)
    if not cards:
        return []
    cids = yield ctx.js(
        f"Array.from(document.querySelectorAll({json.dumps(_FILLED)}))"
        f".slice(0, {cards}).map(function(el) {{ return el.dataset.cid; }})"
    )
    if len(cids) < cards:
        raise NotDriven(f"needs {cards} filled cards on screen; the deck shows {len(cids)}")
    return cids


def filters_active(browser) -> bool:
    return bool(
        browser._card_search.text()
        or browser._tag_combo.currentIndex() > 0
        or any(chip.isChecked() for chip in browser._chip_buttons.values())
    )


def rerender(ctx, trigger, timeout: float = SLOW):
    """(yield from) Call *trigger* and wait for the new page it leads to."""
    origin = yield ctx.js(ORIGIN_JS)
    trigger()
    yield from ctx.until_js(
        f"(performance.timeOrigin !== {origin!r} && {SETTLED_JS})",
        timeout, "the page to be rendered again",
    )


# A card's menu button, once its card is filled; a card that a re-render left
# as a placeholder is scrolled to, which has it filled.
_MENU_BUTTON_JS = """
(function(cid) {
    var button = document.querySelector('#card-' + cid + ' .card-menu-btn');
    if (button) return true;
    var waiting = document.getElementById('lazy-' + cid);
    if (waiting) waiting.scrollIntoView({block: 'center'});
    return false;
})('%s')
"""


def menu_action(ctx, cid: str, action: str):
    """(yield from) Open a card's menu and click one of its entries.

    The card is first brought near the top of the window, where its menu has
    room to open downwards (layout.card_menu_on_screen checks the rest).
    """
    yield from ctx.until_js(_MENU_BUTTON_JS % cid, SLOW, f"card {cid} to be filled")
    yield ctx.js(
        f"window.scrollBy(0, document.querySelector('#card-{cid} .card-menu-btn')"
        ".getBoundingClientRect().top - 60), true"
    )
    yield ctx.wait(0.3)
    yield from ctx.click(f"#card-{cid} .card-menu-btn")
    yield from ctx.until_js(
        f"document.getElementById('menu-{cid}').classList.contains('open')", 10,
        f"the menu of card {cid} to open after a click on its button")
    yield from ctx.click(f"#menu-{cid} button[onclick*=\"'{action}'\"]")


def select_one(ctx, cid: str):
    """(yield from) Ctrl-click a card and see it become the selection."""
    yield from ctx.click(f"#card-{cid} .card-content", modifiers=_CTRL)
    yield from ctx.until_js(
        f"_selected.size === 1 && _selected.has('{cid}')", 10,
        f"a Ctrl-click to select card {cid}")
    yield ctx.wait(0.4)  # the selection bar slides in


def sidebar_items(browser) -> list:
    """Every row of the sidebar tree, top to bottom."""
    items = []
    walker = QTreeWidgetItemIterator(browser._sidebar._tree)
    while walker.value():
        items.append(walker.value())
        walker += 1
    return items


def sidebar_row(browser, *path: str):
    """The sidebar row reached by these labels from the top, or None."""
    tree = browser._sidebar._tree
    rows = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    found = None
    for label in path:
        found = next((r for r in rows if r.text(0) == label), None)
        if found is None:
            return None
        rows = [found.child(i) for i in range(found.childCount())]
    return found


def click_row(browser, item, on_arrow: bool = False, modifiers=None) -> None:
    """A real click on a sidebar row, or on the arrow that expands it."""
    tree = browser._sidebar._tree
    tree.scrollToItem(item)
    rect = tree.visualItemRect(item)
    point = rect.center()
    if on_arrow:
        point = QPoint(rect.left() - tree.indentation() // 2, rect.center().y())
    QTest.mouseClick(
        tree.viewport(), Qt.MouseButton.LeftButton,
        modifiers or Qt.KeyboardModifier.NoModifier, point,
    )


def acted(ctx, origin, action: str):
    """(yield from) After an action's effect reached the collection: was its
    toast shown, and was the page updated in place? Returns the toast."""
    text = None
    try:
        text = yield from toast(ctx, timeout=3)
    except StepTimeout:
        ctx.check(False, f"{action}: no toast was shown")
    yield from _note_render(ctx, origin, action)
    return text


def _note_render(ctx, origin, action: str):
    """(yield from) Wait for the page to settle, and note it if *action* had
    the whole page rendered again."""
    yield from settled(ctx)
    page = yield ctx.js(
        "({origin: performance.timeOrigin,"
        " load: _smoke.loadedAt - performance.timeOrigin})")
    if page["origin"] != origin:
        ctx.note(f"{action}: the whole page was rendered again "
                 f"(page load {page['load']:,.0f} ms)")


def card_looks(ctx, cid: str, css_class: str, wanted: bool, timeout: float = SLOW):
    """(yield from) Wait for a card's element to have, or lose, a class."""
    yield from ctx.until_js(
        f"(function() {{ var el = document.getElementById('card-{cid}');"
        f" return !!el && el.classList.contains('{css_class}') === "
        f"{'true' if wanted else 'false'}; }})()",
        timeout, f"card {cid} to {'look' if wanted else 'stop looking'} {css_class}",
    )


def undo(ctx, what: str, predicate):
    """(yield from) Click the browser's undo button and wait for the
    collection to show *what*, then for the page."""
    origin = yield ctx.js(ORIGIN_JS)
    yield from ctx.press(ctx.browser._undo_btn)
    yield ctx.until(predicate, 30, f"the collection to show: {what}")
    yield from _note_render(ctx, origin, "undo")


def settled(ctx):
    """(yield from) Wait out a page render that an op has just set off.

    The op's callbacks run on the main thread right after its effect reaches
    the collection; a render they start shows first as a web view waiting for
    its new document.
    """
    yield ctx.wait(0.4)
    yield ctx.until(lambda: ctx.web._domDone, SLOW, "the web view's new document")
    yield from ctx.until_js(SETTLED_JS, SLOW, "the page to settle")


def card(ctx, cid: str):
    return ctx.col.get_card(int(cid))


def toast(ctx, timeout: float = 10):
    """(yield from) The text of the toast, once one shows."""
    return (yield from ctx.until_js(_TOAST_JS, timeout, "a toast"))


def unit_count(ctx):
    """A step: how many units (cards, groups, rows) the page holds."""
    return ctx.js("unitIds(false).length")
