"""A sidebar section of rows that each stand for one search.

Used for the sections whose rows are known as a whole (saved searches, today,
flags, card state, note types). The rows are read when the section is opened
and read again on refresh() if it is open; rows the user had expanded are
expanded again, also after a restart (they are kept in the collection's
config).
"""
from __future__ import annotations

from collections.abc import Callable

from aqt import mw
from aqt.qt import QTreeWidget, QTreeWidgetItem, Qt

from ..core.remembered_names import RememberedNames
from ..core.sidebar_searches import RowIcon, SearchRow
from .icons import row_icon
from .row_filter import show_all, show_matching
from .rows import not_draggable

_SEARCH_ROLE = Qt.ItemDataRole.UserRole + 3

_Indicator = QTreeWidgetItem.ChildIndicatorPolicy


class SearchSection:
    """Owns the *title* row of *tree* and the search rows below it.

    *icon* is the section row's; *read_rows* gives the rows for a
    collection; *root_search*, if the section row itself stands for a
    search, gives that.
    """

    def __init__(
        self,
        tree: QTreeWidget,
        title: str,
        icon: RowIcon,
        read_rows: Callable[[object], list[SearchRow]],
        root_search: Callable[[object], str] | None = None,
    ):
        self._tree = tree
        self._read_rows = read_rows
        self._root_search = root_search
        self._root = QTreeWidgetItem(tree, [title])
        self._root.setIcon(0, row_icon(icon))
        not_draggable(self._root)
        self._set_loaded(False)
        # The labels of the open rows below the root, kept per section.
        self._expanded = RememberedNames(
            lambda: mw.col, f"cardBrowser_sidebar_open_{title.lower().replace(' ', '_')}"
        )
        # The sidebar filter, while it is on. What the user opens and closes
        # in that view is not remembered, nor is what the filter opens.
        self._needle = ""
        self._open_before_filter = False

    def refresh(self) -> None:
        """Drop the rows; read them again now if the section is open or
        filtered."""
        self._root.takeChildren()
        self._set_loaded(False)
        if self._needle:
            self._apply_filter()
        elif self._root.isExpanded():
            self._load()

    def filter(self, needle: str) -> None:
        """Show only what the filter *needle* lets through; "" ends it and
        puts the section back as it was."""
        if needle and not self._needle:
            self._open_before_filter = self._root.isExpanded()
        ending = bool(self._needle) and not needle
        self._needle = needle
        if needle:
            self._apply_filter()
        elif ending:
            self._tree.blockSignals(True)
            show_all(self._root)
            self._root.setExpanded(self._open_before_filter)
            self._restore_open_rows()
            self._tree.blockSignals(False)

    def _apply_filter(self) -> None:
        if not self._loaded:
            self._load()
        self._tree.blockSignals(True)
        show_matching(self._root, self._needle)
        self._tree.blockSignals(False)

    def expansion_changed(self, item: QTreeWidgetItem, expanded: bool) -> bool:
        """React to a row being opened or closed; False if it is not ours."""
        if item is self._root:
            if expanded and not self._loaded:
                self._load()
            return True
        if item.parent() is not self._root:
            return False
        if self._needle:
            return True
        if expanded:
            self._expanded.add(item.text(0))
        else:
            self._expanded.discard(item.text(0))
        return True

    def search_for(self, item: QTreeWidgetItem) -> str | None:
        """The Anki search a click on *item* asks for; None if it is not ours."""
        if item is self._root:
            col = mw.col
            return self._root_search(col) if self._root_search and col else None
        return item.data(0, _SEARCH_ROLE)

    def _set_loaded(self, loaded: bool) -> None:
        # Until the rows are read the arrow is shown regardless: opening the
        # section is what reads them. After that an empty section has none.
        self._loaded = loaded
        self._root.setChildIndicatorPolicy(
            _Indicator.DontShowIndicatorWhenChildless if loaded
            else _Indicator.ShowIndicator
        )

    def _load(self) -> None:
        self._set_loaded(True)
        col = mw.col
        if col is None:
            return
        rows = self._read_rows(col)
        self._root.addChildren(_items(rows))
        labels = {row.label for row in rows}
        self._expanded.discard(*(name for name in self._expanded if name not in labels))
        self._restore_open_rows()

    def _restore_open_rows(self) -> None:
        for i in range(self._root.childCount()):
            item = self._root.child(i)
            item.setExpanded(item.text(0) in self._expanded)


def _items(rows) -> list[QTreeWidgetItem]:
    items = []
    for row in rows:
        item = QTreeWidgetItem([row.label])
        item.setIcon(0, row_icon(row.icon))
        not_draggable(item)
        item.setData(0, _SEARCH_ROLE, row.search)
        item.addChildren(_items(row.children))
        items.append(item)
    return items
