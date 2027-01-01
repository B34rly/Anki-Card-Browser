"""The grid at several widths and densities: nothing cut off, nothing on top
of anything else."""
from __future__ import annotations

from aqt import mw

from ..steps import NotDriven
from .common import ready, scenario

_COLUMNS = (1, 2, 3, 5)
_DENSITIES = ("compact", "comfortable", "spacious")
_COLUMNS_JS = (
    "getComputedStyle(document.querySelector('.card-chunk'))"
    ".gridTemplateColumns.split(' ').length"
)
# The width the first chunk needs for a number of columns, from the grid's own
# numbers, and how much wider than the chunk the window is.
_GRID_JS = """
(function() {
    var chunk = document.querySelector('.card-chunk');
    var style = getComputedStyle(chunk);
    return {gap: parseFloat(style.columnGap),
            min: parseFloat(getComputedStyle(document.body)
                .getPropertyValue('--grid-min-col')),
            width: chunk.getBoundingClientRect().width};
})()
"""
# Filled units near the screen whose content is taller than their box, and
# pairs of units near the screen whose boxes intersect.
_FAULTS_JS = """
(function() {
    var reach = window.innerHeight;
    var units = Array.from(document.querySelectorAll('.card-chunk > *'))
        .map(function(el) { return {el: el, r: el.getBoundingClientRect()}; })
        .filter(function(u) { return u.r.bottom > -reach && u.r.top < 2 * reach; });
    var cut = units.filter(function(u) {
        return !u.el.classList.contains('card-placeholder')
            && u.el.scrollHeight > u.r.height + 1;
    }).map(function(u) {
        return u.el.id + ': content ' + u.el.scrollHeight
            + ' px in a box of ' + Math.round(u.r.height) + ' px';
    });
    var overlaps = [];
    for (var i = 0; i < units.length; i++) {
        for (var j = i + 1; j < units.length; j++) {
            var a = units[i].r, b = units[j].r;
            if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1
                    && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) {
                overlaps.push(units[i].el.id + ' and ' + units[j].el.id);
            }
        }
    }
    var width = document.documentElement.clientWidth;
    /* Elements past the right edge that no ancestor clips. */
    function clipped(el) {
        for (var up = el.parentElement; up && up !== document.body; up = up.parentElement) {
            if (getComputedStyle(up).overflowX !== 'visible'
                    && up.getBoundingClientRect().right <= width + 1) return true;
        }
        return false;
    }
    var sideways = document.documentElement.scrollWidth - width;
    var wide = [];
    var all = sideways > 1 ? document.body.getElementsByTagName('*') : [];
    for (var k = 0; k < all.length && wide.length < 4; k++) {
        var right = all[k].getBoundingClientRect().right;
        if (right > width + 1 && getComputedStyle(all[k]).position !== 'fixed'
                && !clipped(all[k])) {
            wide.push('<' + all[k].tagName.toLowerCase() + ' id="' + all[k].id
                + '" class="' + all[k].className + '"> to ' + Math.round(right) + ' px');
        }
    }
    return {units: units.length, cut: cut, overlaps: overlaps,
            sideways: sideways, wide: wide,
            filled: units.filter(function(u) {
                return !u.el.classList.contains('card-placeholder'); }).length};
})()
"""
_UNFILLED_IN_VIEW_JS = """
Array.from(document.querySelectorAll('.card-placeholder')).filter(function(el) {
    var r = el.getBoundingClientRect();
    return r.bottom > 0 && r.top < window.innerHeight;
}).length
"""


@scenario()
def columns_and_densities(ctx):
    """Every density at widths that give 1, 2, 3 and 5 columns."""
    yield from ready(ctx)
    browser = ctx.browser
    start = mw.size()
    screen = mw.screen().size()
    combo = browser._density_combo
    try:
        for density in _DENSITIES:
            combo.setCurrentIndex(combo.findData(density))
            yield ctx.wait(0.3)
            for columns in _COLUMNS:
                yield from _check_layout(ctx, density, columns, screen)
    finally:
        combo.setCurrentIndex(combo.findData("comfortable"))
        mw.resize(start)
        yield ctx.wait(0.5)


