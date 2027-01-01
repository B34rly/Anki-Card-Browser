"""The sidebar's fixed rows and the Anki search each stands for.

Rows, labels, order and search nodes follow Anki's own browser sidebar
(aqt/browser/sidebar/tree.py). Every search is turned into text by
``col.build_search_string``, so quoting and escaping are Anki's.
"""
from __future__ import annotations

from dataclasses import dataclass

from anki.collection import SearchNode

from .flags import flag_labels

_FLAG_NODES = {
    1: SearchNode.FLAG_RED, 2: SearchNode.FLAG_ORANGE, 3: SearchNode.FLAG_GREEN,
    4: SearchNode.FLAG_BLUE, 5: SearchNode.FLAG_PINK,
    6: SearchNode.FLAG_TURQUOISE, 7: SearchNode.FLAG_PURPLE,
}


@dataclass(frozen=True)
class SearchRow:
    """A sidebar row: its label, its search, and the rows below it."""

    label: str
    search: str
    children: tuple[SearchRow, ...] = ()


def deck_search(col, full_name: str) -> str:
    """The search for the cards of the deck *full_name* and its subdecks."""
    return col.build_search_string(SearchNode(deck=full_name))


def saved_search_rows(saved: dict[str, str]) -> list[SearchRow]:
    """One row per saved search, in the order given."""
    return [SearchRow(name, query) for name, query in saved.items()]


def today_rows(col) -> list[SearchRow]:
    rated = SearchNode.Rated
    overdue = col.group_searches(
        SearchNode(card_state=SearchNode.CARD_STATE_DUE),
        SearchNode(negated=SearchNode(due_on_day=0)),
    )
    return _rows(col, [
        ("Due", SearchNode(due_on_day=0)),
        ("Added", SearchNode(added_in_days=1)),
        ("Edited", SearchNode(edited_in_days=1)),
        ("Studied", SearchNode(rated=rated(days=1))),
        ("First Review", SearchNode(introduced_in_days=1)),
        ("Rescheduled", SearchNode(
            rated=rated(days=1, rating=SearchNode.RATING_BY_RESCHEDULE)
        )),
        ("Again", SearchNode(rated=rated(days=1, rating=SearchNode.RATING_AGAIN))),
        ("Overdue", overdue),
    ])


def flag_rows(col) -> list[SearchRow]:
    """"No Flag", then the seven flags under the names the user gave them."""
    labels = flag_labels(col)
    return _rows(
        col,
        [("No Flag", SearchNode(flag=SearchNode.FLAG_NONE))]
        + [(labels[n], SearchNode(flag=node)) for n, node in _FLAG_NODES.items()],
    )


def any_flag_search(col) -> str:
    return col.build_search_string(SearchNode(flag=SearchNode.FLAG_ANY))


def card_state_rows(col) -> list[SearchRow]:
    return _rows(col, [
        ("New", SearchNode(card_state=SearchNode.CARD_STATE_NEW)),
        ("Learning", SearchNode(card_state=SearchNode.CARD_STATE_LEARN)),
        ("Review", SearchNode(card_state=SearchNode.CARD_STATE_REVIEW)),
        ("Suspended", SearchNode(card_state=SearchNode.CARD_STATE_SUSPENDED)),
        ("Buried", SearchNode(card_state=SearchNode.CARD_STATE_BURIED)),
    ])


def notetype_rows(col) -> list[SearchRow]:
    """Each note type by name, with its card types and then its fields below."""
    rows = []
    for notetype in sorted(col.models.all(), key=lambda nt: nt["name"].lower()):
        of_type = SearchNode(note=notetype["name"])
        parts = [
            (tmpl["name"], SearchNode(template=ord_))
            for ord_, tmpl in enumerate(notetype["tmpls"])
        ] + [
            (fld["name"], SearchNode(field_name=fld["name"]))
            for fld in notetype["flds"]
        ]
        rows.append(SearchRow(
            notetype["name"],
            col.build_search_string(of_type),
            tuple(_rows(col, [
                (label, col.group_searches(of_type, part)) for label, part in parts
            ])),
        ))
    return rows


def any_notetype_search(col) -> str:
    return col.build_search_string(SearchNode(note="_*"))


def _rows(col, labelled_nodes) -> list[SearchRow]:
    return [
        SearchRow(label, col.build_search_string(node))
        for label, node in labelled_nodes
    ]
