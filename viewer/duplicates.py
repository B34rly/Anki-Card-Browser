"""Find duplicates for CardBrowserWidget, through Anki's own dialog.

Anki's Find Duplicates dialog searches a field for repeated values and lists
each group as a link carrying a search for its notes. It hands a clicked link
to the Browser it was opened from; DuplicatesDialog hands it to this browser,
and FindDuplicatesMixin shows the notes.
"""
from __future__ import annotations

from aqt import mw
from aqt.browser.find_duplicates import FindDuplicatesDialog


class DuplicatesDialog(FindDuplicatesDialog):
    """Anki's dialog, with a clicked group shown by *viewer*."""

    def __init__(self, viewer):
        # Besides handling a click, Anki's dialog uses its browser only as
        # the Qt parent of itself and of its search.
        super().__init__(browser=viewer, mw=mw)

    def _on_duplicate_clicked(self, link: str) -> None:
        self.browser.show_duplicates(link)


class FindDuplicatesMixin:
    def _open_find_duplicates(self) -> None:
        if mw.col is not None:
            DuplicatesDialog(self)  # shows itself; Anki collects it on close

    def show_duplicates(self, query: str) -> None:
        """Show the notes matching *query* (a group from the dialog).

        Duplicates are found across the collection, so the view moves to all
        decks: the deck dropdown shows the move, and a toast names it.
        """
        self.set_search_query(query)
        all_decks = self._combo.findData(0)
        if self._combo.currentIndex() != all_decks:
            self._combo.setCurrentIndex(all_decks)
            self.tray.show_toast("Showing the duplicates in all decks")
