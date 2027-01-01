"""The filter toolbar's behaviour for CardBrowserWidget: the card search box
and its history, state chips, the tag/flag/notetype dropdowns, and sort.

FilteringMixin gathers the controls' state and pushes it to the tray
(_apply_filters is the single exit), and keeps the controls in step with
what the tray reports back. The controls themselves are built in layout.py
and filter_bar.py.
"""
from __future__ import annotations

from aqt import mw
from aqt.qt import Qt

from ..core.search import InvalidSearch, Join, combine_searches
from .filter_bar import (
    FLAG_NAMES,
    _silent_reset_combo,
    _silent_reset_spins,
    build_criteria,
    update_filter_chips,
)
from .searches import (
    load_history,
    load_saved_searches,
    open_saved_search_menu,
    push_history,
)
from .style import _SVG_ARROW_DOWN, _SVG_ARROW_UP, _svg_icon


class FilteringMixin:
    def _toggle_filter_panel(self) -> None:
        vis = not self._filter_panel.isVisible()
        self._filter_panel.setVisible(vis)

    def _on_chip_toggled(self, _checked: bool) -> None:
        self._apply_filters()

    def _on_tag_filter_requested(self, tag: str) -> None:
        """A tag pill was clicked in the page — filter by that tag."""
        idx = self._tag_combo.findData(tag)
        if idx < 0:
            self._tag_combo.addItem(tag, userData=tag)
            idx = self._tag_combo.count() - 1
        # currentIndexChanged → _apply_filters (no-op when already selected).
        self._tag_combo.setCurrentIndex(idx)

    @staticmethod
    def _repopulate_filter_combo(combo, default_label: str, default_data, items) -> None:
        """Rebuild a filter combo's rows, preserving the current selection.

        *items* is (data, label) pairs; the "all" entry is row 0. A previous
        selection that vanished from the deck falls back to the default (the
        default datas — "" and 0 — are falsy, so they never trigger a lookup).
        """
        prev = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(default_label, userData=default_data)
        for data, label in items:
            combo.addItem(label, userData=data)
        if prev:
            idx = combo.findData(prev)
            if idx >= 0:
                combo.setCurrentIndex(idx)
        combo.blockSignals(False)

    def _load_tag_rows(self) -> None:
        """Fill the tag combo with the current deck's tags, as it is opened."""
        self._repopulate_filter_combo(
            self._tag_combo, "All tags", "",
            [(t, t) for t in self.tray.deck_tags()],
        )

    def _on_flags_updated(self, flags: list) -> None:
        """Called when the tray emits flag values present in the current deck."""
        self._repopulate_filter_combo(
            self._flag_combo, "Any flag", 0,
            [(f, FLAG_NAMES.get(f, f"Flag {f}")) for f in flags],
        )

    def _on_notetypes_updated(self, pairs: list) -> None:
        """Called when the tray emits (mid, name) notetype pairs for the deck."""
        self._repopulate_filter_combo(
            self._notetype_combo, "All notetypes", 0, pairs
        )

    # ── Search box ──

    def _open_saved_searches(self) -> None:
        open_saved_search_menu(self, self._saved_search_btn)
        self._refresh_sidebar_searches()  # the menu can save and remove

    def _refresh_sidebar_searches(self) -> None:
        """Rebuild the sidebar's search rows from the collection as it is now."""
        if mw.col is not None:
            self._sidebar.refresh_searches(load_saved_searches(mw.col))

    def _focus_search(self) -> None:
        """Put the cursor in the card-search box (Ctrl+F, / from the page)."""
        self._card_search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self._card_search.selectAll()

    def current_search(self) -> str:
        """The query in the search box, as typed."""
        return self._card_search.text().strip()

    def set_search_query(self, query: str) -> None:
        """Show the cards matching Anki search *query* in the current view.

        The one way to search from code: the query goes into the search box
        and is applied at once (no debounce), within the deck being shown
        and together with the other filters, exactly as if it were typed.
        """
        self._card_search.setText(query)
        self._apply_filters()

    def join_search(self, query: str, join: Join, negate: bool = False) -> None:
        """Join Anki search *query* to the one in the box and show the result.

        If Anki rejects the combination (the box holds a query it cannot
        parse), nothing changes and its message is shown as for a query
        entered in the box.
        """
        if mw.col is None:
            return
        try:
            combined = combine_searches(
                mw.col, self.current_search(), query, join, negate
            )
        except InvalidSearch as err:
            self._on_search_failed(str(err))
            self.tray.show_toast(str(err))
            return
        self.set_search_query(combined)

    def _on_match_count(self, visible: int, total: int, filtered: bool) -> None:
        """Show "N matches" beside the box while any filter is active."""
        if self._search_error:
            return  # the label is saying why the box's query is not applied
        if not filtered:
            self._set_match_label("")
            return
        noun = "match" if visible == 1 else "matches"
        self._set_match_label(f"{visible} {noun}")

    def _on_search_failed(self, message: str) -> None:
        """Anki rejected the box's query: say so where the match count goes.

        The label stays short because this happens between keystrokes of a
        query being typed; Anki's full message is its tooltip, and a toast
        once the query is entered (_commit_search).
        """
        self._search_error = message
        self._set_match_label("Invalid search", error=True)

    def _set_match_label(self, text: str, error: bool = False) -> None:
        self._match_label.setText(text)
        self._match_label.setToolTip(self._search_error)
        self._match_label.setProperty("error", error)
        self._match_label.style().unpolish(self._match_label)
        self._match_label.style().polish(self._match_label)
        self._match_label.setVisible(bool(text))

    def _commit_search(self) -> None:
        """Enter or focus-out: record the query, or say why it is invalid."""
        if self._search_timer.isActive():
            self._apply_filters()  # the verdict on what is in the box now
        text = self.current_search()
        if not text or mw.col is None:
            return
        if self._search_error:
            self.tray.show_toast(self._search_error)
            return
        self._history_model.setStringList(push_history(mw.col, text))

    def _reload_search_history(self) -> None:
        if mw.col is not None:
            self._history_model.setStringList(load_history(mw.col))

    # ── Applying and clearing ──

    def _apply_filters(self) -> None:
        """Gather current filter/sort state and push to the tray."""
        # A chip click / sort change / clear-all landing while the search
        # debounce is pending must not render the same page twice.
        self._search_timer.stop()
        # The tray reports a rejected query (search_failed) before it renders.
        self._search_error = ""
        search_text = self.current_search()
        active_chips = {k for k, btn in self._chip_buttons.items() if btn.isChecked()}
        tag_filter = self._tag_combo.currentData() or ""
        sort_key = self._sort_combo.currentData() or "deck"
        sort_reverse = not self._sort_ascending
        criteria = build_criteria(self)

        # Update the removable-chip row and filter button indicator
        update_filter_chips(self, criteria, tag_filter)
        has_advanced = bool(criteria or tag_filter)
        self._filter_btn.setProperty("hasFilters", has_advanced)
        self._filter_btn.style().unpolish(self._filter_btn)
        self._filter_btn.style().polish(self._filter_btn)

        self.tray.set_filters(search_text, active_chips, tag_filter, sort_key, sort_reverse, criteria)

    def _clear_all_filters(self) -> None:
        """Reset all filter controls to defaults (silently, then apply once)."""
        for btn in self._chip_buttons.values():
            btn.blockSignals(True)
            btn.setChecked(False)
            btn.blockSignals(False)
        for combo in (self._tag_combo, self._flag_combo,
                      self._notetype_combo, self._sort_combo):
            _silent_reset_combo(combo)
        _silent_reset_spins(
            self._ease_min, self._ease_max, self._ivl_min, self._ivl_max,
            self._lapse_min, self._lapse_max, self._reps_min, self._reps_max,
        )
        self._card_search.clear()
        self._sort_ascending = True
        self._update_sort_dir_icon()
        self._apply_filters()

    # ── Sort ──

    def _on_sort_requested(self, key: str) -> None:
        """A table column header click: set the sort, or flip direction."""
        idx = self._sort_combo.findData(key)
        if idx < 0:
            return
        if idx == self._sort_combo.currentIndex():
            self._sort_ascending = not self._sort_ascending
            self._update_sort_dir_icon()
            self._apply_filters()
        else:
            self._sort_combo.setCurrentIndex(idx)  # triggers _apply_filters

    def _on_sort_dir_clicked(self) -> None:
        self._sort_ascending = not self._sort_ascending
        self._update_sort_dir_icon()
        self._apply_filters()

    def _update_sort_dir_icon(self) -> None:
        """Update the asc/desc toggle button icon."""
        color = self.palette().windowText().color().name()
        desc = not self._sort_ascending
        # Down arrow = descending, Up arrow = ascending
        arrow = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" '
            f'fill="none" stroke="{color}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">'
            f'{_SVG_ARROW_DOWN if desc else _SVG_ARROW_UP}</svg>'
        )
        self._sort_dir_btn.setToolTip(
            "Descending (click for ascending)" if desc
            else "Ascending (click for descending)"
        )
        self._sort_dir_btn.setIcon(_svg_icon(arrow))
