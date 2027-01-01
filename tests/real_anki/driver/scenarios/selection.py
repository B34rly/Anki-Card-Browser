"""Selecting cards with the mouse and the keyboard, and what the selection
bar and the toast do while a selection is open."""
from __future__ import annotations

from aqt.qt import Qt

from .common import (
    SETTLED_JS,
    SLOW,
    card,
    menu_action,
    ready,
    scenario,
    toast,
    undo,
    unit_count,
)

_CTRL = Qt.KeyboardModifier.ControlModifier
_SHIFT = Qt.KeyboardModifier.ShiftModifier
_SELECTED_JS = "_selected.size"
# Where the bar and the toast are, and whether they can be seen.
_BAR_JS = """
(function() {
    function box(el) {
        if (!el) return null;
        var r = el.getBoundingClientRect(), style = getComputedStyle(el);
        return {left: r.left, right: r.right, top: r.top, bottom: r.bottom,
                shown: style.visibility !== 'hidden' && parseFloat(style.opacity) > 0.5};
    }
    return {bar: box(document.getElementById('selection-bar')),
            toast: box(document.getElementById('toast')),
            width: window.innerWidth, height: window.innerHeight};
})()
"""


def _inside(box: dict, view: dict) -> bool:
    return (box["left"] >= 0 and box["top"] >= 0
            and box["right"] <= view["width"] and box["bottom"] <= view["height"])


@scenario()
def select_cards(ctx):
    """Ctrl-click, Shift-click a range, invert, select all, Escape."""
    cids = yield from ready(ctx, cards=4)
    total = yield unit_count(ctx)
    yield from ctx.click(f"#card-{cids[0]} .card-content", modifiers=_CTRL)
    ctx.check((yield ctx.js(_SELECTED_JS)) == 1, "a Ctrl-click did not select one card")
    yield ctx.wait(0.4)
    view = yield ctx.js(_BAR_JS)
    ctx.check(view["bar"]["shown"], "the selection bar is not visible with a card selected")
    ctx.check(_inside(view["bar"], view),
              f"the selection bar reaches outside the window: {view['bar']} in "
              f"{view['width']}x{view['height']}")
    ctx.shot("one-selected")

    yield from ctx.click(f"#card-{cids[3]} .card-content", modifiers=_SHIFT)
    ctx.check((yield ctx.js(_SELECTED_JS)) == 4,
              "a Shift-click on the fourth card did not select the four")
    ctx.shot("range")

    yield from ctx.click("#selection-bar button[onclick='invertSelection()']")
    ctx.check((yield ctx.js(_SELECTED_JS)) == total - 4,
              f"inverting 4 of {total} did not select the other {total - 4}")

    yield from ctx.key(Qt.Key.Key_A, _CTRL)
    ctx.check((yield ctx.js(_SELECTED_JS)) == total,
              f"Ctrl+A did not select all {total} units")
    ctx.shot("all")

    yield from ctx.key(Qt.Key.Key_Escape)
    ctx.check((yield ctx.js(_SELECTED_JS)) == 0, "Escape did not clear the selection")
    yield ctx.wait(0.4)
    view = yield ctx.js(_BAR_JS)
    ctx.check(not view["bar"]["shown"] or view["bar"]["top"] >= view["height"],
              "the selection bar is still on screen with nothing selected")


@scenario()
def toast_above_selection_bar(ctx):
    """With a selection open, an action on another card toasts above the bar."""
    cids = yield from ready(ctx, cards=3)
    queue = card(ctx, cids[2]).queue
    yield from ctx.click(f"#card-{cids[0]} .card-content", modifiers=_CTRL)
    yield from menu_action(ctx, cids[2], "suspend")
    text = yield from toast(ctx)
    yield ctx.wait(0.4)
    view = yield ctx.js(_BAR_JS)
    ctx.shot("toast-and-bar")
    ctx.metric("toast", text)
    assert view["bar"] and view["toast"], (
        "the page was rendered again under the toast: no selection bar or toast left")
    ctx.check(view["bar"]["shown"], "the selection bar closed after an action on another card")
    ctx.check(view["toast"]["shown"] and _inside(view["toast"], view),
              f"the toast is not fully on screen: {view['toast']}")
    ctx.check(view["toast"]["bottom"] <= view["bar"]["top"],
              f"the toast (bottom {view['toast']['bottom']:.0f}) is not above the "
              f"selection bar (top {view['bar']['top']:.0f})")
    yield from undo(ctx, "undo to unsuspend",
                    lambda: card(ctx, cids[2]).queue == queue)


@scenario()
def flag_keeps_selection(ctx):
    """Flagging one card from its menu leaves other cards selected."""
    cids = yield from ready(ctx, cards=3)
    yield from ctx.click(f"#card-{cids[0]} .card-content", modifiers=_CTRL)
    yield from menu_action(ctx, cids[2], "flag_2")
    yield ctx.until(lambda: card(ctx, cids[2]).user_flag() == 2, 10, "the flag to be set")
    yield ctx.wait(1)
    yield from ctx.until_js(SETTLED_JS, SLOW, "the page to settle")
    ctx.shot("after-flag")
    ctx.check((yield ctx.js(_SELECTED_JS)) == 1,
              "the selection was lost when another card was flagged")
    yield from undo(ctx, "undo to clear the flag",
                    lambda: card(ctx, cids[2]).user_flag() == 0)
