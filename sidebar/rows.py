"""What the sidebar's sections have in common about a row."""
from __future__ import annotations

from aqt.qt import QTreeWidgetItem, Qt


def not_draggable(item: QTreeWidgetItem) -> None:
    """Rows can be dragged unless marked: only deck and tag rows move."""
    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDragEnabled)