def _check_layout(ctx, density: str, columns: int, screen):
    label = f"{density}, {columns} columns"
    got = None
    # The window's panels share a change of width, so close in on it.
    for _ in range(4):
        grid = yield ctx.js(_GRID_JS)
        wanted = columns * grid["min"] + (columns - 1) * grid["gap"] + 24
        width = int(mw.width() + wanted - grid["width"])
        if width > screen.width():
            ctx.note(f"{label}: needs a window {width} px wide, the screen is "
                     f"{screen.width()} px; not checked")
            return
        mw.resize(width, mw.height())
        yield ctx.wait(0.6)
        got = yield ctx.js(_COLUMNS_JS)
        if got == columns:
            break
    if got != columns:
        ctx.note(f"{label}: not reached. Anki's window is {mw.width()} px wide "
                 f"(asked for {width}) and the grid has {got} columns; checked as it is")
        label = f"{density}, {got} columns (wanted {columns})"
    yield ctx.js("window.scrollTo(0, 0)")
    yield from ctx.until_js(
        f"({_UNFILLED_IN_VIEW_JS}) === 0", 120, f"{label}: cards on screen to fill"
    )
    yield ctx.wait(0.4)
    faults = yield ctx.js(_FAULTS_JS)
    ctx.shot(label.replace(", ", "-").replace(" ", "-"))
    ctx.check(faults["filled"] > 0, f"{label}: no filled card near the screen")
    ctx.check(not faults["cut"],
              f"{label}: content cut off in {len(faults['cut'])} of "
              f"{faults['filled']} cards, e.g. {faults['cut'][:3]}")
    ctx.check(faults["sideways"] <= 1,
              f"{label}: the page is {faults['sideways']} px wider than its window "
              f"and scrolls sideways; reaching past the edge: {faults['wide']}")
    ctx.check(not faults["overlaps"],
              f"{label}: {len(faults['overlaps'])} pairs of cards overlap, "
              f"e.g. {faults['overlaps'][:3]}")


# Put a card's menu button a fraction of the way down the window; cards
# filling in above it can move it again, so this is repeated.
_PLACE_BUTTON_JS = """
(function(cid, fraction) {
    var button = document.querySelector('#card-' + cid + ' .card-menu-btn');
    window.scrollBy(0, button.getBoundingClientRect().top - window.innerHeight * fraction);
    return true;
})(%s, %s)
"""
_MENU_FIT_JS = """
(function(cid) {
    var menu = document.getElementById('menu-' + cid);
    var r = menu.getBoundingClientRect();
    var button = document.querySelector('#card-' + cid + ' .card-menu-btn');
    return {top: Math.round(r.top), bottom: Math.round(r.bottom),
            height: Math.round(r.height), window: window.innerHeight,
            button: Math.round(button.getBoundingClientRect().top),
            sideways: menu.scrollWidth - menu.clientWidth,
            scrolls: menu.scrollHeight - menu.clientHeight};
})(%s)
"""
_MENU_PLACES = (0.05, 0.25, 0.5, 0.75, 0.92)


# The shortest filled card with a window's height of page above and below
# it, so that it can be put anywhere in the window.
_SHORT_CARD_JS = """
(function() {
    var page = document.documentElement.scrollHeight, view = window.innerHeight;
    var best = null;
    document.querySelectorAll('.card-frame[data-cid]:not(.card-placeholder)')
        .forEach(function(card) {
            var r = card.getBoundingClientRect();
            var top = r.top + window.scrollY;
            if (top < view || top + r.height > page - view) return;
            if (!best || r.height < best.height) best = {cid: card.dataset.cid, height: r.height};
        });
    return best;
})()
"""
_BUTTON_TOP_JS = (
    "Math.round(document.querySelector('#card-%s .card-menu-btn')"
    ".getBoundingClientRect().top)"
)


@scenario()
def card_menu_on_screen(ctx):
    """A card's menu is on screen in full wherever in the window it opens."""
    yield from ready(ctx)
    yield ctx.js("window.scrollTo(0, 2 * window.innerHeight), true")
    yield ctx.wait(1.5)
    card = yield ctx.js(_SHORT_CARD_JS)
    if not card:
        raise NotDriven("no filled card with a window's height of page above and below")
    cid = card["cid"]
    ctx.metric("card_height_px", round(card["height"]))
    for fraction in _MENU_PLACES:
        for _ in range(3):
            yield ctx.js(_PLACE_BUTTON_JS % (cid, fraction))
            yield ctx.wait(0.3)
        before = yield ctx.js(_BUTTON_TOP_JS % cid)
        yield from ctx.click(f"#card-{cid} .card-menu-btn")
        box = yield ctx.js(_MENU_FIT_JS % cid)
        ctx.shot(f"menu-{round(fraction * 100)}-percent-down")
        if abs(box["button"] - before) > 5:
            ctx.note(f"opening the menu moved the page: its button went from "
                     f"{before} to {box['button']} px")
        where = (f"menu opened from a button {box['button']} px down a page "
                 f"{box['window']} px high")
        ctx.check(box["top"] >= 0 and box["bottom"] <= box["window"],
                  f"{where}: it spans {box['top']} to {box['bottom']} px "
                  f"({box['height']} px high) and is cut off")
        ctx.check(box["sideways"] <= 0,
                  f"{where}: its content is {box['sideways']} px wider than it and "
                  "it has a sideways scrollbar")
        yield ctx.js("closeAllCardMenus(), true")
