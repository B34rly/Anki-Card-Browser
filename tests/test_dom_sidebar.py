"""Level-3 DOM tests: a click in the sidebar tree, seen in the real page.

The click goes to the real CardBrowserWidget; the page its tray rendered is
loaded in an offscreen web engine and its bridge messages are routed back
through the tray, so what is asserted is what the user ends up looking at.
"""
from __future__ import annotations

from aqt.qt import Qt

from conftest import add_basic_note, click_sidebar_row, sidebar_row
from webview_harness import DomPage

_CARD_CIDS_JS = (
    "Array.from(document.querySelectorAll('.card-frame[data-cid]'))"
    ".map(function(e){return e.getAttribute('data-cid');})"
)


def _page_after_click(widget, *row_path, modifiers=None):
    """Click the sidebar row at *row_path*; return (page, handled pycmds)."""
    tree = widget._sidebar
    click_sidebar_row(tree, sidebar_row(tree, *row_path), modifiers)
    page = DomPage(widget.tray._web.page_html)
    page.wait_loaded()
    return page, page.pump_bridge(widget.tray)


def _shown_cids(page) -> set[int]:
    return {int(c) for c in page.run_js(_CARD_CIDS_JS)}


def test_dom_clicking_a_tag_shows_its_cards_and_its_child_tags_cards(widget, fake_mw):
    col = fake_mw.col
    lemon = add_basic_note(col, "Parent", "lemon", "", tags=["cooking::fruit::citrus"])
    plum = add_basic_note(col, "Parent::Alpha", "plum", "", tags=["cooking::fruit"])
    add_basic_note(col, "Parent", "leek", "", tags=["cooking::veg"])
    widget._refresh_current_deck()
    tree = widget._sidebar
    sidebar_row(tree, "Tags").setExpanded(True)
    sidebar_row(tree, "Tags", "cooking").setExpanded(True)

    page, handled = _page_after_click(widget, "Tags", "cooking", "fruit")
    try:
        assert _shown_cids(page) == {lemon.card_ids()[0], plum.card_ids()[0]}
        # Every card of the deck without the tag is gone, not merely hidden.
        for cid in col._test_cids.values():
            assert page.run_js(
                f"document.querySelector('[data-cid=\"{cid}\"]') === null"
            )
    finally:
        page.close()

    # The page reported the section it shows; the clicked tag keeps the
    # selection instead of the tree jumping to that deck's row.
    assert any(cmd.startswith("visible_section:") for cmd in handled)
    assert [r.text(0) for r in tree._tree.selectedItems()] == ["fruit"]


def test_dom_clicking_untagged_shows_the_cards_without_tags(widget, fake_mw):
    cids = fake_mw.col._test_cids
    sidebar_row(widget._sidebar, "Tags").setExpanded(True)

    page, _handled = _page_after_click(widget, "Tags", "Untagged")
    try:
        assert _shown_cids(page) == {cids["apple"], cids["cherry"], cids["elder"]}
    finally:
        page.close()


# ── Sections of search rows ──


def _cids_after_click(widget, *row_path, modifiers=None) -> set[int]:
    sidebar_row(widget._sidebar, row_path[0]).setExpanded(True)
    page, _handled = _page_after_click(widget, *row_path, modifiers=modifiers)
    try:
        return _shown_cids(page)
    finally:
        page.close()


def test_dom_clicking_a_card_state_shows_the_cards_in_it(widget, fake_mw):
    cids = fake_mw.col._test_cids
    assert _cids_after_click(widget, "Card State", "Suspended") == {cids["date"]}
    assert widget._card_search.text() == "is:suspended"


def test_dom_clicking_a_flag_shows_the_cards_carrying_it(widget, fake_mw):
    cids = fake_mw.col._test_cids
    assert _cids_after_click(widget, "Flags", "Red") == {cids["banana"]}


def test_dom_clicking_due_under_today_shows_the_cards_due_today(widget, fake_mw):
    cids = fake_mw.col._test_cids
    assert _cids_after_click(widget, "Today", "Due") == {cids["banana"]}


def test_dom_clicking_a_saved_search_runs_it(widget, fake_mw):
    cids = fake_mw.col._test_cids
    fake_mw.col.set_config("cardBrowser_saved_searches", {"Baking": "tag:baking"})
    widget._refresh_current_deck()  # as after any change to the collection
    assert _cids_after_click(widget, "Saved Searches", "Baking") == {
        cids["banana"], cids["date"],
    }


