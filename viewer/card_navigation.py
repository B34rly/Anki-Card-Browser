"""Going to one card in CardBrowserWidget.

CardNavigationMixin.show_card is what opening the browser from the reviewer
uses (hosts.py): it brings the deck, the filters and the scroll position to
where the card is.
"""
from __future__ import annotations

from aqt import mw

from ..decks import top_level_deck_of_card


class CardNavigationMixin:
    def show_card(self, cid: int) -> None:
        """Show card *cid*: scrolled to, with the focus ring on its unit.

        The view moves to the card's top-level deck unless it has the card
        already, and filters are cleared only when they hide the card.
        """
        if mw.col is None:
            return
        if not self.tray.holds_card(cid):
            self._show_deck_of(cid)
        if self.tray.holds_card(cid) and not self.tray.shows_card(cid):
            self._clear_all_filters()
            self.tray.show_toast("Cleared the filters to show the card")
        self.tray.reveal_card(cid)

    def _show_deck_of(self, cid: int) -> None:
        """Move the dropdown to the top-level deck card *cid* is in."""
        index = self._combo.findData(top_level_deck_of_card(cid))
        if index >= 0:
            self._combo.setCurrentIndex(index)
