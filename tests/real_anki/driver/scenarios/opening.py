"""Opening the browser and scrolling through a deck: what it costs and
whether anything goes wrong."""
from __future__ import annotations

import time

from aqt import mw

from .common import SETTLED_JS, ready, scenario

_SCROLL_STOPS = 6
_FILL_TIMEOUT = 600
# Placeholders on screen, and sections on screen that are still to be mounted.
_UNFILLED_IN_VIEW_JS = """
Array.from(document.querySelectorAll('.card-placeholder, .deck-cards.deferred'))
    .filter(function(el) {
        var r = el.getBoundingClientRect();
        return r.height > 0 && r.bottom > 0 && r.top < window.innerHeight;
    }).length
"""


@scenario(timeout=1500)
def open_browser(ctx):
    """Click Cards in Anki's toolbar; time the page and its first cards."""
    clicked = time.time() * 1000
    yield from ctx.click("#card-browser", web=mw.toolbar.web)
    yield ctx.until(lambda: ctx.browser is not None, 120, "the browser widget")
    yield from ctx.until_js(SETTLED_JS, 1200, "the page to load and show cards")
    timing = yield ctx.js(
        "({origin: performance.timeOrigin, loaded: _smoke.loadedAt,"
        " cards: _smoke.firstCardsAt, agent: navigator.userAgent,"
        " nodes: document.getElementsByTagName('*').length,"
        " height: document.documentElement.scrollHeight,"
        " longest: _smoke.takeLongest()})"
    )
    ctx.metric("user_agent", timing["agent"])
    ctx.metric("python_before_page_ms", round(timing["origin"] - clicked))
    ctx.metric("page_load_ms", round(timing["loaded"] - timing["origin"]))
    if timing["cards"]:
        ctx.metric("first_cards_ms", round(timing["cards"] - clicked))
    else:
        ctx.note("the deck on show has no cards")
    ctx.metric("longest_block_while_opening_ms", timing["longest"])
    ctx.metric("dom_nodes", timing["nodes"])
    ctx.metric("page_height_px", timing["height"])
    ctx.check(ctx.browser.isVisible(), "the browser widget is not visible")


@scenario(timeout=2 * _SCROLL_STOPS * _FILL_TIMEOUT + 60)
def scroll_through_deck(ctx):
    """Scroll to the bottom in steps and back up; every stop fills in."""
    yield from ready(ctx)
    yield ctx.js("_smoke.takeLongest()")
    fractions = [i / _SCROLL_STOPS for i in range(1, _SCROLL_STOPS + 1)]
    fills = []
    for fraction in fractions + fractions[-2::-1] + [0]:
        started = time.monotonic()
        yield ctx.js(
            "window.scrollTo(0, (document.documentElement.scrollHeight"
            f" - window.innerHeight) * {fraction})"
        )
        yield ctx.wait(0.3)
        yield from ctx.until_js(
            f"({_UNFILLED_IN_VIEW_JS}) === 0", _FILL_TIMEOUT,
            f"every card on screen to be filled at {fraction:.0%} of the page",
        )
        fills.append(round((time.monotonic() - started) * 1000))
    ctx.shot("after-scrolling")
    ctx.metric("scroll_stops", len(fills))
    ctx.metric("slowest_stop_ms", max(fills))
    ctx.metric("longest_block_while_scrolling_ms", (yield ctx.js("_smoke.takeLongest()")))
    ctx.note("scrolled with window.scrollTo, not with wheel input")
