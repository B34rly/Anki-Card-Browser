"""Finding cards: the deck tree, the search box, the tag filter, the notes
and table views, the sidebar's tags."""
from __future__ import annotations

from aqt.qt import Qt
from PyQt6.QtTest import QTest

from ..steps import NotDriven
from .common import (
    click_row,
    filters_active,
    ready,
    rerender,
    scenario,
    settled,
    sidebar_row,
    unit_count,
)

_LEFT = Qt.MouseButton.LeftButton
_NO_MODIFIER = Qt.KeyboardModifier.NoModifier
_CTRL = Qt.KeyboardModifier.ControlModifier
# A word of the first card that a plain-text search will find again.
_WORD_JS = """
(function() {
    var side = document.querySelector('.card-frame:not(.card-placeholder) .card-content');
    var words = (side ? side.innerText : '').match(/[A-Za-z]{5,}/g);
    return words ? words[0] : null;
})()
"""
_SECTION_TOP_JS = """
(function(did) {
    var section = document.querySelector('.deck-section[data-deck-id="' + did + '"]');
    return section ? Math.round(section.getBoundingClientRect().top) : null;
})(%d)
"""


@scenario()
def click_deck_in_tree(ctx):
    """A click on a subdeck in the sidebar brings its section into view."""
    yield from ready(ctx)
    browser = ctx.browser
    decks = sidebar_row(browser, "Decks")
    assert decks is not None, "the sidebar has no Decks row"
    if decks.childCount() == 0:
        raise NotDriven("the deck on show has no subdecks")
    item = decks.child(decks.childCount() - 1)
    deck_id = browser._sidebar.deck_id_of(item)
    click_row(browser, item)
    top = yield from ctx.until_js(
        f"(function() {{ var top = {_SECTION_TOP_JS % deck_id};"
        " return top !== null && top >= -5 && top < window.innerHeight"
        " ? {top: top} : null; })()",
        60, f"the section of deck {deck_id} to scroll into view",
    )
    ctx.metric("section_top_px", top["top"])


@scenario()
def search_and_clear(ctx):
    """Type a word into the search box, then empty the box again."""
    yield from ready(ctx)
    browser = ctx.browser
    everything = yield unit_count(ctx)
    word = yield ctx.js(_WORD_JS)
    if not word:
        raise NotDriven("no word of five letters on the first card to search for")
    box = browser._card_search
    origin = yield ctx.js("performance.timeOrigin")
    yield from ctx.type_into(box, word)
    yield from ctx.until_js(
        f"(performance.timeOrigin !== {origin!r} && typeof unitIds === 'function'"
        " && document.readyState === 'complete')",
        300, "the page to show the search's results",
    )
    yield ctx.wait(0.5)
    found = yield unit_count(ctx)
    ctx.metric("units_before", everything)
    ctx.metric("units_found", found)
    ctx.check(0 < found <= everything,
              f"a search for a word of the first card shows {found} of {everything} units")
    ctx.check(browser._match_label.isVisible(), "no match count beside the search box")
    ctx.shot("search")

    def clear() -> None:
        box.setFocus()
        QTest.keyClick(box, Qt.Key.Key_A, _CTRL)
        QTest.keyClick(box, Qt.Key.Key_Delete)

    yield from rerender(ctx, clear)
    ctx.check(not filters_active(browser), "the search box is not empty after clearing it")
    yield from _check_restored(ctx, everything, "clearing the search")
    ctx.check(not browser._match_label.isVisible(),
              "the match count is still shown after clearing the search")


