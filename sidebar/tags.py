"""The Tags section of the sidebar tree: its rows and the search each stands for.

A collection can hold tens of thousands of tags, so nothing is read until the
section is opened, and a tag's children become rows only when that tag is
expanded. The rows are rebuilt from the collection on refresh(); which tags
were open is remembered in the collection's config, so neither a rebuild nor
a restart folds the tree under the user. A tag row's context menu renames or deletes the tag,
and dropping a tag row on another moves it there (tag_ops.py runs the ops).
While the sidebar filter is on, the rows are built by tag_filter.py instead.
"""
from __future__ import annotations

from aqt import mw
from aqt.qt import QMenu, QTreeWidget, QTreeWidgetItem, QWidget, Qt

from ..core.name_filter import name_matches
from ..core.remembered_names import RememberedNames
from ..core.tag_tree import (
    SEPARATOR,
    TagNode,
    any_tag_search,
    matching_roots,
    tag_roots,
    tag_search,
    untagged_search,
)
from ..core.sidebar_searches import RowIcon
from .icons import row_icon
from .rows import not_draggable
from .tag_filter import fill_filtered, let_through
from .tag_ops import confirm_delete_tag, prompt_rename_tag, reparent_tag

# What a row of this section is: a TagNode, or one of the two markers below.
_ROW_ROLE = Qt.ItemDataRole.UserRole + 2
_ANY_TAG = "any-tag"
_UNTAGGED = "untagged"

_TAG_ICON = RowIcon("tag-outline")
_UNTAGGED_ICON = RowIcon("tag-off-outline")

# Collection-config key for the full names of the tags left open, and how
# many are kept: the latest. A name is dropped when the level it was on is
# built without it; one under a tag that is never opened again would stay.
_OPEN_TAGS_KEY = "cardBrowser_sidebar_open_tags"
_OPEN_TAGS_REMEMBERED = 500

_SHOW_INDICATOR = QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator


