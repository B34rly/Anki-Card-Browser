"""Leaving the browser and coming back, and closing the profile under it."""
from __future__ import annotations

from aqt import mw
from aqt.qt import QTimer

from .common import SETTLED_JS, open_browser, ready, scenario


@scenario()
def close_and_reopen(ctx):
    """Decks in Anki's toolbar leaves the browser; Cards brings it back."""
    yield from ready(ctx, cards=0)
    yield ctx.js("window.scrollTo(0, 700), true")
    yield ctx.wait(0.5)
    web = ctx.web
    before = yield ctx.js("({origin: performance.timeOrigin, y: window.scrollY})")
    yield from ctx.click("#decks", web=mw.toolbar.web)
    yield ctx.until(lambda: ctx.browser is None, 15, "the browser to go away")
    yield ctx.wait(0.5)
    ctx.check(mw.web.isVisible(), "Anki's deck list did not come back")
    ctx.shot("closed")
    yield from ctx.click("#card-browser", web=mw.toolbar.web)
    yield ctx.until(lambda: ctx.browser is not None, 15, "the browser to come back")
    yield from ctx.until_js(SETTLED_JS, 300, "the page after reopening")
    yield ctx.wait(0.5)
    after = yield ctx.js("({origin: performance.timeOrigin, y: window.scrollY})")
    ctx.check(ctx.web is web, "reopening built a new web view")
    if after["origin"] != before["origin"]:
        ctx.note("reopening rendered the page again")
    ctx.check(abs(after["y"] - before["y"]) <= 2,
              f"the page was at {before['y']:.0f} px before closing and is at "
              f"{after['y']:.0f} px after reopening")
    ctx.shot("reopened")


@scenario()
def close_profile_with_browser_open(ctx):
    """Switch profile with the browser on show, open the profile again, and
    open the browser again."""
    yield from ready(ctx, cards=0)
    QTimer.singleShot(0, mw.unloadProfileAndShowProfileManager)
    yield ctx.until(lambda: mw.col is None, 60, "the profile to close")
    yield ctx.until(lambda: mw.profileDiag.isVisible(), 20, "Anki's profile window")
    yield ctx.wait(1)
    ctx.shot("profile-closed")
    ctx.check(ctx.browser is None, "the browser is still up with no profile open")
    yield from ctx.press(mw.profileForm.login)
    yield ctx.until(lambda: mw.col is not None, 60, "the profile to open again")
    yield ctx.until(mw.isVisible, 20, "Anki's main window")
    yield ctx.wait(1)
    yield from open_browser(ctx)
    cards = yield ctx.js("document.querySelectorAll('.card-frame').length")
    ctx.check(cards > 0 or mw.col.card_count() == 0,
              "the browser shows no cards after the profile was opened again")
    ctx.shot("reopened")
