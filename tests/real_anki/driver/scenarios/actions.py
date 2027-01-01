"""Card actions through the page's own menus and keys, each checked against
the collection and then undone."""
from __future__ import annotations

from anki.consts import (
    CARD_TYPE_NEW,
    CARD_TYPE_REV,
    QUEUE_TYPE_MANUALLY_BURIED,
    QUEUE_TYPE_SUSPENDED,
)
from aqt.qt import QDialogButtonBox, QLineEdit, QPushButton, Qt

from .common import (
    ORIGIN_JS,
    SLOW,
    acted,
    card,
    card_looks,
    menu_action,
    ready,
    scenario,
    undo,
)

_CTRL = Qt.KeyboardModifier.ControlModifier
_DUE_IN_DAYS = 5


def _changes(ctx, what: str, predicate, timeout: float = 15):
    """A step: wait for the collection to show *what*."""
    return ctx.until(predicate, timeout, f"the collection to show: {what}")


@scenario()
def suspend_and_unsuspend(ctx):
    cid, = yield from ready(ctx, cards=1)
    queue = card(ctx, cid).queue
    origin = yield ctx.js(ORIGIN_JS)
    yield from menu_action(ctx, cid, "suspend")
    yield _changes(ctx, "the card suspended",
                   lambda: card(ctx, cid).queue == QUEUE_TYPE_SUSPENDED)
    ctx.metric("toast", (yield from acted(ctx, origin, "suspend")))
    yield from card_looks(ctx, cid, "suspended", True)
    ctx.shot("suspended")
    origin = yield ctx.js(ORIGIN_JS)
    yield from menu_action(ctx, cid, "unsuspend")
    yield _changes(ctx, "the card unsuspended", lambda: card(ctx, cid).queue == queue)
    yield from acted(ctx, origin, "unsuspend")
    yield from card_looks(ctx, cid, "suspended", False)
    yield from undo(ctx, "undo suspends it again",
                    lambda: card(ctx, cid).queue == QUEUE_TYPE_SUSPENDED)
    yield from undo(ctx, "a second undo restores it",
                    lambda: card(ctx, cid).queue == queue)
    yield from card_looks(ctx, cid, "suspended", False)


@scenario()
def flag(ctx):
    cid, = yield from ready(ctx, cards=1)
    origin = yield ctx.js(ORIGIN_JS)
    yield from menu_action(ctx, cid, "flag_3")
    yield _changes(ctx, "flag 3", lambda: card(ctx, cid).user_flag() == 3)
    ctx.metric("toast", (yield from acted(ctx, origin, "flag")))
    yield from ctx.until_js(
        f"!!document.querySelector('#card-{cid} .card-flag')", SLOW,
        "the card to show its flag")
    ctx.shot("flagged")
    yield from undo(ctx, "undo clears the flag", lambda: card(ctx, cid).user_flag() == 0)
    yield from ctx.until_js(
        f"!!document.getElementById('card-{cid}')"
        f" && !document.querySelector('#card-{cid} .card-flag')", SLOW,
        "the flag to leave the card after undo")


@scenario()
def bury(ctx):
    cid, = yield from ready(ctx, cards=1)
    queue = card(ctx, cid).queue
    origin = yield ctx.js(ORIGIN_JS)
    yield from menu_action(ctx, cid, "bury")
    yield _changes(ctx, "the card buried",
                   lambda: card(ctx, cid).queue == QUEUE_TYPE_MANUALLY_BURIED)
    ctx.metric("toast", (yield from acted(ctx, origin, "bury")))
    ctx.shot("buried")
    yield from undo(ctx, "undo unburies it", lambda: card(ctx, cid).queue == queue)


@scenario()
def toggle_mark_with_ctrl_k(ctx):
    cid, = yield from ready(ctx, cards=1)

    def marked() -> bool:
        return card(ctx, cid).note().has_tag("marked")

    assert not marked(), "the first card's note is marked before the scenario"
    yield from ctx.click(f"#card-{cid} .card-content", modifiers=_CTRL)
    origin = yield ctx.js(ORIGIN_JS)
    yield from ctx.key(Qt.Key.Key_K, _CTRL)
    yield _changes(ctx, "the note marked", marked)
    ctx.metric("toast", (yield from acted(ctx, origin, "toggle mark")))
    ctx.shot("marked")
    yield from ctx.click(f"#card-{cid} .card-content", modifiers=_CTRL)
    yield from ctx.key(Qt.Key.Key_K, _CTRL)
    yield _changes(ctx, "the mark removed", lambda: not marked())
    yield from undo(ctx, "undo marks it again", marked)
    yield from undo(ctx, "a second undo unmarks it", lambda: not marked())


@scenario()
def set_due_date_then_forget(ctx):
    """Anki's own prompt is answered with a number of days; Forget then
    makes the card new again."""
    cid, = yield from ready(ctx, cards=1)
    before = card(ctx, cid)
    today = ctx.col.sched.today
    origin = yield ctx.js(ORIGIN_JS)
    yield from menu_action(ctx, cid, "set_due")
    prompt = yield ctx.new_window(10, "Anki's Set due date prompt")
    ctx.shot("prompt")
    box = prompt.findChild(QLineEdit)
    assert box is not None, "the Set due date prompt has no text box"
    box.selectAll()
    yield from ctx.type_into(box, str(_DUE_IN_DAYS))
    ok = prompt.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
    yield from ctx.press(ok)
    yield _changes(
        ctx, f"the card a review card due in {_DUE_IN_DAYS} days",
        lambda: (card(ctx, cid).type, card(ctx, cid).due)
        == (CARD_TYPE_REV, today + _DUE_IN_DAYS),
    )
    ctx.metric("toast", (yield from acted(ctx, origin, "set due date")))
    ctx.shot("due-date-set")

    origin = yield ctx.js(ORIGIN_JS)
    yield from menu_action(ctx, cid, "forget")
    yield _changes(ctx, "the card new again", lambda: card(ctx, cid).type == CARD_TYPE_NEW)
    yield from acted(ctx, origin, "forget")
    yield from undo(ctx, "undo of Forget makes it a review card",
                    lambda: card(ctx, cid).type == CARD_TYPE_REV)
    yield from undo(
        ctx, "undo of Set due date restores the card",
        lambda: (card(ctx, cid).type, card(ctx, cid).due) == (before.type, before.due),
    )


@scenario()
def grade_now(ctx):
    """The add-on's own Grade Now dialog, answered with Good."""
    cid, = yield from ready(ctx, cards=1)
    reps = card(ctx, cid).reps
    origin = yield ctx.js(ORIGIN_JS)
    yield from menu_action(ctx, cid, "grade_now")
    dialog = yield ctx.new_window(10, "the Grade Now dialog")
    ctx.shot("dialog")
    good = next((b for b in dialog.findChildren(QPushButton) if b.text() == "Good"), None)
    assert good is not None, "the Grade Now dialog has no Good button"
    yield from ctx.press(good)
    yield _changes(ctx, "one more review of the card", lambda: card(ctx, cid).reps == reps + 1)
    ctx.metric("toast", (yield from acted(ctx, origin, "grade now")))
    ctx.shot("graded")
    yield from undo(ctx, "undo takes the review back", lambda: card(ctx, cid).reps == reps)
