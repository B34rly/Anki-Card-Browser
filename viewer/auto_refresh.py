"""Keeping CardBrowserWidget current with the collection.

AutoRefreshMixin reacts to what the tray cannot handle on its own: structural
(deck / notetype) changes and finished syncs, both of which rebuild the deck
dropdown, the sidebar and the tray, and changes to the tag list that touch no
note, which rebuild the sidebar's Tags section. Card- and note-level changes go through
the tray's own pipeline. A change that arrives while the widget is hidden is
remembered and applied by the widget's showEvent.
"""
from __future__ import annotations

from aqt import gui_hooks


class AutoRefreshMixin:
    _needs_refresh_on_show: bool = False

    def _hook(self) -> None:
        gui_hooks.operation_did_execute.append(self._on_operation_did_execute)
        gui_hooks.sync_did_finish.append(self._on_sync_did_finish)

    def _unhook(self) -> None:
        for hook, cb in (
            (gui_hooks.operation_did_execute, self._on_operation_did_execute),
            (gui_hooks.sync_did_finish, self._on_sync_did_finish),
        ):
            try:
                hook.remove(cb)
            except ValueError:
                pass

    def _on_sync_did_finish(self) -> None:
        """Fully refresh after a sync.

        Synced changes carry their original (remote) mod times, so the
        tray's watermark diff can't see them — a full refresh is
        the only reliable response. Scroll position is preserved.
        """
        if self.isVisible():
            self._populate_combo(force_render=True)
        else:
            self._needs_refresh_on_show = True

    def _on_operation_did_execute(self, changes, handler) -> None:
        """React to structural collection changes (deck / notetype).

        Card- and note-level changes are handled by the tray's own
        operation_did_execute handler (one pipeline for our ops and external
        ones alike); this widget only rebuilds what the tray can't — the
        top-level deck dropdown and the sidebar (a rename keeps ids but
        changes labels/templates).
        """
        self._update_undo_actions()  # every op shifts the undo/redo stack
        if changes.tag and not changes.note:
            # The tray reports tag changes that come with note changes
            # (tags_changed). A change to the tag list alone, such as an
            # unused tag removed, reaches nobody else.
            self._sidebar.refresh_tags()
        if not (changes.deck or changes.notetype):
            return
        if not self.isVisible():
            self._needs_refresh_on_show = True
            return
        try:
            self._populate_combo(force_render=True)
        except Exception:
            # Never leave a stale view because a refresh hit an edge case.
            self._refresh_current_deck()
