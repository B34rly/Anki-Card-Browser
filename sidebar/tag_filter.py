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

# Rows made by opening levels unasked (the last level opened is finished,
# so it can be more). At 52,500 tags a one-letter filter matches most of
# them; this keeps it near 100 ms.
_AUTO_OPEN_ROWS = 2000

_SHOW_INDICATOR = QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator


def fill_filtered(
    parent: QTreeWidgetItem,
    nodes: list[TagNode],
    needle: str,
    under_match: bool,
    make_row: Callable[[TagNode], QTreeWidgetItem],
) -> bool:
    """Add under *parent* the rows for *nodes*, a level the filter *needle*
    lets through (let_through() gives one), and open the levels below them
    that hold a match.

    *under_match* says that a row above them matches; *make_row* gives the
    bare row for a tag. Returns True if a tag among or below *nodes* matches.
    The caller blocks the tree's signals: rows opened here were not opened
    by the user.
    """
    def add_level(parent, nodes, under_match) -> bool:
        """Add one level's rows and queue those with a match below them."""
        found = False
        rows = []
        for node in nodes:
            matches = name_matches(node.name, needle)
            below = node.has_match_below(needle)
            found = found or matches or below
            row = make_row(node)
            if node.has_children:
                row.setChildIndicatorPolicy(_SHOW_INDICATOR)
            rows.append(row)
            if below:
                to_open.append((row, node, under_match or matches))
        parent.addChildren(rows)
        made[0] += len(rows)
        return found

    to_open: deque[tuple[QTreeWidgetItem, TagNode, bool]] = deque()
    made = [0]  # rows added; the level asked for does not count
    found = add_level(parent, nodes, under_match)
    made[0] = 0
    while to_open and made[0] < _AUTO_OPEN_ROWS:
        row, node, under = to_open.popleft()
        add_level(row, let_through(node, needle, under), under)
        row.setExpanded(True)
    return found


def let_through(node: TagNode, needle: str, under_match: bool) -> list[TagNode]:
    """The children of *node* the filter shows: all of them if *node* or a
    row above it matches (*under_match*), else those that lead to a match."""
    return node.children() if under_match else node.matching_children(needle)