class TagSection:
    """Owns the "Tags" row of *tree* and everything below it."""

    def __init__(self, tree: QTreeWidget, notify):
        self._tree = tree
        self._notify = notify
        self._root = QTreeWidgetItem(tree, ["Tags"])
        self._root.setIcon(0, row_icon(_TAG_ICON))
        not_draggable(self._root)
        self._root.setData(0, _ROW_ROLE, _ANY_TAG)
        # The arrow is shown before the tags are read: opening it reads them.
        self._root.setChildIndicatorPolicy(_SHOW_INDICATOR)
        self._loaded = False
        self._expanded = RememberedNames(
            lambda: mw.col, _OPEN_TAGS_KEY, limit=_OPEN_TAGS_REMEMBERED
        )
        # The sidebar filter, while it is on. What the user opens and closes
        # in that view is not remembered, nor is what the filter opens.
        self._needle = ""
        self._open_before_filter = False

    def refresh(self) -> None:
        """Drop the rows; read the tags again now if the section is open or
        filtered."""
        self._root.takeChildren()
        self._loaded = False
        if self._needle:
            self._load_filtered()
        elif self._root.isExpanded():
            self._load()

    def filter(self, needle: str) -> None:
        """Show only what the filter *needle* lets through; "" ends it and
        puts the section back as it was."""
        if needle and not self._needle:
            self._open_before_filter = self._root.isExpanded()
        ending = bool(self._needle) and not needle
        self._needle = needle
        if ending:
            self._root.setHidden(False)
            self._tree.blockSignals(True)
            self._root.setExpanded(self._open_before_filter)
            self._tree.blockSignals(False)
        if needle or ending:
            self.refresh()

    def expansion_changed(self, item: QTreeWidgetItem, expanded: bool) -> bool:
        """React to a row being opened or closed; False if it is not ours."""
        row = item.data(0, _ROW_ROLE)
        if row is None:
            return False
        if self._needle:
            if expanded and isinstance(row, TagNode) and item.childCount() == 0:
                under_match = self._under_match(item)
                self._fill_filtered(
                    item, let_through(row, self._needle, under_match), under_match
                )
        elif isinstance(row, TagNode):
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

    # ── Rename, delete, move ──

    def run_menu(self, item: QTreeWidgetItem, parent: QWidget, global_pos) -> None:
        """Show the tag menu for *item*, if it is a tag row, and act on it."""
        node = item.data(0, _ROW_ROLE)
        if not isinstance(node, TagNode):
            return
        menu = QMenu(parent)
        rename_action = menu.addAction("Rename tag\u2026")
        delete_action = menu.addAction("Delete tag\u2026")
        chosen = menu.exec(global_pos)
        if chosen == rename_action:
            prompt_rename_tag(parent, node.full_name, self._notify)
        elif chosen == delete_action:
            confirm_delete_tag(parent, node.full_name, self._notify)

    def can_drop(self, source: QTreeWidgetItem, target: QTreeWidgetItem | None) -> bool:
        """True when *source* is a tag row that may be moved under *target*:
        another tag row, or the "Tags" row for the top level."""
        node = source.data(0, _ROW_ROLE)
        if not isinstance(node, TagNode) or target is None:
            return False
        if source.parent() is target:
            return False  # already there
        if target is self._root:
            return True
        onto = target.data(0, _ROW_ROLE)
        if not isinstance(onto, TagNode):
            return False
        # Not onto itself or into its own subtree (tag names ignore case).
        return not (onto.full_name + SEPARATOR).casefold().startswith(
            (node.full_name + SEPARATOR).casefold()
        )

    def drop(self, source: QTreeWidgetItem, target: QTreeWidgetItem) -> None:
        new_parent = "" if target is self._root else target.data(0, _ROW_ROLE).full_name
        reparent_tag(
            self._tree, source.data(0, _ROW_ROLE).full_name, new_parent, self._notify
        )

    def _load(self) -> None:
        self._loaded = True
        col = mw.col
        if col is None:
            return
        self._root.addChild(self._untagged_row())
        self._add_rows(self._root, tag_roots(col))

    def _load_filtered(self) -> None:
        col = mw.col
        if col is None:
            return
        section_matches = name_matches(self._root.text(0), self._needle)
        found = name_matches("Untagged", self._needle)
        if section_matches or found:
            self._root.addChild(self._untagged_row())
        roots = tag_roots(col) if section_matches else matching_roots(col, self._needle)
        if self._fill_filtered(self._root, roots, section_matches):
            found = True
        self._root.setHidden(not (section_matches or found))
        self._tree.blockSignals(True)
        self._root.setExpanded(found)
        self._tree.blockSignals(False)

    def _fill_filtered(
        self, parent: QTreeWidgetItem, nodes: list[TagNode], under_match: bool
    ) -> bool:
        self._tree.blockSignals(True)
        try:
            return fill_filtered(parent, nodes, self._needle, under_match, _tag_row)
        finally:
            self._tree.blockSignals(False)

    def _under_match(self, item: QTreeWidgetItem) -> bool:
        """True if *item* or a row above it matches the filter."""
        while item is not None:
            if name_matches(item.text(0), self._needle):
                return True
            item = item.parent()
        return False

    def _untagged_row(self) -> QTreeWidgetItem:
        untagged = QTreeWidgetItem(["Untagged"])
        untagged.setIcon(0, row_icon(_UNTAGGED_ICON))
        not_draggable(untagged)
        untagged.setData(0, _ROW_ROLE, _UNTAGGED)
        return untagged

    def _fill(self, item: QTreeWidgetItem, node: TagNode) -> None:
        if item.childCount() == 0:
            self._add_rows(item, node.children())

    def _add_rows(self, parent: QTreeWidgetItem, nodes: list[TagNode]) -> None:
        rows = []
        for node in nodes:
            row = _tag_row(node)
            if node.has_children:
                row.setChildIndicatorPolicy(_SHOW_INDICATOR)
            rows.append(row)
        parent.addChildren(rows)
        openable = {node.full_name for node in nodes if node.has_children}
        for row, node in zip(rows, nodes):
            if node.full_name in openable and node.full_name in self._expanded:
                self._fill(row, node)
                row.setExpanded(True)
        # Remembered as open on this level, but no longer a tag with tags
        # below it: renamed, deleted or emptied since.
        level = nodes[0].full_name.rpartition(SEPARATOR)[0] if nodes else None
        self._expanded.discard(*(
            name for name in self._expanded
            if name.rpartition(SEPARATOR)[0] == level and name not in openable
        ))


def _tag_row(node: TagNode) -> QTreeWidgetItem:
    row = QTreeWidgetItem([node.name])
    row.setIcon(0, row_icon(_TAG_ICON))
    row.setData(0, _ROW_ROLE, node)
    return row
