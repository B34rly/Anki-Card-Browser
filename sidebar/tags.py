"""The Tags section of the sidebar tree: its rows and the search each stands for.

A collection can hold tens of thousands of tags, so nothing is read until the
section is opened, and a tag's children become rows only when that tag is
expanded. The rows are rebuilt from the collection on refresh(); which tags
were open is remembered for the life of the widget so a rebuild does not fold
the tree under the user.
"""
from __future__ import annotations

from aqt import mw
from aqt.qt import QTreeWidget, QTreeWidgetItem, Qt

from ..core.tag_tree import (
    TagNode,
    any_tag_search,
    tag_roots,
    tag_search,
    untagged_search,
)

# What a row of this section is: a TagNode, or one of the two markers below.
_ROW_ROLE = Qt.ItemDataRole.UserRole + 2
_ANY_TAG = "any-tag"
_UNTAGGED = "untagged"

_SHOW_INDICATOR = QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator


class TagSection:
    """Owns the "Tags" row of *tree* and everything below it."""

    def __init__(self, tree: QTreeWidget):
        self._root = QTreeWidgetItem(tree, ["Tags"])
        self._root.setData(0, _ROW_ROLE, _ANY_TAG)
        # The arrow is shown before the tags are read: opening it reads them.
        self._root.setChildIndicatorPolicy(_SHOW_INDICATOR)
        self._loaded = False
        self._expanded: set[str] = set()

    def refresh(self) -> None:
        """Drop the rows; read the tags again now if the section is open."""
        self._root.takeChildren()
        self._loaded = False
        if self._root.isExpanded():
            self._load()

    def expansion_changed(self, item: QTreeWidgetItem, expanded: bool) -> bool:
        """React to a row being opened or closed; False if it is not ours."""
        row = item.data(0, _ROW_ROLE)
        if row is None:
            return False
        if isinstance(row, TagNode):
            if expanded:
                self._expanded.add(row.full_name)
                self._fill(item, row)
            else:
                self._expanded.discard(row.full_name)
        elif expanded and not self._loaded:
            self._load()
        return True

    def search_for(self, item: QTreeWidgetItem) -> str | None:
        """The Anki search a click on *item* asks for; None if it is not ours."""
        row = item.data(0, _ROW_ROLE)
        col = mw.col
        if row is None or col is None:
            return None
        if isinstance(row, TagNode):
            return tag_search(col, row.full_name)
        return untagged_search(col) if row == _UNTAGGED else any_tag_search(col)

    def _load(self) -> None:
        self._loaded = True
        col = mw.col
        if col is None:
            return
        untagged = QTreeWidgetItem(["Untagged"])
        untagged.setData(0, _ROW_ROLE, _UNTAGGED)
        self._root.addChild(untagged)
        self._add_rows(self._root, tag_roots(col))

    def _fill(self, item: QTreeWidgetItem, node: TagNode) -> None:
        if item.childCount() == 0:
            self._add_rows(item, node.children())

    def _add_rows(self, parent: QTreeWidgetItem, nodes: list[TagNode]) -> None:
        rows = []
        for node in nodes:
            row = QTreeWidgetItem([node.name])
            row.setData(0, _ROW_ROLE, node)
            if node.has_children:
                row.setChildIndicatorPolicy(_SHOW_INDICATOR)
            rows.append(row)
        parent.addChildren(rows)
        for row, node in zip(rows, nodes):
            if node.has_children and node.full_name in self._expanded:
                self._fill(row, node)
                row.setExpanded(True)
