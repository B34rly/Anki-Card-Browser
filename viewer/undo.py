"""Undo / redo buttons for CardBrowserWidget.

Same ops as Anki's Edit menu, surfaced in the browser because the window
host has no menu bar. UndoMixin triggers them and keeps the buttons' enabled
state and labels in step with the collection's undo stack.
"""
from __future__ import annotations

from aqt import mw

from ..tray.actions import undo_redo
from .style import _SVG_REDO, _SVG_UNDO, _svg_icon


class UndoMixin:
    def trigger_undo(self) -> None:
        undo_redo(self.tray)

    def trigger_redo(self) -> None:
        undo_redo(self.tray, redo=True)

    def _update_undo_actions(self) -> None:
        """Enable/label the undo & redo buttons from the collection's state."""
        undo_label = redo_label = ""
        col = getattr(mw, "col", None)
        if col is not None:
            try:
                status = col.undo_status()
                undo_label, redo_label = status.undo, status.redo
            except Exception:
                pass
        color = self.palette().windowText().color().name()
        self._undo_btn.setIcon(_svg_icon(_SVG_UNDO.format(color=color)))
        self._redo_btn.setIcon(_svg_icon(_SVG_REDO.format(color=color)))
        self._undo_btn.setEnabled(bool(undo_label))
        self._undo_btn.setToolTip(
            f"Undo {undo_label} (Ctrl+Z)" if undo_label else "Nothing to undo"
        )
        self._redo_btn.setEnabled(bool(redo_label))
        self._redo_btn.setToolTip(
            f"Redo {redo_label} (Ctrl+Shift+Z)" if redo_label else "Nothing to redo"
        )
