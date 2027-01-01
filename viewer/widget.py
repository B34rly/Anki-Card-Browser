"""CardBrowserWidget — the browser's outer widget.

The class assembles the panels (built in layout.py and filter_bar.py) around
the card tray and owns deck navigation (the top-level dropdown and the
sidebar tree), the View/Edit mode and the grid/table toggle. Its mixins each
hold one concern:

    filtering.FilteringMixin        filter toolbar: search, chips, sort
    card_navigation.CardNavigationMixin  going to one card (from the reviewer)
    duplicates.FindDuplicatesMixin  Anki's Find Duplicates, shown here
    filtered_deck.FilteredDeckMixin a filtered deck from the current search
    auto_refresh.AutoRefreshMixin   structural-change and sync refresh
    undo.UndoMixin                  undo / redo buttons
"""
from __future__ import annotations

from aqt import mw
from aqt.qt import (
    QSplitter,
    QTimer,
    QVBoxLayout,
    QWidget,
    Qt,
)

from ..decks import find_deck_node, get_top_level_decks
from ..tray import CardTray
from .auto_refresh import AutoRefreshMixin
from .card_navigation import CardNavigationMixin
from .duplicates import FindDuplicatesMixin
from .filtered_deck import FilteredDeckMixin
from .filter_bar import build_filter_panel
from .filtering import FilteringMixin
from .layout import build_deck_panel, build_search_row, build_view_row
from .style import (
    _QSS,
    _SVG_EDIT,
    _SVG_GRID,
    _SVG_REFRESH,
    _SVG_TABLE,
    _SVG_VIEW,
    _svg_icon,
)
from .undo import UndoMixin


