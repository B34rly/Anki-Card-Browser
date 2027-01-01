"""The sidebar tree widget.

SidebarTree owns the tree view, its look and its signals, and places the
sections in Anki's order. What a section's rows are and what they mean is the
section's business (decks.DeckSection, tags.TagSection, SearchSection); this
module routes clicks, expansion, the context menu, card drops and drags of
deck and tag rows to the one that owns the row.
"""
from __future__ import annotations

import re

from aqt import mw
from aqt.qt import (
    QApplication,
    QWidget,
    QVBoxLayout,
    QTreeWidget,
    QTreeWidgetItem,
    Qt,
    pyqtSignal,
    sip,
)

from ..core.name_filter import needle_of
from ..core.remembered_names import RememberedNames
from ..core.search import Join
from ..core.sidebar_searches import (
    CARD_STATES_ICON,
    FLAGS_ICON,
    NOTETYPE_ICON,
    SAVED_SEARCH_ICON,
    TODAY_ICON,
    any_flag_search,
    any_notetype_search,
    card_state_rows,
    flag_rows,
    notetype_rows,
    saved_search_rows,
    today_rows,
)
from .decks import DeckSection
from .drag_assist import DragAssist
from .searches import SearchSection
from .tags import TagSection

# Collection-config key for the titles of the sections left open.
_OPEN_SECTIONS_KEY = "cardBrowser_sidebar_sections"

# The tray's card drags carry their lead cids as comma-separated text.
_DRAG_CIDS_RE = re.compile(r"^\d+(,\d+)*$")


class _DropTreeWidget(QTreeWidget):
    """QTreeWidget that accepts the tray's in-app card drags and drags of its
    own deck and tag rows.

    The grid's HTML5 drags re-enter Qt as native drags whose text/plain
    payload is the lead cid list, so the sidebar is a natural drop target
    for cross-tree moves. External drags (files, text from other apps) have
    no in-app source widget and are refused outright.

    A row drag never moves the row itself: the drop starts an operation on
    the collection, and the tree is rebuilt from the result.
    """

    def __init__(self, owner: "SidebarTree"):
        super().__init__()
        self._owner = owner
        self._drag_source: QTreeWidgetItem | None = None
        self._drag_assist = DragAssist(self, self._takes_dragged_row)
        self.setAcceptDrops(True)

    def startDrag(self, supported_actions):
        # Remembered for the length of the drag: the current row can change
        # while it is under way (the deck highlight follows the tray).
        self._drag_source = next(iter(self.selectedItems()), None)
        try:
            super().startDrag(supported_actions)
        finally:
            self._drag_source = None
            self._drag_assist.stop()

    def _dragged_row(self, evt) -> QTreeWidgetItem | None:
        """The row of this tree being dragged, or None for any other drag."""
        if not self._owner.edit_mode or evt.source() is not self:
            return None
        return self._live_drag_source()

    def _live_drag_source(self) -> QTreeWidgetItem | None:
        """The row the drag started on, while it is still a row of the tree.

        The rows can be rebuilt while a drag is under way (an operation
        finishing); the dragged row is then freed or out of the tree.
        """
        row = self._drag_source
        if row is None or sip.isdeleted(row) or row.treeWidget() is not self:
            return None
        return row

    def _takes_dragged_row(self, item: QTreeWidgetItem) -> bool:
        """True if the row being dragged could be dropped on *item*."""
        row = self._live_drag_source()
        return row is not None and self._owner.row_drop_section(row, item) is not None

    def _drag_cids(self, evt) -> str | None:
        """The dragged cid list, or None when this drop must be refused."""
        if not self._owner.edit_mode:
            return None
        if evt.source() is None:  # not an in-app drag
            return None
        md = evt.mimeData()
        if md is None or not md.hasText():
            return None
        text = md.text().strip()
        return text if _DRAG_CIDS_RE.match(text) else None

    def dragEnterEvent(self, evt):
        if self._drag_cids(evt) or self._dragged_row(evt) is not None:
            evt.acceptProposedAction()
        else:
            evt.ignore()

    def dragLeaveEvent(self, evt):
        self._drag_assist.stop()
        super().dragLeaveEvent(evt)

    def dragMoveEvent(self, evt):
        item = self.itemAt(evt.position().toPoint())
        row = self._dragged_row(evt)
        if row is not None:
            self._drag_assist.moved(evt.position().toPoint())
            # The dragged row is the selected one, so the row under the
            # cursor is not made current here as it is for a card drag.
            if self._owner.row_drop_section(row, item) is not None:
                evt.acceptProposedAction()
            else:
                evt.ignore()
            return
        if self._owner.deck_id_of(item) is None or not self._drag_cids(evt):
            evt.ignore()
            return
        self.setCurrentItem(item)  # highlight the deck under the cursor
        evt.acceptProposedAction()

    def dropEvent(self, evt):
        row = self._dragged_row(evt)
        if row is not None:
            target = self.itemAt(evt.position().toPoint())
            section = self._owner.row_drop_section(row, target)
            if section is None:
                evt.ignore()
                return
            # Accepted as a copy: Qt removes the dragged row itself after a
            # move, and the row must stay until the tree is rebuilt.
            evt.setDropAction(Qt.DropAction.CopyAction)
            evt.accept()
            section.drop(row, target)
            return
        cids = self._drag_cids(evt)
        deck_id = self._owner.deck_id_of(self.itemAt(evt.position().toPoint()))
        if not cids or deck_id is None:
            evt.ignore()
            return
        evt.acceptProposedAction()
        self._owner.cards_dropped.emit(deck_id, cids)


