"""Create a filtered deck from what CardBrowserWidget is showing, through
Anki's own Filtered Deck dialog.

FilteredDeckMixin hands the dialog the search the view runs: the search box's
query within the deck being shown. The dialog creates and builds the deck.
"""
from __future__ import annotations

from aqt import dialogs, mw

from ..core.search import InvalidSearch, scoped_search
from .filter_bar import build_criteria


class FilteredDeckMixin:
    def create_filtered_deck(self, second_filter: bool = False) -> None:
        """Open Anki's Filtered Deck dialog on the current search, as its
        first filter or, with *second_filter*, as its second one."""
        col = mw.col
        if col is None:
            return
        try:
            search = scoped_search(
                col, self.current_search(), int(self._combo.currentData() or 0)
            )
        except InvalidSearch as err:
            self.tray.show_toast(str(err))
            return
        if self._filters_outside_the_search():
            self.tray.show_toast(
                "The filtered deck uses the search only, not the other filters"
            )
        which = "search_2" if second_filter else "search"
        dialogs.open("FilteredDeckConfigDialog", mw, **{which: search})

    def _filters_outside_the_search(self) -> bool:
        """Whether a state chip, the tag filter or a range narrows the view:
        those are applied here, not written into the search."""
        return bool(
            any(chip.isChecked() for chip in self._chip_buttons.values())
            or self._tag_combo.currentData()
            or build_criteria(self)
        )
