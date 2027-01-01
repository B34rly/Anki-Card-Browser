"""Deck-level bridge commands for CardTray: the deck header's review buttons
and its "+" menu (add card, add/rename/delete/export deck).

DeckCommandsMixin only orchestrates: prompts and deck mutations live in
decks/ops.py, and a structural change is reported to the viewer, which
rebuilds the sidebar and the tray. Shares CardTray's state contract (see
tray.py).
"""
from __future__ import annotations

from anki.cards import CardId
from anki.decks import DeckId
from aqt import mw
from aqt.operations import CollectionOp
from aqt.qt import QMessageBox

from ..decks.ops import (
    confirm_delete_deck,
    open_add_cards,
    open_export_deck,
    prompt_new_subdeck,
    prompt_rename_deck,
)


class DeckCommandsMixin:
    def _notify_tree_changed(self) -> None:
        """Tell the viewer the deck structure changed.

        The viewer refreshes both the sidebar and this tray in response (the
        tray must not also render here — that would double the work).
        """
        self.subdeck_created.emit()

    def _on_review_due_deck(self, col, payload: str) -> None:
        """Open Anki's reviewer for this deck (due cards only)."""
        deck_id = int(payload)
        if col.decks.get(DeckId(deck_id)):
            col.decks.set_current(DeckId(deck_id))
            mw.moveToState("review")

    def _on_force_review_deck(self, col, payload: str) -> None:
        """Reset every card in the subtree to due today, then start review.

        This overwrites scheduling for the whole deck, so confirm first. The
        reset runs as an op, so the (still open, or later reopened) browser
        refreshes its badges through the normal pipeline.
        """
        deck_id = int(payload)
        deck = col.decks.get(DeckId(deck_id))
        cids = col.decks.cids(DeckId(deck_id), children=True)
        if not deck or not cids:
            return
        confirm = QMessageBox.question(
            self, "Force Review All",
            f'This resets all {len(cids)} card(s) in "{deck["name"]}" to be '
            f"due today, overwriting their current schedule.\n\nContinue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        card_ids = [CardId(c) for c in cids]

        def _start_review(_res) -> None:
            col.decks.set_current(DeckId(deck_id))
            mw.moveToState("review")

        CollectionOp(
            self, lambda c: c.sched.set_due_date(card_ids, "0")
        ).success(_start_review).run_in_background(initiator=self)

    def _on_add_card(self, col, payload: str) -> None:
        open_add_cards(int(payload))

    def _on_add_subdeck(self, col, payload: str) -> None:
        deck = col.decks.get(DeckId(int(payload)))
        if deck and prompt_new_subdeck(self, deck["name"]):
            self._notify_tree_changed()

    def _on_add_sibling_subdeck(self, col, payload: str) -> None:
        deck = col.decks.get(DeckId(int(payload)))
        if not deck:
            return
        parts = deck["name"].split("::")
        if len(parts) < 2:
            return  # root deck has no parent to add a sibling under
        parent_name = "::".join(parts[:-1])
        if prompt_new_subdeck(self, parent_name, title="New Sibling Subdeck"):
            self._notify_tree_changed()

    def _on_rename_deck(self, col, payload: str) -> None:
        if prompt_rename_deck(self, int(payload)):
            self._notify_tree_changed()

    def _on_delete_deck(self, col, payload: str) -> None:
        if confirm_delete_deck(self, int(payload)):
            self._notify_tree_changed()

    def _on_export_deck(self, col, payload: str) -> None:
        open_export_deck(int(payload))
