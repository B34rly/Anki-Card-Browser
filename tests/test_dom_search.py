"""Level-3 tests for the card search: a query typed into the real search box,
run by Anki's engine on the real collection, shown in the real page.

The box belongs to the browser widget and the page to its tray, so each test
types into the widget and then loads the page the tray rendered into an
offscreen web engine, fills it through the bridge and reads the cards there.
"""
from __future__ import annotations

from anki.collection import SearchNode
from PyQt6.QtTest import QTest

from conftest import add_basic_note, addon_module, deck_node
from webview_harness import DomPage, spin

_DEBOUNCE_MS = 400  # the box applies 300 ms after the last keystroke


def _type(widget, text: str) -> None:
    """Replace the search box's text by typing, and let the debounce fire."""
    widget._card_search.clear()
    QTest.keyClicks(widget._card_search, text)
    spin(_DEBOUNCE_MS)


def _open(widget) -> DomPage:
    page = DomPage(widget.tray._web.page_html)
    page.wait_loaded()
    page.pump_bridge(widget.tray)
    return page


def _shown(widget) -> set[str]:
    """Names of the sample cards the page shows (see conftest.sample_col)."""
    page = _open(widget)
    try:
        shown = page.run_js(
            "Array.from(document.querySelectorAll('.card-frame[data-cid]'))"
            ".map(function(el) { return el.dataset.cid; })"
        )
    finally:
        page.close()
    names = {str(cid): name for name, cid in widget.tray_cids.items()}
    return {names[cid] for cid in shown}


def _marks(widget) -> list[str]:
    page = _open(widget)
    try:
        return page.run_js(
            "Array.from(document.querySelectorAll('mark.search-hit'))"
            ".map(function(el) { return el.textContent; })"
        )
    finally:
        page.close()


def _widget(widget, fake_mw):
    widget.tray_cids = fake_mw.col._test_cids
    return widget


def test_structured_query_is_run_by_anki(widget, fake_mw):
    widget = _widget(widget, fake_mw)
    _type(widget, "tag:baking -is:suspended")
    assert _shown(widget) == {"banana"}
    assert widget._match_label.text() == "1 match"


def test_field_query_with_wildcards(widget, fake_mw):
    widget = _widget(widget, fake_mw)
    _type(widget, "front:*cake*")
    assert _shown(widget) == {"cherry"}


def test_plain_words_match_as_in_anki(widget, fake_mw):
    """Two words are two terms: both must be in the note, in any order and
    in any field ("crust" is on the back of the apple card)."""
    widget = _widget(widget, fake_mw)
    _type(widget, "crust apple")
    assert _shown(widget) == {"apple"}


def test_or_and_negation_between_plain_words(widget, fake_mw):
    widget = _widget(widget, fake_mw)
    _type(widget, "(banana or cherry) -loaf")
    assert _shown(widget) == {"cherry"}


def test_invalid_query_shows_ankis_message_and_keeps_the_results(widget, fake_mw):
    widget = _widget(widget, fake_mw)
    _type(widget, "banana")
    pages = len(widget.tray._web.pages)
    _type(widget, "(banana")
    assert widget._match_label.text() == "Invalid search"
    assert "opening bracket `(`" in widget._match_label.toolTip()
    assert len(widget.tray._web.pages) == pages  # the page was left alone
    assert _shown(widget) == {"banana"}
    # Completing the query clears the message.
    _type(widget, "(banana or cherry)")
    assert widget._match_label.text() == "2 matches"
    assert widget._match_label.toolTip() == ""
    assert _shown(widget) == {"banana", "cherry"}


def test_regex_anki_rejects_when_run_keeps_the_results(widget, fake_mw):
    """Anki compiles a regex only when a card reaches it, so this error comes
    from running the search, not from parsing it."""
    widget = _widget(widget, fake_mw)
    _type(widget, "banana")
    _type(widget, "re:[")
    assert widget._match_label.text() == "Invalid search"
    assert "unclosed character class" in widget._match_label.toolTip()
    assert "<pre>" not in widget._match_label.toolTip()
    assert _shown(widget) == {"banana"}


def test_filter_change_applies_while_the_query_is_invalid(widget, fake_mw):
    """A chip click must not be lost because the box holds a half-typed query:
    it applies together with the last search that worked."""
    widget = _widget(widget, fake_mw)
    _type(widget, "tag:baking")
    _type(widget, "tag:baking (")
    widget._chip_buttons["suspended"].click()
    assert _shown(widget) == {"date"}
    assert widget._match_label.text() == "Invalid search"


