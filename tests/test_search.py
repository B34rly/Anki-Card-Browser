"""core/search.py against a real collection: the deck a search runs within,
Anki's error messages, and the terms read back for highlighting.

What a query matches is Anki's business and is covered from the search box
down in test_dom_search.py; these pin the composition around it.
"""
from __future__ import annotations

import pytest

from conftest import add_basic_note, addon_module

search = addon_module("core.search")


# ── find_cards: the deck scope ──


def test_scope_binds_tighter_than_an_or_in_the_query(sample_col):
    cids = sample_col._test_cids
    alpha = sample_col.decks.id("Parent::Alpha")
    assert search.find_cards(sample_col, "apple or cherry", alpha) == {cids["cherry"]}


def test_scope_includes_subdecks(sample_col):
    cids = sample_col._test_cids
    parent = sample_col.decks.id("Parent")
    found = search.find_cards(sample_col, "-tag:baking", parent)
    assert found == {cids["apple"], cids["cherry"], cids["elder"]}


def test_deck_zero_searches_the_whole_collection(sample_col):
    other = add_basic_note(sample_col, "Elsewhere", "apple tart", "x")
    found = search.find_cards(sample_col, "apple", 0)
    assert found == {sample_col._test_cids["apple"], other.card_ids()[0]}


def test_scope_takes_a_deck_name_full_of_search_syntax(sample_col):
    """The deck's name reaches Anki as a name, not as a piece of query."""
    odd = add_basic_note(sample_col, 'a "b" (c) * _d -e or:f', "apple strudel", "x")
    add_basic_note(sample_col, "a b c d e f", "apple crumble", "x")
    did = sample_col.decks.id('a "b" (c) * _d -e or:f')
    assert search.find_cards(sample_col, "apple", did) == {odd.card_ids()[0]}


# ── Rejected queries ──


def test_parse_error_carries_ankis_message_as_plain_text(sample_col):
    with pytest.raises(search.InvalidSearch) as err:
        search.check_search(sample_col, "is:bogus")
    assert str(err.value) == (
        "Invalid search: `is:` was given an invalid argument '`bogus`'."
    )


def test_find_cards_among_a_few_cards_answers_for_those_alone(sample_col):
    cids = sample_col._test_cids
    parent = sample_col.decks.id_for_name("Parent")
    few = [cids["apple"], cids["cherry"], cids["date"]]
    # Without the limit the search also finds banana and elderberry.
    assert search.find_cards(sample_col, "apple or a*e", parent, among=few) == {
        cids["apple"], cids["cherry"], cids["date"]
    }
    assert search.find_cards(sample_col, "apple or banana", parent, among=few) == {
        cids["apple"]
    }
    alpha = sample_col.decks.id_for_name("Parent::Alpha")
    assert search.find_cards(sample_col, "", alpha, among=few) == {
        cids["cherry"], cids["date"]
    }


def test_find_cards_rejects_what_check_search_rejects(sample_col):
    with pytest.raises(search.InvalidSearch, match="opening double quote"):
        search.find_cards(sample_col, '"apple', 0)


def test_regex_error_is_reported_when_the_search_runs(sample_col):
    search.check_search(sample_col, "re:[")  # parses; the regex is not compiled
    with pytest.raises(search.InvalidSearch) as err:
        search.find_cards(sample_col, "re:[", 0)
    assert "unclosed character class" in str(err.value)
    assert "<" not in str(err.value)


# ── highlight_patterns ──


@pytest.mark.parametrize("query, patterns", [
    ("banana", ["banana"]),
    ("banana  bread", ["banana", "bread"]),
    ('"banana bread"', ["banana bread"]),
    ("banana or bread", ["banana", "bread"]),
    ('"or"', ["or"]),
    ("", []),
    # Keywords, field searches and anything negated are not text to find.
    ("tag:baking is:due front:banana re:b.d w:loaf", []),
    ('"front:banana bread" loaf', ["loaf"]),
    ("-banana bread", ["bread"]),
    ("-(banana or (bread loaf)) pie", ["pie"]),
    ("(banana -(bread) loaf)", ["banana", "loaf"]),
    # A colon, a wildcard or a quote that is escaped is text.
    (r"12\:30", ["12:30"]),
    (r"50\*2 a\_b", [r"50\*2", "a_b"]),
    (r'"say \"hi\""', ['say "hi"']),
    # Anki's wildcards, within a word; alone they name no text.
    ("ban*a", [r"ban\S*a"]),
    ("b_nana", [r"b\Snana"]),
    ("* _ *_", []),
    # Characters special in a regex are matched as themselves.
    (r"a.b (c)", [r"a\.b", "c"]),
    (r'"(c) [d] e+f? g|h ^i$ j/k {l} \\"', [r"\(c\) \[d\] e\+f\? g\|h \^i\$ j\/k \{l\} \\"]),
])
def test_highlight_patterns(col, query, patterns):
    assert search.highlight_patterns(col, query) == patterns


# ── combine_searches: joining a search to the current one ──


def test_joining_to_an_empty_search_gives_the_added_search(col):
    Join = search.Join
    for join in Join:
        assert search.combine_searches(col, "  ", "tag:a", join) == "tag:a"
    assert search.combine_searches(col, "", "tag:a", Join.AND, negate=True) == "-tag:a"


def test_joins_keep_an_or_in_the_current_search_together(col):
    assert search.combine_searches(
        col, "cat or dog", "is:due", search.Join.AND
    ) == "(cat OR dog) is:due"
    assert search.combine_searches(
        col, "cat dog", "note:Basic card:1", search.Join.AND, negate=True
    ) == "(cat dog) -(note:Basic card:1)"


def test_same_kind_leaves_a_search_without_that_kind_as_it_is(col):
    """Anki's rule: there is nothing to replace, so nothing is added."""
    assert search.combine_searches(
        col, "is:due", "tag:a", search.Join.SAME_KIND
    ) == "is:due"


def test_combining_with_a_search_anki_rejects_raises_its_message(col):
    with pytest.raises(search.InvalidSearch, match="bracket"):
        search.combine_searches(col, "(cat", "tag:a", search.Join.AND)
    # Replacing does not read the current search.
    assert search.combine_searches(col, "(cat", "tag:a", search.Join.REPLACE) == "tag:a"
