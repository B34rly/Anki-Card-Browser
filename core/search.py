"""Card search through Anki's own engine.

Every query the user types is Anki search syntax, parsed and run by the
collection exactly as Anki's browser would: find_cards runs one within a deck
(scoped_search is that search as a string, for handing to Anki's dialogs),
check_search and InvalidSearch report a query Anki rejects in Anki's words,
combine_searches joins a search to the one already there the way Anki's
sidebar does, and highlight_patterns reads a query's plain-text terms back so
the page can mark them.
"""
from __future__ import annotations

import html
import re
from enum import Enum

from anki.collection import SearchNode
from anki.errors import InvalidInput, SearchError

# What Anki raises for a query it cannot run: SearchError from the parser,
# InvalidInput for a regex that does not compile.
_REJECTED = (SearchError, InvalidInput)

# Anki wraps the variable parts of its messages in Unicode isolation marks
# and sends a regex error as a <pre> block; the message is shown as plain text.
_MESSAGE_MARKUP_RE = re.compile("<[^>]+>|[\u2068\u2069]")


class InvalidSearch(Exception):
    """Anki rejected a query; str() is its message for the user."""

    def __init__(self, error: Exception):
        super().__init__(
            html.unescape(_MESSAGE_MARKUP_RE.sub("", str(error))).strip()
        )


def check_search(col, query: str) -> None:
    """Raise InvalidSearch when Anki cannot parse *query*.

    Parsing does not compile regexes: Anki does that when a card first
    reaches one, so find_cards can still reject a query that passes here.
    """
    try:
        col.build_search_string(query)
    except _REJECTED as err:
        raise InvalidSearch(err) from err


def scoped_search(col, query: str, deck_id: int) -> str:
    """Anki's search string for *query* within *deck_id* and its subdecks.

    Deck id 0 is the whole collection. An empty *query* is every card of
    the deck; Anki writes every card of the collection as ``deck:*``.
    Raises InvalidSearch with Anki's message when Anki cannot parse the
    query.
    """
    # Anki would add its ``deck:*`` for an empty query next to the deck.
    nodes: list[str | SearchNode] = [query] if query or not deck_id else []
    if deck_id:
        nodes.insert(0, SearchNode(deck=col.decks.name(deck_id)))
    try:
        return col.build_search_string(*nodes)
    except _REJECTED as err:
        raise InvalidSearch(err) from err


def find_cards(col, query: str, deck_id: int, among=None) -> set[int]:
    """Ids of the cards matching *query* within *deck_id* and its subdecks.

    With *among*, a handful of card ids, only those cards are looked at:
    the answer for a few changed cards without a search of the deck.

    Deck id 0 is the whole collection. The deck is part of the search Anki
    runs, so a small deck in a large collection costs a small search. Like
    Anki's ``deck:`` it also finds the deck's cards that are away in a
    filtered deck; callers intersect with the cards they show.

    Raises InvalidSearch with Anki's message when Anki rejects the query.
    """
    search = scoped_search(col, query, deck_id)
    try:
        if among is not None:
            search = col.build_search_string(
                search, "cid:" + ",".join(str(int(c)) for c in among)
            )
        return set(col.find_cards(search))
    except _REJECTED as err:
        raise InvalidSearch(err) from err


class Join(Enum):
    """How a search joins the one already there."""

    REPLACE = "replace"      # take its place
    AND = "AND"              # narrow it
    OR = "OR"                # widen it
    SAME_KIND = "same kind"  # take the place of its terms of the same kind


def combine_searches(
    col, current: str, added: str, join: Join, negate: bool = False
) -> str:
    """The search that results from joining *added* to *current*.

    Anki's own rules (its sidebar's modifier-clicks): with SAME_KIND a tag
    term replaces the tag terms of *current*, a deck term its deck terms and
    so on, and *current* comes back unchanged when it has none of that kind
    or *added* is negated. With nothing in *current* there is nothing to join
    to, and the result is *added*.

    Raises InvalidSearch with Anki's message when Anki rejects either one.
    """
    node = SearchNode(parsable_text=added)
    if negate:
        node = SearchNode(negated=node)
    try:
        if join is Join.REPLACE or not current.strip():
            return col.build_search_string(node)
        existing = SearchNode(parsable_text=current)
        if join is Join.SAME_KIND:
            return col.replace_in_search_node(existing, node)
        return col.join_searches(existing, node, join.value)
    except _REJECTED as err:
        raise InvalidSearch(err) from err


# ── Plain-text terms, for highlighting ──

# One term of a normalised search string with its "-" if negated, or a
# bracket. Anki quotes a term holding a space, a bracket or a quote, and
# writes a backslash before a character meant literally.
_TOKEN_RE = re.compile(r'(-?)(\(|\)|"(?:\\.|[^"\\])*"|(?:\\.|[^\s()"\\])+)')
# A colon Anki did not escape separates a keyword or field name from its value.
_QUALIFIER_RE = re.compile(r"(?:\\.|[^\\:])*:")
_TERM_PART_RE = re.compile(r"\\(.)|([*_])|(.)", re.DOTALL)
_REGEX_SPECIAL_RE = re.compile(r"[\\^$.*+?()\[\]{}|/]")


def highlight_patterns(col, query: str) -> list[str]:
    """JavaScript regex sources for the text a valid *query* looks for.

    Only terms without a keyword or field name count, and only where a match
    is wanted: ``tag:x -dog cat`` gives the pattern for "cat". Anki's
    wildcards become their regex equivalents, kept within a word.
    """
    patterns = []
    for term in _plain_terms(col.build_search_string(query)):
        pattern = _term_pattern(term)
        if pattern:
            patterns.append(pattern)
    return patterns


def _plain_terms(normalised: str) -> list[str]:
    """Unqualified, un-negated terms of a search string Anki normalised.

    Terms keep Anki's escapes. Reading the normalised form is what makes a
    small scanner enough: spacing, quoting and operators come in one spelling.
    """
    terms = []
    negated = [False]  # one entry per open bracket, innermost last
    for minus, token in _TOKEN_RE.findall(normalised):
        if token == "(":
            negated.append(negated[-1] or bool(minus))
        elif token == ")":
            if len(negated) > 1:
                negated.pop()
        elif negated[-1] or minus or token == "OR":
            # The word "or" as text is written quoted, so a bare OR is the
            # operator.
            continue
        else:
            text = token[1:-1] if token.startswith('"') else token
            if not _QUALIFIER_RE.match(text):
                terms.append(text)
    return terms


def _term_pattern(term: str) -> str:
    """Regex source for one plain term, or "" if it is wildcards only."""
    parts = []
    literal = False
    for escaped, wildcard, char in _TERM_PART_RE.findall(term):
        if wildcard:
            parts.append(r"\S*" if wildcard == "*" else r"\S")
        else:
            literal = True
            parts.append(_REGEX_SPECIAL_RE.sub(r"\\\g<0>", escaped or char))
    return "".join(parts) if literal else ""