def test_entering_an_invalid_query_toasts_the_message_and_skips_history(
    widget, fake_mw
):
    searches = addon_module("viewer.searches")
    widget = _widget(widget, fake_mw)
    QTest.keyClicks(widget._card_search, '"banana')
    QTest.keyClick(widget._card_search, "\r")  # before the debounce fires
    toasts = widget.tray._web.evals_matching("showToast(")
    assert len(toasts) == 1 and "opening double quote" in toasts[0]
    assert searches.load_history(fake_mw.col) == []


def test_search_within_a_deck_and_an_active_filter(widget, fake_mw):
    """The query is scoped to the deck being shown and combines with the
    state chips: "e" is on the front of cards in every deck."""
    widget = _widget(widget, fake_mw)
    alpha = next(
        n for n in deck_node(fake_mw.col, "Parent").children if n.name == "Alpha"
    )
    widget.tray.set_deck_tree(alpha, "Parent::Alpha")
    _type(widget, "front:*e*")
    assert _shown(widget) == {"cherry", "date"}
    widget._chip_buttons["suspended"].click()
    assert _shown(widget) == {"date"}


def test_saved_search_round_trip_with_full_syntax(widget, fake_mw, monkeypatch):
    searches = addon_module("viewer.searches")
    widget = _widget(widget, fake_mw)
    query = '"front:cherry cake" or (tag:baking -is:suspended)'
    monkeypatch.setattr(
        searches.QInputDialog, "getText",
        staticmethod(lambda *a, **k: ("Cake: or baking", True)),
    )
    widget._card_search.setText(query)
    searches._save_current(widget, fake_mw.col)
    widget._card_search.clear()
    widget._apply_filters()

    def pick(menu, *_args):
        chosen = [a for a in menu.actions() if a.text() == "Cake: or baking"]
        chosen[0].trigger()

    monkeypatch.setattr(searches.QMenu, "exec", pick)
    searches.open_saved_search_menu(widget, widget._saved_search_btn)
    assert widget._card_search.text() == query
    assert _shown(widget) == {"banana", "cherry"}


def test_set_search_query_shows_the_cards_matching_a_query(widget, fake_mw):
    """The entry point other parts of the browser search through."""
    widget = _widget(widget, fake_mw)
    widget.set_search_query("is:suspended")
    assert widget.current_search() == "is:suspended"
    assert _shown(widget) == {"date"}


def test_query_built_by_anki_with_a_quoted_term(widget, fake_mw):
    """Anki quotes a term holding a bracket or a space, keyword included;
    the sidebar sends such strings."""
    col = fake_mw.col
    note = col.get_note(col._test_notes["cherry"].id)
    note.tags = ["fruit(stone)"]
    col.update_note(note)
    query = col.build_search_string(SearchNode(tag="fruit(stone)"))
    assert query == '"tag:fruit(stone)"'
    widget = _widget(widget, fake_mw)
    widget.set_search_query(query)
    assert _shown(widget) == {"cherry"}


# ── Highlighting ──


def test_plain_terms_are_highlighted_in_place(widget, fake_mw):
    widget = _widget(widget, fake_mw)
    _type(widget, "BANANA loaf")
    assert sorted(_marks(widget)) == ["banana", "loaf"]
    page = _open(widget)
    try:
        # The marks wrap the matches where they are: the rest of the card's
        # text is neither stripped nor re-parsed.
        cid = fake_mw.col._test_cids["banana"]
        content = page.run_js(
            f"document.querySelector('[data-cid=\"{cid}\"] .card-content').textContent"
        )
        assert "banana bread" in content
    finally:
        page.close()


def test_only_the_plain_terms_of_a_structured_query_are_highlighted(
    widget, fake_mw
):
    """tag:, field and negated terms say which cards match, not which text."""
    add_basic_note(fake_mw.col, "Parent", "baking soda", "powder", tags=["baking"])
    widget = _widget(widget, fake_mw)
    widget.tray.refresh_tree()
    _type(widget, "tag:baking -soda back:loaf bread")
    assert _shown(widget) == {"banana"}
    assert _marks(widget) == ["bread"]


def test_wildcard_term_highlights_the_text_it_stands_for(widget, fake_mw):
    widget = _widget(widget, fake_mw)
    _type(widget, "ban*a el_er*")
    assert _shown(widget) == set()  # no card has both
    _type(widget, "ban*a or el_er*")
    assert sorted(_marks(widget)) == ["banana", "elderberry"]


def test_no_marks_for_a_query_without_plain_terms(widget, fake_mw):
    widget = _widget(widget, fake_mw)
    _type(widget, "tag:baking")
    assert _shown(widget) == {"banana", "date"}
    assert _marks(widget) == []