class CardBrowserWidget(
    QWidget, FilteringMixin, CardNavigationMixin, FindDuplicatesMixin,
    FilteredDeckMixin, AutoRefreshMixin, UndoMixin,
):
    """Core browser widget: deck dropdown, sidebar tree, filter toolbar, and card tray.

    Used both inside a standalone QMainWindow (window mode) and embedded
    directly into Anki's main window layout (embedded mode).
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(_QSS)

        # ── Config (normalised so bad values fall back to documented defaults) ──
        conf = mw.addonManager.getConfig(__name__.split(".")[0]) or {}
        display_mode = conf.get("display_mode", "cards")
        if display_mode not in ("cards", "notes"):
            display_mode = "cards"
        self._default_edit_mode = bool(conf.get("default_edit_mode", True))
        edit_target = conf.get("edit_target", "browser")
        if edit_target not in ("browser", "inline"):
            edit_target = "browser"

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._splitter = QSplitter(Qt.Orientation.Horizontal)
        self._splitter.setHandleWidth(5)
        self._splitter.setChildrenCollapsible(False)
        self._splitter.addWidget(build_deck_panel(self))

        # ── Right panel: filter toolbar + card tray ──
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        right_layout.addWidget(build_search_row(self))
        right_layout.addWidget(build_view_row(self))

        # ── Filter panel (collapsed by default) ──
        self._filter_panel = build_filter_panel(self)
        self._filter_panel.setVisible(False)
        right_layout.addWidget(self._filter_panel)

        self.tray = CardTray(display_mode=display_mode, edit_target=edit_target)
        self.tray.visible_section_changed.connect(self._on_visible_section)
        self.tray.subdeck_created.connect(self._refresh_current_deck)
        self.tray.tags_changed.connect(self._tag_combo.mark_stale)
        self.tray.tags_changed.connect(self._sidebar.refresh_tags)
        self._sidebar.notice.connect(self.tray.show_toast)
        self.tray.flags_updated.connect(self._on_flags_updated)
        self.tray.notetypes_updated.connect(self._on_notetypes_updated)
        self.tray.tag_filter_requested.connect(self._on_tag_filter_requested)
        self.tray.match_count_updated.connect(self._on_match_count)
        self.tray.search_failed.connect(self._on_search_failed)
        self.tray.sort_requested.connect(self._on_sort_requested)
        self.tray.search_focus_requested.connect(self._focus_search)
        self.tray.filtered_deck_requested.connect(self.create_filtered_deck)
        self.tray.clear_filters_requested.connect(self._clear_all_filters)
        right_layout.addWidget(self.tray, 1)

        self._splitter.addWidget(right_panel)

        self._splitter.setSizes([260, 840])
        self._splitter.setStretchFactor(0, 0)
        self._splitter.setStretchFactor(1, 1)

        outer.addWidget(self._splitter)

        # Apply the default View/Edit mode now that the tray + sidebar exist
        # (setChecked is signal-blocked, then applied explicitly to avoid both a
        # missed apply when already unchecked and a double-apply when toggled).
        self._mode_btn.blockSignals(True)
        self._mode_btn.setChecked(self._edit_mode)
        self._mode_btn.blockSignals(False)
        self._on_mode_toggled(self._edit_mode)

        # Populate after the event loop starts
        QTimer.singleShot(0, self._populate_combo)

        # Auto-refresh on card changes
        self._hook()

    # ── Dropdown ──

    def _populate_combo(self, force_render: bool = False) -> None:
        """(Re)populate the top-level deck dropdown.

        Preserves the current selection and only re-renders when the selected
        deck actually changes (or nothing has been rendered yet), so reopening
        the embedded browser keeps the deck and scroll position. Pass
        *force_render* for deck-structure changes (a rename keeps the same deck
        id but still needs a re-render).
        """
        self._reload_search_history()
        if mw.col is not None:
            density = self.tray.load_density(mw.col)
            idx = self._density_combo.findData(density)
            if idx >= 0 and idx != self._density_combo.currentIndex():
                self._density_combo.blockSignals(True)
                self._density_combo.setCurrentIndex(idx)
                self._density_combo.blockSignals(False)
            self.tray.set_density(density, persist=False)
            self.tray.set_table_view(
                self.tray.load_table_view(mw.col), persist=False
            )
            self._update_view_icon()
        prev = self._combo.currentData()
        self._combo.blockSignals(True)
        self._combo.clear()
        # Deck id 0 = the synthetic whole-collection root.
        self._combo.addItem("All decks", userData=0)
        for deck_id, name in get_top_level_decks():
            self._combo.addItem(name, userData=deck_id)
        # Default to the first real deck on a fresh open — "All decks" is a
        # deliberate choice, not a surprise scan of the whole collection.
        target = 1 if self._combo.count() > 1 else 0
        if prev is not None:
            idx = self._combo.findData(prev)
            if idx >= 0:
                target = idx
        if self._combo.count() > 0:
            self._combo.setCurrentIndex(target)
        self._combo.blockSignals(False)

        if self._combo.count() > 0:
            new_data = self._combo.itemData(target)
            if force_render or new_data != prev or self.tray._tree_root is None:
                self._on_deck_changed(target)

    def _on_deck_changed(self, index: int) -> None:
        deck_id = self._combo.itemData(index)
        if deck_id is None:
            return
        node = find_deck_node(int(deck_id))
        if node is None:
            return
        deck_name = self._combo.itemText(index)

        # Rebuild the sidebar tree (re-applying any active name filter —
        # populate resets the tree to the saved expansion state). Under the
        # all-decks root the children are real top-level decks, so their
        # names must not be prefixed with the pseudo-deck's label.
        self._sidebar.populate(node, "" if int(deck_id) == 0 else deck_name)
        if self._search.text().strip():
            self._sidebar.filter(self._search.text())
        self._refresh_sidebar_searches()

        # Render all subdecks in a continuous scroll
        self.tray.set_deck_tree(node, deck_name)

    # ── Sidebar tree ──

    def _on_tree_deck_selected(self, deck_id: int, full_name: str) -> None:
        self.tray.scroll_to_deck(deck_id)

    def _on_visible_section(self, deck_id: int) -> None:
        self._sidebar.highlight_deck(deck_id)

    def _refresh_current_deck(self) -> None:
        """Re-render both the sidebar tree and the card tray for the current deck."""
        index = self._combo.currentIndex()
        if index < 0:
            return
        self._on_deck_changed(index)

    # ── Sidebar name filter ──

    def _on_search_changed(self, text: str) -> None:
        self._sidebar.filter(text)

    # ── Grid / table view ──

    def _on_view_toggled(self) -> None:
        self.tray.set_table_view(not self.tray.table_view)
        self._update_view_icon()

    def _update_view_icon(self) -> None:
        """The toggle shows the view a click switches to."""
        color = self.palette().windowText().color().name()
        table = bool(getattr(self, "tray", None)) and self.tray.table_view
        template = _SVG_GRID if table else _SVG_TABLE
        self._view_btn.setIcon(_svg_icon(template.format(color=color)))
        self._view_btn.setToolTip(
            "Switch to grid view" if table else "Switch to table view"
        )

    def _on_sidebar_drop(self, deck_id, cids: str) -> None:
        """Cards dragged from the grid and dropped on a sidebar deck row."""
        self.tray.move_units_to_deck(int(deck_id), cids)

    # ── View / Edit mode ──

    def _on_mode_toggled(self, checked: bool) -> None:
        self._edit_mode = checked
        self.tray.edit_mode = checked
        self._sidebar.edit_mode = checked
        self._update_mode_icon()

    def _update_mode_icon(self) -> None:
        color = self.palette().windowText().color().name()
        template = _SVG_EDIT if self._edit_mode else _SVG_VIEW
        self._mode_btn.setIcon(_svg_icon(template.format(color=color)))
        self._mode_btn.setToolTip("Edit mode" if self._edit_mode else "View mode")

    def cleanup(self) -> None:
        self._unhook()
        self.tray.cleanup()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._update_undo_actions()
        if self._needs_refresh_on_show:
            self._needs_refresh_on_show = False
            self._refresh_current_deck()

    def _update_refresh_icon(self) -> None:
        color = self.palette().windowText().color().name()
        self._refresh_btn.setIcon(_svg_icon(_SVG_REFRESH.format(color=color)))