def test_dom_clicking_a_note_type_or_its_card_type_shows_its_cards(widget, fake_mw):
    col = fake_mw.col
    note = col.new_note(col.models.by_name("Cloze"))
    note["Text"] = "the {{c1::mitochondrion}}"
    col.add_note(note, col.decks.id("Parent"))

    reversed_note = col.new_note(col.models.by_name("Basic (and reversed card)"))
    reversed_note["Front"] = "fig"
    reversed_note["Back"] = "roll"
    col.add_note(reversed_note, col.decks.id("Parent"))
    widget._refresh_current_deck()

    assert _cids_after_click(widget, "Note Types", "Cloze") == {note.card_ids()[0]}
    # A name with spaces and parentheses, which Anki quotes as one term.
    assert _cids_after_click(
        widget, "Note Types", "Basic (and reversed card)"
    ) == set(reversed_note.card_ids())
    sidebar_row(
        widget._sidebar, "Note Types", "Basic (and reversed card)"
    ).setExpanded(True)
    assert _cids_after_click(
        widget, "Note Types", "Basic (and reversed card)", "Card 2"
    ) == {reversed_note.card_ids()[1]}
    sidebar_row(widget._sidebar, "Note Types", "Basic").setExpanded(True)
    assert _cids_after_click(widget, "Note Types", "Basic", "Card 1") == set(
        col._test_cids.values()
    )


# ── Modifier-clicks join the row's search to the one in the box ──

_CTRL = Qt.KeyboardModifier.ControlModifier
_SHIFT = Qt.KeyboardModifier.ShiftModifier
_ALT = Qt.KeyboardModifier.AltModifier


def _type_search(widget, text: str) -> None:
    widget._card_search.setText(text)
    widget._commit_search()  # Enter


def test_dom_ctrl_click_narrows_a_typed_search_by_a_fixed_row(widget, fake_mw):
    cids = fake_mw.col._test_cids
    _type_search(widget, "tag:baking")
    shown = _cids_after_click(widget, "Card State", "Suspended", modifiers=_CTRL)
    assert widget._card_search.text() == "tag:baking is:suspended"
    assert shown == {cids["date"]}


def test_dom_shift_click_widens_a_typed_search_by_a_tag(widget, fake_mw):
    cids = fake_mw.col._test_cids
    _type_search(widget, "cherry")
    shown = _cids_after_click(widget, "Tags", "baking", modifiers=_SHIFT)
    assert widget._card_search.text() == "cherry OR tag:baking"
    assert shown == {cids["cherry"], cids["banana"], cids["date"]}


def test_dom_alt_click_negates_the_rows_search(widget, fake_mw):
    cids = fake_mw.col._test_cids
    _type_search(widget, "cherry")
    shown = _cids_after_click(widget, "Tags", "baking", modifiers=_ALT)
    assert widget._card_search.text() == "-tag:baking"  # Alt alone replaces
    assert shown == {cids["apple"], cids["cherry"], cids["elder"]}

    shown = _cids_after_click(
        widget, "Card State", "New", modifiers=_CTRL | _ALT
    )
    assert widget._card_search.text() == "-tag:baking -is:new"
    assert shown == {cids["cherry"]}


def test_dom_ctrl_shift_click_replaces_the_terms_of_the_same_kind(widget, fake_mw):
    cids = fake_mw.col._test_cids
    _type_search(widget, "is:suspended tag:baking")
    shown = _cids_after_click(
        widget, "Card State", "Review", modifiers=_CTRL | _SHIFT
    )
    assert widget._card_search.text() == "is:review tag:baking"
    assert shown == {cids["banana"]}

    # A tag row replaces the tag term and leaves the state term.
    add_basic_note(fake_mw.col, "Parent", "lemon", "", tags=["citrus"])
    widget._refresh_current_deck()
    shown = _cids_after_click(widget, "Tags", "citrus", modifiers=_CTRL | _SHIFT)
    assert widget._card_search.text() == "is:review tag:citrus"
    assert shown == set()


def test_dom_ctrl_click_on_a_deck_row_narrows_the_search_to_that_deck(
    widget, fake_mw
):
    cids = fake_mw.col._test_cids
    _type_search(widget, "tag:baking")
    shown = _cids_after_click(widget, "Decks", "Alpha", modifiers=_CTRL)
    assert widget._card_search.text() == "tag:baking deck:Parent::Alpha"
    assert shown == {cids["date"]}


def test_dom_a_tag_row_found_by_the_sidebar_filter_still_shows_its_cards(widget, fake_mw):
    """The filter builds the tag rows another way; a click on one must mean
    what it means without the filter."""
    col = fake_mw.col
    lemon = add_basic_note(col, "Parent", "lemon", "", tags=["cooking::fruit::citrus"])
    add_basic_note(col, "Parent", "leek", "", tags=["cooking::veg"])
    widget._refresh_current_deck()
    widget._sidebar.filter("citr")  # the Tags section was never opened

    page, _handled = _page_after_click(widget, "Tags", "cooking", "fruit", "citrus")
    try:
        assert _shown_cids(page) == {lemon.card_ids()[0]}
    finally:
        page.close()
