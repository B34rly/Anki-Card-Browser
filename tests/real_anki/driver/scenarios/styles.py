"""Notetype stylesheets on one page: each notetype styles its own cards and
nothing else, neither another notetype's cards nor the add-on's own parts."""
from __future__ import annotations

import json

from .. import fixtures
from ..steps import NotDriven
from .common import ready, scenario

_STOPS = 5
# Run in the page. Computed styles are compared with sheets switched off and
# on again, so nothing has to be known about what a deck's sheets say.
_HELPERS_JS = """
window._smokeStyles = (function() {
    var PROPS = ['color', 'backgroundColor', 'fontFamily', 'fontSize', 'fontWeight',
                 'letterSpacing', 'lineHeight', 'textAlign', 'display', 'position',
                 'marginTop', 'paddingTop', 'borderTopColor', 'borderTopWidth'];
    var CHROME = ['body', '.root-header', '.header-plus-btn', '.deck-header',
                  '.deck-name', '.card-frame', '.card-top-bar', '.card-tag',
                  '.card-menu-btn', '.card-menu button', '#selection-bar',
                  '.sel-btn', '#selection-count', '#overlay-card', '#toast'];
    function sheets() {
        return Array.from(document.querySelectorAll('#card-sheets style'));
    }
    function snapshot(elements) {
        return elements.map(function(el) {
            var style = getComputedStyle(el);
            return PROPS.map(function(p) { return style[p]; });
        });
    }
    function differences(names, before, after) {
        var found = [];
        before.forEach(function(values, i) {
            values.forEach(function(value, p) {
                if (value !== after[i][p]) {
                    found.push(names[i] + ' ' + PROPS[p] + ': ' + after[i][p]
                        + ' with the sheet, ' + value + ' without');
                }
            });
        });
        return found;
    }
    /* What switching *off* (a list of sheets) off changes for *elements*. */
    function effect(elements, names, off) {
        var withSheets = snapshot(elements);
        off.forEach(function(s) { s.disabled = true; });
        var without = snapshot(elements);
        off.forEach(function(s) { s.disabled = false; });
        return differences(names, without, withSheets);
    }
    function sample(mid) {
        var sides = Array.from(document.querySelectorAll(
            '.card-side[data-notetype="' + mid + '"]')).slice(0, 3);
        var elements = [];
        sides.forEach(function(side) {
            elements.push(side);
            Array.from(side.querySelectorAll('*')).slice(0, 12).forEach(function(el) {
                elements.push(el);
            });
        });
        return elements;
    }
    function names(elements) {
        return elements.map(function(el) {
            return '<' + el.tagName.toLowerCase()
                + (el.className ? '.' + String(el.className).split(' ')[0] : '') + '>';
        });
    }
    return {
        notetypes: function() {
            var seen = {};
            document.querySelectorAll('.card-side[data-notetype]').forEach(function(s) {
                seen[s.dataset.notetype] = true;
            });
            return Object.keys(seen);
        },
        chrome: function() {
            showToast('smoke');
            var present = CHROME.filter(function(s) { return document.querySelector(s); });
            var elements = present.map(function(s) { return document.querySelector(s); });
            return effect(elements, present, sheets());
        },
        cross: function(mid) {
            var elements = sample(mid);
            var others = sheets().filter(function(s) { return s.dataset.notetype !== mid; });
            return effect(elements, names(elements), others);
        },
        own: function(mid) {
            var elements = sample(mid);
            var mine = sheets().filter(function(s) { return s.dataset.notetype === mid; });
            return effect(elements, names(elements), mine).length;
        },
        look: function(mid) {
            var side = document.querySelector('.card-side[data-notetype="' + mid + '"]');
            var rule = side.querySelector('hr');
            return {colour: getComputedStyle(side).color,
                    rule: rule ? getComputedStyle(rule).borderTopColor : null};
        },
        spacing: function() {
            return CHROME.filter(function(s) {
                var el = document.querySelector(s);
                return el && getComputedStyle(el).letterSpacing !== 'normal';
            });
        },
    };
})(), true
"""


@scenario()
def notetype_styles(ctx):
    yield from ready(ctx)
    for stop in range(_STOPS + 1):
        yield ctx.js(
            "window.scrollTo(0, (document.documentElement.scrollHeight"
            f" - window.innerHeight) * {stop / _STOPS})"
        )
        yield ctx.wait(0.3)
        yield from ctx.until_js(
            "Array.from(document.querySelectorAll('.card-placeholder')).filter("
            "function(el) { var r = el.getBoundingClientRect();"
            " return r.bottom > 0 && r.top < window.innerHeight; }).length === 0",
            600, "cards on screen to fill")
    yield ctx.js(_HELPERS_JS)
    mids = yield ctx.js("_smokeStyles.notetypes()")
    ctx.metric("notetypes_with_filled_cards", len(mids))
    ctx.metric("user_agent", (yield ctx.js("navigator.userAgent")))
    if not mids:
        raise NotDriven("no filled card to look at")

    leaked = yield ctx.js("_smokeStyles.chrome()")
    ctx.check(not leaked,
              f"notetype sheets change the add-on's own parts: {leaked[:6]}")
    for mid in mids:
        name = ctx.col.models.get(int(mid))["name"]
        if len(mids) > 1:
            crossed = yield ctx.js(f"_smokeStyles.cross({json.dumps(mid)})")
            ctx.check(not crossed,
                      f"other notetypes' sheets change cards of notetype {mid}: "
                      f"{crossed[:6]}")
        if not (yield ctx.js(f"_smokeStyles.own({json.dumps(mid)})")):
            ctx.note(f"notetype {mid}: its sheet changes nothing on the cards sampled")
        colour = fixtures.CARD_COLOURS.get(name)
        if colour:
            look = yield ctx.js(f"_smokeStyles.look({json.dumps(mid)})")
            ctx.check(look["rule"] in (colour, None),
                      f"{name}: its hr is {look['rule']}, its sheet says {colour}")
            ctx.check(look["colour"] == colour,
                      f"{name}: its text is {look['colour']}, its sheet's "
                      f".card rule says {colour}")
    if len(mids) < 2:
        ctx.note("only one notetype has filled cards: nothing to tell apart")
    elif any(ctx.col.models.get(int(m))["name"] in fixtures.CARD_COLOURS for m in mids):
        spaced = yield ctx.js("_smokeStyles.spacing()")
        ctx.check(not spaced, f"a notetype's letter-spacing reached: {spaced}")
        yield ctx.js(
            "Array.from(document.querySelectorAll('.card-side[data-notetype]'))"
            f".filter(function(s) {{ return s.dataset.notetype !== {json.dumps(mids[0])}; }})[0]"
            ".closest('.card-frame').scrollIntoView({block: 'end'}), true"
        )
        yield ctx.wait(0.8)
    ctx.shot("notetypes")