@scenario()
def tag_filter(ctx):
    """Open the filter panel, pick a tag from its list, then all tags again."""
    yield from ready(ctx)
    browser = ctx.browser
    everything = yield unit_count(ctx)
    yield from ctx.press(browser._filter_btn)
    ctx.check(browser._filter_panel.isVisible(), "the filter panel did not open")
    combo = browser._tag_combo
    yield from ctx.press(combo)
    popup = combo.view()
    yield ctx.until(popup.isVisible, 30, "the tag list to open")
    ctx.metric("tags_listed", combo.count() - 1)
    if combo.count() < 2:
        combo.hidePopup()
        raise NotDriven("the deck on show has no tags")
    ctx.shot("tag-list")
    # Qt drops a release that follows the list's opening too closely.
    yield ctx.wait(0.6)
    origin = yield ctx.js("performance.timeOrigin")
    row = popup.visualRect(combo.model().index(1, 0))
    QTest.mouseClick(popup.viewport(), _LEFT, _NO_MODIFIER, row.center())
    yield from ctx.until_js(
        f"(performance.timeOrigin !== {origin!r} && document.readyState === 'complete'"
        " && typeof unitIds === 'function')", 300, "the page filtered by the tag",
    )
    yield ctx.wait(0.5)
    tag = combo.currentData()
    ctx.check(bool(tag), "no tag is selected after clicking the list's first tag")
    shown = yield unit_count(ctx)
    ctx.metric("units_with_tag", shown)
    ctx.check(0 < shown <= everything,
              f"filtering by a tag of the deck shows {shown} of {everything} units")
    untagged = yield ctx.js(
        "Array.from(document.querySelectorAll('.card-frame[data-cid]:not(.card-placeholder)'))"
        ".filter(function(el) { return !Array.from(el.querySelectorAll('.card-tag'))"
        f".some(function(t) {{ return t.dataset.tag === {tag!r}; }}); }}).length"
    )
    ctx.check(untagged == 0, f"{untagged} filled cards on the page do not carry the tag")
    ctx.shot("tag-filtered")
    yield from rerender(ctx, lambda: combo.setCurrentIndex(0))
    yield from _check_restored(ctx, everything, "choosing all tags")
    yield from ctx.press(browser._filter_btn)
    ctx.note("all tags again was chosen by setCurrentIndex, not by a click")


@scenario()
def notes_mode(ctx):
    """Cards grouped by note. There is no control for it: the mode is a
    config value, so this sets it on the tray and renders again."""
    yield from ready(ctx)
    browser = ctx.browser
    cards = yield unit_count(ctx)

    def show(mode: str) -> None:
        browser.tray.display_mode = mode
        browser._refresh_current_deck()

    try:
        yield from rerender(ctx, lambda: show("notes"))
        groups = yield unit_count(ctx)
        ctx.metric("units_in_cards_mode", cards)
        ctx.metric("units_in_notes_mode", groups)
        ctx.check(0 < groups <= cards,
                  f"notes mode shows {groups} units for {cards} cards")
        ctx.shot("notes-mode")
    finally:
        yield from rerender(ctx, lambda: show("cards"))
    ctx.note("not driven as a user would: display_mode has no control in the "
             "window, it was set on the tray")


@scenario()
def table_view(ctx):
    """Switch to the table and back with the toolbar button."""
    yield from ready(ctx)
    browser = ctx.browser
    yield from rerender(ctx, lambda: QTest.mouseClick(browser._view_btn, _LEFT))
    rows = yield ctx.js("document.querySelectorAll('tr.card-row').length")
    ctx.metric("rows", rows)
    ctx.check(rows > 0, "the table view shows no rows")
    ctx.check(browser.tray.table_view, "the tray does not report the table view")
    clipped = yield ctx.js(
        "(function() { var w = document.querySelector('.card-table-wrap');"
        " return w.getBoundingClientRect().right > window.innerWidth + 1; })()"
    )
    ctx.check(not clipped, "the table is wider than the window")
    ctx.shot("table")
    yield from ctx.click("tr.card-row")
    yield from ctx.until_js(
        "document.getElementById('overlay').classList.contains('open')"
        " && !!document.querySelector('#overlay-card-content .detail-body')",
        20, "the detail overlay of a clicked row",
    )
    yield from ctx.key(Qt.Key.Key_Escape)
    yield from rerender(ctx, lambda: QTest.mouseClick(browser._view_btn, _LEFT))
    cards = yield ctx.js("document.querySelectorAll('.card-frame').length")
    ctx.check(cards > 0 and not browser.tray.table_view,
              "the grid did not come back after the second click")


@scenario()
def invalid_search(ctx):
    """A query Anki cannot parse says so beside the box and keeps the page."""
    yield from ready(ctx)
    browser = ctx.browser
    everything = yield unit_count(ctx)
    yield from ctx.type_into(browser._card_search, "is:nonsense (")
    yield ctx.until(
        lambda: browser._match_label.isVisible()
        and "Invalid" in browser._match_label.text(),
        30, "Invalid search beside the search box")
    ctx.shot("invalid")
    yield from settled(ctx)
    ctx.check((yield unit_count(ctx)) == everything,
              "the page changed for a query that is not valid")
    browser._card_search.clear()
    yield ctx.until(lambda: "Invalid" not in browser._match_label.text(), 30,
                    "the message to go once the box is empty")
    yield from settled(ctx)


