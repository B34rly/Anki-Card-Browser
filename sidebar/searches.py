"""A sidebar section of rows that each stand for one search.

Used for the sections whose rows are known as a whole (saved searches, today,
flags, card state, note types). The rows are read when the section is opened
and read again on refresh() if it is open; rows the user had expanded are
expanded again, for the life of the widget.
"""
from __future__ import annotations

from collections.abc import Callable

from aqt import mw
from aqt.qt import QTreeWidget, QTreeWidgetItem, Qt

from ..core.sidebar_searches import SearchRow
from .rows import not_draggable

_SEARCH_ROLE = Qt.ItemDataRole.UserRole + 3

_Indicator = QTreeWidgetItem.ChildIndicatorPolicy


class SearchSection:
    """Owns the *title* row of *tree* and the search rows below it.

    *read_rows* gives the rows for a collection; *root_search*, if the
    section row itself stands for a search, gives that.
    """

    def __init__(
        self,
        tree: QTreeWidget,
        title: str,
        read_rows: Callable[[object], list[SearchRow]],
        root_search: Callable[[object], str] | None = None,
    ):
        self._read_rows = read_rows
        self._root_search = root_search
        self._root = QTreeWidgetItem(tree, [title])
        not_draggable(self._root)
        self._set_loaded(False)
        self._expanded: set[str] = set()  # labels of the open rows below the root

    def refresh(self) -> None:
        """Drop the rows; read them again now if the section is open."""
        self._root.takeChildren()
        self._set_loaded(False)
        if self._root.isExpanded():
            self._load()

    def expansion_changed(self, item: QTreeWidgetItem, expanded: bool) -> bool:
        """React to a row being opened or closed; False if it is not ours."""
        if item is self._root:
            if expanded and not self._loaded:
                self._load()
            return True
        if item.parent() is not self._root:
            return False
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
        items = _items(self._read_rows(col))
        self._root.addChildren(items)
        for item in items:
            if item.text(0) in self._expanded:
                item.setExpanded(True)


def _items(rows) -> list[QTreeWidgetItem]:
    items = []
    for row in rows:
        item = QTreeWidgetItem([row.label])
        not_draggable(item)
        item.setData(0, _SEARCH_ROLE, row.search)
        item.addChildren(_items(row.children))
        items.append(item)
    return items