def _join_asked_for(modifiers) -> tuple[Join, bool]:
    """Anki's meaning of the modifier keys held during a click."""
    ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
    shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
    negate = bool(modifiers & Qt.KeyboardModifier.AltModifier)
    if ctrl and shift:
        return Join.SAME_KIND, negate
    if ctrl:
        return Join.AND, negate
    if shift:
        return Join.OR, negate
    return Join.REPLACE, negate


class SidebarTree(QWidget):
    """The sidebar tree: Anki's sections, with the subdecks under Decks.

    Emits `deck_selected` when a deck is clicked and `search_requested` when
    a row that stands for a search is. A click with a modifier key held asks
    for the row's search to be joined to the current one, as in Anki: Ctrl
    narrows (AND), Shift widens (OR), Ctrl+Shift replaces the terms of the
    same kind, and Alt negates the row's search in any of these. Held over a
    deck row, a modifier makes the click a search for that deck instead of a
    jump to it.
    """

    # Emits (deck_id, full_deck_name) when the user clicks a deck
    # Use 'object' for deck_id — Anki IDs are 64-bit and overflow C++ int
    deck_selected = pyqtSignal(object, str)

    # Emits (search, join, negate) for a clicked row (a tag, a flag, …): its
    # Anki search string, the core.search.Join the modifier keys ask for, and
    # whether they ask for the search to be negated
    search_requested = pyqtSignal(str, object, bool)

    # Emits a short message for the user when an operation started from the
    # tree (a tag renamed, a deck moved, …) has finished
    notice = pyqtSignal(str)

    # Emits when a subdeck is created via the context menu
    subdeck_created = pyqtSignal()

    # Emits (deck_id, "cid,cid,…") when cards from the grid are dropped on
    # a deck row (deck_id as object — Anki ids overflow C++ int)
    cards_dropped = pyqtSignal(object, str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._edit_mode: bool = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._tree = _DropTreeWidget(self)
        self._tree.setHeaderHidden(True)
        self._tree.setStyleSheet("""
            QTreeWidget {
                border: none;
                background: palette(base);
                font-size: 13px;
                outline: none;
            }
            QTreeWidget::item {
                padding: 4px 2px;
            }
            QTreeWidget::item:hover {
                background: palette(midlight);
            }
            QTreeWidget::item:selected {
                background: palette(highlight);
                color: palette(highlighted-text);
            }
        """)
        layout.addWidget(self._tree)

        # Sections in Anki's order. They exist before the tree's signals are
        # connected: the handlers route to them.
        self._saved_searches: dict[str, str] = {}
        saved = SearchSection(
            self._tree, "Saved Searches", SAVED_SEARCH_ICON,
            lambda _col: saved_search_rows(self._saved_searches),
        )
        today = SearchSection(self._tree, "Today", TODAY_ICON, today_rows)
        flags = SearchSection(
            self._tree, "Flags", FLAGS_ICON, flag_rows, any_flag_search
        )
        states = SearchSection(
            self._tree, "Card State", CARD_STATES_ICON, card_state_rows
        )
        self._decks = DeckSection(self._tree, self.notice.emit)
        notetypes = SearchSection(
            self._tree, "Note Types", NOTETYPE_ICON, notetype_rows, any_notetype_search
        )
        self._tags = TagSection(self._tree, self.notice.emit)
        self._search_sections = [saved, today, flags, states, notetypes, self._tags]

        self._tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(self._on_context_menu)
        self._tree.itemClicked.connect(self._on_item_clicked)
        self._tree.itemExpanded.connect(
            lambda item: self._on_expand_changed(item, expanded=True)
        )
        self._tree.itemCollapsed.connect(
            lambda item: self._on_expand_changed(item, expanded=False)
        )

        # The sections the user left open; a new profile starts with Decks.
        self._filtering = False
        self._open_sections = RememberedNames(
            lambda: mw.col, _OPEN_SECTIONS_KEY, default=["Decks"]
        )
        top = self._tree.invisibleRootItem()
        for i in range(top.childCount()):
            section = top.child(i)
            section.setExpanded(section.text(0) in self._open_sections)

    @property
    def edit_mode(self) -> bool:
        return self._edit_mode

    @edit_mode.setter
    def edit_mode(self, value: bool) -> None:
        self._edit_mode = value
        self._tree.setDragEnabled(value)  # rows move only in edit mode

    # ── Decks section ──

    def populate(self, root_node, parent_path: str = "") -> None:
        """Rebuild the deck rows from an Anki DeckTreeNode; other sections stay."""
        self._decks.populate(root_node, parent_path)

    def filter(self, text: str) -> None:
        """Show only the rows, of every section, that *text* lets through
        (core/name_filter.py has the rule); empty text ends the filter and
        puts the tree back as the user had it."""
        needle = needle_of(text)
        self._filtering = bool(needle)
        for section in (self._decks, *self._search_sections):
            section.filter(needle)

    def deck_id_of(self, item: QTreeWidgetItem | None) -> int | None:
        """The deck *item* stands for; None if it is no deck row."""
        return self._decks.deck_id(item)

    def highlight_deck(self, deck_id: int) -> None:
        """Select the tree item for *deck_id* without emitting signals.

        The highlight follows the tray only while no other section's row is
        selected: a clicked tag stays selected and in view, instead of the
        tree jumping back to a deck row each time the tray scrolls.
        """
        if any(self.deck_id_of(row) is None for row in self._tree.selectedItems()):
            return
        item = self._decks.row_for(deck_id)
        if item is None:
            return
        self._tree.blockSignals(True)
        self._tree.setCurrentItem(item)
        self._tree.scrollToItem(item)
        self._tree.blockSignals(False)

    # ── Search sections ──

    def refresh_tags(self) -> None:
        """The collection's tags may have changed: rebuild the Tags section."""
        self._tags.refresh()

    def refresh_searches(self, saved_searches: dict[str, str]) -> None:
        """Rebuild the sections of search rows other than Tags.

        *saved_searches* is the current {name: query} store; the other
        sections read the collection (flag names, note types) themselves.
        """
        self._saved_searches = dict(saved_searches)
        for section in self._search_sections:
            if section is not self._tags:
                section.refresh()

    # ── Routing ──

    def _on_expand_changed(self, item: QTreeWidgetItem, expanded: bool) -> None:
        # A section row opened or closed by the user is remembered; what is
        # done to the filtered view is not.
        if item.parent() is None and not self._filtering:
            if expanded:
                self._open_sections.add(item.text(0))
            else:
                self._open_sections.discard(item.text(0))
        if not any(s.expansion_changed(item, expanded) for s in self._search_sections):
            self._decks.expansion_changed(item, expanded)

    def _on_item_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        join, negate = _join_asked_for(QApplication.keyboardModifiers())
        deck_id = self.deck_id_of(item)
        if deck_id is not None and join is Join.REPLACE and not negate:
            self.deck_selected.emit(deck_id, self._decks.full_name(item))
            return
        for section in (self._decks, *self._search_sections):
            if search := section.search_for(item):
                self.search_requested.emit(search, join, negate)
                return

    def _on_context_menu(self, pos) -> None:
        if not self._edit_mode:
            return
        item = self._tree.itemAt(pos)
        if item is None:
            return
        global_pos = self._tree.viewport().mapToGlobal(pos)
        if self.deck_id_of(item) is None:
            self._tags.run_menu(item, self, global_pos)
        elif self._decks.run_menu(item, self, global_pos):
            # The viewer rebuilds the deck rows on this signal, which frees
            # *item*: nothing may touch it from here on.
            self.subdeck_created.emit()

    def row_drop_section(self, row: QTreeWidgetItem, target: QTreeWidgetItem | None):
        """The section that takes a drop of its *row* on *target*, or None."""
        for section in (self._decks, self._tags):
            if section.can_drop(row, target):
                return section
        return None
