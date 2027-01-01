"""Scrolls the sidebar tree and opens its rows under a row being dragged.

Qt's item views do both for a drag in their own dragMoveEvent, which the
sidebar's tree does not call: that path belongs to Qt moving the rows itself,
and here a drop starts an operation on the collection instead.
"""
from __future__ import annotations

from collections.abc import Callable

from aqt.qt import (
    QModelIndex,
    QPersistentModelIndex,
    QPoint,
    QTimer,
    QTreeWidget,
    QTreeWidgetItem,
)

# Anki's sidebar opens a row a drag rests on after this long.
_OPEN_DELAY_MS = 600
_SCROLL_INTERVAL_MS = 50


class DragAssist:
    """Told where a drag over *tree* is; scrolls while it is held at the top
    or bottom edge, and opens a closed row it rests on if *may_open* says so
    for that row (the rows the drag could be dropped on)."""

    def __init__(self, tree: QTreeWidget, may_open: Callable[[QTreeWidgetItem], bool]):
        self._tree = tree
        self._may_open = may_open
        self._pos = QPoint()
        # A persistent index, not the item: the rows can be rebuilt while a
        # drag is under way.
        self._resting_on = QPersistentModelIndex()
        self._scroll_timer = QTimer(tree)
        self._scroll_timer.setInterval(_SCROLL_INTERVAL_MS)
        self._scroll_timer.timeout.connect(self._scroll)
        self._open_timer = QTimer(tree)
        self._open_timer.setSingleShot(True)
        self._open_timer.setInterval(_OPEN_DELAY_MS)
        self._open_timer.timeout.connect(self._open)

    def moved(self, pos: QPoint) -> None:
        """The drag is now at *pos* (viewport coordinates)."""
        self._pos = pos
        if self._scroll_step() == 0:
            self._scroll_timer.stop()
        elif not self._scroll_timer.isActive():
            self._scroll_timer.start()
        self._rest()

    def _rest(self) -> None:
        """Time the rest anew if the row under the drag is another one."""
        index = self._tree.indexAt(self._pos)
        if index != QModelIndex(self._resting_on):
            self._resting_on = QPersistentModelIndex(index)
            self._open_timer.start()

    def stop(self) -> None:
        """The drag ended or left the tree."""
        self._scroll_timer.stop()
        self._open_timer.stop()
        self._resting_on = QPersistentModelIndex()

    def _scroll_step(self) -> int:
        """Rows to scroll by for the drag's position: -1, 0 or 1."""
        margin = self._tree.autoScrollMargin()
        if self._pos.y() < margin:
            return -1
        if self._pos.y() >= self._tree.viewport().height() - margin:
            return 1
        return 0

    def _scroll(self) -> None:
        bar = self._tree.verticalScrollBar()
        bar.setValue(bar.value() + self._scroll_step() * bar.singleStep())
        self._rest()  # the rows moved under a drag that did not

    def _open(self) -> None:
        item = self._tree.itemFromIndex(QModelIndex(self._resting_on))
        if item is None or item.isExpanded() or not self._may_open(item):
            return
        can_open = item.childCount() > 0 or (
            item.childIndicatorPolicy()
            == QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator
        )
        if can_open:
            item.setExpanded(True)
