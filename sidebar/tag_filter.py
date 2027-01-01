"""Builds the Tags section's rows while the sidebar filter is on.

The rule is row_filter.py's: a tag is shown if its name matches, if a tag
below it matches (it is then opened), or if a tag above it matches. There
can be tens of thousands of matches, so as without a filter a level becomes
rows only when it is opened; the levels that hold a match are opened here,
nearest the top first, until a fixed number of rows has been made. The rest
stay closed, with their matches inside for the user to open.
"""
from __future__ import annotations

from collections import deque
from collections.abc import Callable

from aqt.qt import QTreeWidgetItem

from ..core.name_filter import name_matches
from ..core.tag_tree import TagNode

# Rows made below the top level by opening levels unasked. At 52,500 tags a
# one-letter filter matches most of them; this keeps it within 200 ms.
_AUTO_OPEN_ROWS = 2000

_SHOW_INDICATOR = QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator


def fill_filtered(
    parent: QTreeWidgetItem,
    nodes: list[TagNode],
    needle: str,
    under_match: bool,
    make_row: Callable[[TagNode], QTreeWidgetItem],
) -> bool:
    """Add under *parent* the rows for those of *nodes* the filter *needle*
    lets through, and open the levels below them that hold a match.

    *under_match* says that a row above them matches; *make_row* gives the
    bare row for a tag. Returns True if a tag among or below *nodes* matches.
    The caller blocks the tree's signals: rows opened here were not opened
    by the user.
    """
    budget = _AUTO_OPEN_ROWS
    found = False
    levels = deque([(parent, nodes, under_match)])
    while levels:
        parent, nodes, under_match = levels.popleft()
        added = []
        for node in nodes:
            matches = name_matches(node.name, needle)
            below = node.has_match_below(needle)
            if not (under_match or matches or below):
                continue
            found = found or matches or below
            row = make_row(node)
            if below or (node.has_children and (under_match or matches)):
                row.setChildIndicatorPolicy(_SHOW_INDICATOR)
            added.append((row, node, matches, below))
        parent.addChildren([row for row, *_ in added])
        for row, node, matches, below in added:
            if below and budget > 0:
                children = node.children()
                budget -= len(children)
                levels.append((row, children, under_match or matches))
                row.setExpanded(True)
    return found
