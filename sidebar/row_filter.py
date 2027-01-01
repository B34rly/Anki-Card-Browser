"""Shows, of a section's built rows, those the sidebar filter lets through.

A row is shown if its name matches, if a row below it matches (it is then
opened, so the match is in view), or if a row above it matches (so a match
can still be opened and browsed). Used by the sections whose rows all exist
as items; the Tags section builds its rows to the same rule as it goes
(tag_filter.py).
"""
from __future__ import annotations

from aqt.qt import QTreeWidgetItem

from ..core.name_filter import name_matches


def show_matching(root: QTreeWidgetItem, needle: str) -> None:
    """Apply the filter *needle* to the section under *root*, which is
    hidden with it if nothing in it is let through.

    The caller blocks the tree's signals: rows opened here were not opened
    by the user.
    """
    _show(root, needle, under_match=False)


def show_all(root: QTreeWidgetItem) -> None:
    """Unhide *root* and every row below it."""
    root.setHidden(False)
    for i in range(root.childCount()):
        show_all(root.child(i))


def _show(item: QTreeWidgetItem, needle: str, under_match: bool) -> bool:
    """Returns True if *item* or a row below it matches."""
    matches = name_matches(item.text(0), needle)
    below = False
    for i in range(item.childCount()):
        if _show(item.child(i), needle, under_match or matches):
            below = True
    item.setHidden(not (under_match or matches or below))
    item.setExpanded(below)
    return matches or below
