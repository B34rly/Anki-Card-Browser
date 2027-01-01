"""A combo box whose rows are fetched when the user reaches for it.

For lists that are costly to read and often never looked at: the owner marks
the rows stale when their source changes, and is asked for fresh ones only
once the combo is opened or focused.
"""
from __future__ import annotations

from aqt.qt import QComboBox, pyqtSignal


class OnDemandComboBox(QComboBox):
    # The rows are stale and about to be used: repopulate now.
    rows_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stale = True

    def mark_stale(self) -> None:
        """The source of the rows changed; fetch them again on next use."""
        self._stale = True

    def _request_rows(self) -> None:
        if self._stale:
            self._stale = False
            self.rows_requested.emit()

    def showPopup(self) -> None:
        self._request_rows()
        super().showPopup()

    def focusInEvent(self, event) -> None:
        # Arrow keys and the wheel step through the rows without a popup.
        self._request_rows()
        super().focusInEvent(event)