_SECTIONS = ("Saved Searches", "Today", "Flags", "Card State", "Decks",
             "Note Types", "Tags")


@scenario()
def sidebar_sections(ctx):
    """The seven sections; a click on a row searches, a Ctrl-click on
    another narrows that search."""
    yield from ready(ctx)
    browser = ctx.browser
    tree = browser._sidebar._tree
    labels = [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())]
    ctx.check(labels == list(_SECTIONS), f"the sidebar's sections are {labels}")
    states = sidebar_row(browser, "Card State")
    flags = sidebar_row(browser, "Flags")
    assert states is not None and flags is not None, "no Card State or Flags section"
    for section in (states, flags):
        click_row(browser, section, on_arrow=True)
        yield ctx.wait(0.5)
        ctx.check(section.isExpanded() and section.childCount() > 0,
                  f"a click on the arrow of {section.text(0)} did not show its rows")
    if not (states.childCount() and flags.childCount()):
        return
    ctx.shot("sections-open")
    yield from rerender(ctx, lambda: click_row(browser, states.child(0)))
    first = browser._card_search.text()
    ctx.check(bool(first), "a click on a Card State row put nothing in the search box")
    shown = yield unit_count(ctx)
    yield from rerender(
        ctx, lambda: click_row(browser, flags.child(0),
                               modifiers=Qt.KeyboardModifier.ControlModifier))
    joined = browser._card_search.text()
    ctx.metric("first_search", first)
    ctx.metric("joined_search", joined)
    ctx.check(first in joined and joined != first,
              f"a Ctrl-click on a Flags row left {joined!r} in the box, after {first!r}")
    narrowed = yield unit_count(ctx)
    ctx.check(narrowed <= shown, f"narrowing showed more units: {narrowed} after {shown}")
    ctx.shot("joined")
    yield from rerender(ctx, browser._clear_all_filters)


@scenario()
def sidebar_tags(ctx):
    """Open the sidebar's Tags section, expand a tag, click one: the page
    shows the tagged cards."""
    yield from ready(ctx)
    browser = ctx.browser
    section = sidebar_row(browser, "Tags")
    assert section is not None, "the sidebar has no Tags row"
    click_row(browser, section, on_arrow=True)
    yield ctx.wait(0.5)
    ctx.check(section.isExpanded(), "a click on the Tags row's arrow did not open it")
    if not section.isExpanded():
        section.setExpanded(True)
        yield ctx.wait(0.5)
    ctx.metric("rows_under_tags", section.childCount())
    tags = [section.child(i) for i in range(section.childCount())]
    parents = [t for t in tags if t.childIndicatorPolicy()
               == t.ChildIndicatorPolicy.ShowIndicator or t.childCount()]
    target = None
    if parents:
        parent = parents[-1]
        click_row(browser, parent, on_arrow=True)
        yield ctx.wait(0.5)
        ctx.check(parent.isExpanded() and parent.childCount() > 0,
                  "a click on a tag's arrow did not show its child tags")
        if parent.childCount():
            target = parent.child(0)
    target = target or next((t for t in tags if t.text(0) != "Untagged"), None)
    if target is None:
        raise NotDriven("the collection has no tags")
    ctx.shot("tags-open")
    yield from rerender(ctx, lambda: click_row(browser, target))
    query = browser._card_search.text()
    ctx.check("tag:" in query, f"the search box holds {query!r} after a click on a tag")
    shown = yield unit_count(ctx)
    expected = len(ctx.col.find_cards(f'deck:"{ctx.tray._tree_name}" ({query})'))
    ctx.metric("units_shown", shown)
    ctx.check(shown == expected and shown > 0,
              f"{shown} units shown, the collection has {expected} cards with the tag "
              "in this deck")
    ctx.shot("tag-clicked")
    yield from rerender(ctx, browser._clear_all_filters)


def _check_restored(ctx, everything: int, after: str):
    """(yield from) The page holds the units it held before a filter. A
    section that is only mounted when scrolled to may hold fewer for now."""
    restored = yield unit_count(ctx)
    if restored == everything:
        return
    unmounted = yield ctx.js("document.querySelectorAll('.deck-cards.deferred').length")
    if unmounted:
        ctx.note(f"{restored} units after {after}, {everything} before: "
                 f"{unmounted} sections are not mounted yet")
    else:
        ctx.check(False, f"{restored} units after {after}, {everything} before")
