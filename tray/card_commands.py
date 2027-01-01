"""Card-level bridge commands for CardTray: per-card menu actions, the
multiselect bar, drag-and-drop moves and deletes.

CardCommandsMixin only starts the op (the mutations live in actions.py); the
page update comes from the op pipeline in tray.py. Shares CardTray's state
contract (see tray.py).
"""
from __future__ import annotations

import json

from aqt import mw

from . import actions
from ..core.card_data import get_sibling_cards


class CardCommandsMixin:
    def _on_card_action(self, col, action: str, cids) -> None:
        """Start the op for a per-card / per-group menu action.

        No refresh here: the op fires operation_did_execute and the pipeline
        (_on_operation_did_execute) applies the minimal page update.
        """
        if action in ("add_tag", "remove_tag"):
            actions.prompt_tag_action(self, col, action, cids)
        elif action == "toggle_mark":
            actions.toggle_mark(self, col, cids)
        elif action == "change_deck":
            target = actions.prompt_change_deck(self, col, cids)
            if target is not None:
                actions.move_cards(self, col, cids, target)
        elif action == "change_notetype":
            actions.open_change_notetype(self, col, cids)
        elif action == "create_copy":
            actions.open_create_copy(col, cids)
        elif action == "export_notes":
            actions.open_export_notes(self, col, cids)
        else:
            actions.apply_scheduling_action(self, col, action, cids)

    def _on_bulk_action(self, col, payload: str) -> None:
        """Multiselect bar: "<action>:<lead cids>". Leads are expanded to
        their group members; the selection is cleared once an op actually
        started (a cancelled prompt keeps it). Refresh comes from the op
        pipeline."""
        action, cids_s = payload.split(":", 1)
        leads = [int(c) for c in cids_s.split(",") if c]
        if not leads:
            return
        card_ids = self._builder.expand_group_cids(leads)

        if action == "change_deck":
            target = actions.prompt_change_deck(self, col, card_ids)
            started = target is not None and actions.move_cards(
                self, col, card_ids, target
            )
        elif action == "delete":
            started = actions.delete_cards(self, col, card_ids)
        elif action in ("add_tag", "remove_tag"):
            started = actions.prompt_tag_action(self, col, action, card_ids)
        elif action == "toggle_mark":
            started = actions.toggle_mark(self, col, card_ids)
        elif action == "find_replace":
            started = actions.prompt_find_replace(self, col, card_ids)
        elif action == "change_notetype":
            # The dialog is async — we can't know whether it will be
            # confirmed, so the selection stays put either way.
            actions.open_change_notetype(self, col, card_ids)
            started = False
        elif action == "export_notes":
            # Nothing changes, and the user may want to go on with the
            # selection once the file is written.
            actions.open_export_notes(self, col, card_ids)
            started = False
        else:
            started = actions.apply_scheduling_action(self, col, action, card_ids)
        if started:
            self._web.eval("clearSelection()")

    def _on_select_notes(self, col, payload: str) -> None:
        """Selection bar: "<lead cids>". Answers with every card of the
        selected units' notes; the page adds the ones that are its units."""
        leads = [int(c) for c in payload.split(",") if c]
        siblings = get_sibling_cards(col, self._builder.expand_group_cids(leads))
        self._web.eval(f"selectUnits({json.dumps([str(c) for c in siblings])})")

    def move_units_to_deck(self, deck_id: int, cids_str: str) -> None:
        """Public entry for drops landing outside the page (the sidebar
        tree): identical to an in-page drop on a section header."""
        col = mw.col
        if col is None:
            return
        self._on_move_cards(col, f"{deck_id}:{cids_str}")

    def _on_move_cards(self, col, payload: str) -> None:
        """Drag-and-drop: "<deck_id>:<cids>". Lead cids stand in for their
        whole group (the drag handle is the group frame; inner cards aren't
        draggable). The set_deck op drives the page update — the spot path
        rebuilds both ends of the move (or falls back to a full render under
        filters / around groups / in the root area)."""
        did_s, cids_s = payload.split(":", 1)
        leads = [int(c) for c in cids_s.split(",") if c]
        if not leads:
            return
        moved = self._builder.expand_group_cids(leads)
        if actions.move_cards(self, col, moved, int(did_s)):
            self._web.eval("clearSelection()")

    def _on_delete_card(self, col, payload: str) -> None:
        cids = [int(c) for c in payload.split(",") if c]
        if cids and actions.delete_cards(self, col, cids):
            # DOM removal, counts, title, and closing an affected open
            # detail all happen in the op pipeline (deletes touching a
            # rendered group correctly force a full render there).
            self._web.eval("clearSelection()")
