"""The Decks section of the sidebar tree: the subdecks of the deck on show.

Owns the "Decks" row and the deck rows below it: building them from Anki's
deck tree, their collapse state (persisted per collection), the name filter,
the deck context menu and moving a deck by dropping its row on another.
"""
from __future__ import annotations

from aqt import mw
from aqt.qt import QMenu, QTreeWidget, QTreeWidgetItem, QWidget, Qt

from ..core.sidebar_searches import deck_search
from .rows import not_draggable
from ..decks.ops import (
    confirm_delete_deck,
    open_add_cards,
    open_export_deck,
    prompt_new_subdeck,
    prompt_rename_deck,
    reparent_deck,
)

# Collection-config key for the sidebar's collapsed deck ids. Deliberately
# separate from the tray's cardBrowser_collapsed_decks — the two views are
# collapsed independently (a deck folded in the sidebar may stay open in the
# grid and vice versa).
_SIDEBAR_COLLAPSE_KEY = "cardBrowser_sidebar_collapsed"

_DECK_ID_ROLE = Qt.ItemDataRole.UserRole
_FULL_NAME_ROLE = Qt.ItemDataRole.UserRole + 1


class DeckSection:
    """Owns the "Decks" row of *tree* and everything below it."""

    def __init__(self, tree: QTreeWidget, notify):
        self._tree = tree
        self._notify = notify
        # The deck whose subdecks are listed: what the "Decks" row stands for
        # as a place to drop a deck. 0 is the whole collection.
        self._shown_deck_id = 0
        # Filtered decks among the rows: Anki gives those no subdecks.
        self._filtered_decks: set[int] = set()
        self._collapsed: set[int] = set()
        # True while a name filter is active — its match-expansion is a view
        # aid, not a state change (mirrors the tray's force-expand on search).
        # Code-driven expansion (populate / filter clear) blocks the tree's
        # signals instead.
        self._filtered: bool = False
        self._root = QTreeWidgetItem(tree, ["Decks"])
        self._root.setFlags(self._root.flags() & ~Qt.ItemFlag.ItemIsSelectable)
        not_draggable(self._root)
        self._root.setExpanded(True)

    def populate(self, root_node, parent_path: str = "") -> None:
        """Build the rows from an Anki DeckTreeNode (the selected top-level deck).

        Expansion state is restored from the persisted set — decks default to
        expanded; only ones the user collapsed stay collapsed across
        repopulates and restarts.
        """
        self._shown_deck_id = int(root_node.deck_id)
        self._collapsed = self._load_collapsed()
        self._filtered = False  # rebuilt rows start unfiltered
        self._tree.blockSignals(True)
        try:
            self._root.takeChildren()
            self._filtered_decks.clear()
            self._add_children(root_node, parent_path, self._root)
            self._apply_saved_expansion(self._root)
        finally:
            self._tree.blockSignals(False)

    def deck_id(self, item: QTreeWidgetItem | None) -> int | None:
        """The deck *item* stands for; None if it is not a deck row."""
        deck_id = item.data(0, _DECK_ID_ROLE) if item is not None else None
        return None if deck_id is None else int(deck_id)

    def full_name(self, item: QTreeWidgetItem) -> str:
        return item.data(0, _FULL_NAME_ROLE)

    def search_for(self, item: QTreeWidgetItem) -> str | None:
        """The Anki search for the deck *item* stands for; None if it is none."""
        col = getattr(mw, "col", None)
        if col is None or self.deck_id(item) is None:
            return None
        return deck_search(col, self.full_name(item))

    def row_for(
        self, deck_id: int, root: QTreeWidgetItem | None = None
    ) -> QTreeWidgetItem | None:
        if root is None:
            root = self._root
        for i in range(root.childCount()):
            child = root.child(i)
            if child.data(0, _DECK_ID_ROLE) == deck_id:
                return child
            found = self.row_for(deck_id, child)
            if found is not None:
                return found
        return None

    # ── Persisted collapse state ──

    def _load_collapsed(self) -> set[int]:
        """Read the saved sidebar-collapsed deck ids from the collection config."""
        col = getattr(mw, "col", None)
        if col is None:
            return set(self._collapsed)
        try:
            saved = col.get_config(_SIDEBAR_COLLAPSE_KEY, [])
            if isinstance(saved, list):
                return {int(d) for d in saved}
        except Exception:
            pass
        return set()

    def _save_collapsed(self) -> None:
        """Persist the current sidebar-collapsed deck ids."""
        col = getattr(mw, "col", None)
        if col is None:
            return
        try:
            col.set_config(_SIDEBAR_COLLAPSE_KEY, sorted(self._collapsed))
        except Exception:
            pass

    def _apply_saved_expansion(self, item: QTreeWidgetItem) -> None:
        """Expand every item except those in the persisted collapsed set."""
        for i in range(item.childCount()):
            child = item.child(i)
            if child is None:
                continue
            deck_id = child.data(0, _DECK_ID_ROLE)
            child.setExpanded(int(deck_id) not in self._collapsed)
            self._apply_saved_expansion(child)

    def expansion_changed(self, item: QTreeWidgetItem, expanded: bool) -> None:
        """A row was expanded/collapsed — persist genuine user changes to decks.

        Programmatic changes never get here: populate/filter-clear block the
        tree's signals while they mutate it. An active name filter sets
        _filtered instead — its match-expansion (and any clicks on that
        ephemeral view) is temporary by design.
        """
        deck_id = self.deck_id(item)
        if deck_id is None or self._filtered:
            return
        if expanded:
            self._collapsed.discard(deck_id)
        else:
            self._collapsed.add(deck_id)
        self._save_collapsed()

    def _add_children(self, node, parent_path: str, parent_item: QTreeWidgetItem) -> None:
        for child in node.children:
            full_name = f"{parent_path}::{child.name}" if parent_path else child.name
            item = QTreeWidgetItem(parent_item, [child.name])
            item.setData(0, _DECK_ID_ROLE, child.deck_id)
            item.setData(0, _FULL_NAME_ROLE, full_name)
            if child.filtered:
                self._filtered_decks.add(int(child.deck_id))
            self._add_children(child, full_name, item)

    # ── Context menu ──

    def run_menu(self, item: QTreeWidgetItem, parent: QWidget, global_pos) -> bool:
        """Show the deck menu for *item*; True if the collection changed."""
        deck_id = self.deck_id(item)
        if deck_id is None:
            return False
        full_name = self.full_name(item)

        menu = QMenu(parent)
        add_card_action = menu.addAction("Add card\u2026")
        add_child_action = menu.addAction("Add child subdeck\u2026")
        # Sibling only makes sense for non-root decks (name contains "::")
        add_sibling_action = None
        if "::" in full_name:
            add_sibling_action = menu.addAction("Add sibling subdeck\u2026")
        menu.addSeparator()
        rename_action = menu.addAction("Rename deck\u2026")
        export_action = menu.addAction("Export deck\u2026")
        delete_action = menu.addAction("Delete deck\u2026")
        chosen = menu.exec(global_pos)

        if chosen == add_card_action:
            open_add_cards(deck_id)
        elif chosen == export_action:
            open_export_deck(deck_id)
        elif chosen == add_child_action:
            return prompt_new_subdeck(parent, full_name)
        elif add_sibling_action and chosen == add_sibling_action:
            parent_name = "::".join(full_name.split("::")[:-1])
            return prompt_new_subdeck(parent, parent_name, title="New Sibling Subdeck")
        elif chosen == rename_action:
            return prompt_rename_deck(parent, deck_id)
        elif chosen == delete_action:
            return confirm_delete_deck(parent, deck_id)
        return False

    # ── Moving a deck by dragging its row ──

    def can_drop(self, source: QTreeWidgetItem, target: QTreeWidgetItem | None) -> bool:
        """True when *source* is a deck row that may be moved under *target*:
        another deck row that is no filtered deck, or the "Decks" row for the
        deck on show itself."""
        if self.deck_id(source) is None or target is None:
            return False
        if target is not self._root:
            onto = self.deck_id(target)
            if onto is None or onto in self._filtered_decks:
                return False
        if source.parent() is target:
            return False  # already there
        ancestor = target
        while ancestor is not None:  # not onto itself or into its own subtree
            if ancestor is source:
                return False
            ancestor = ancestor.parent()
        return True

    def drop(self, source: QTreeWidgetItem, target: QTreeWidgetItem) -> None:
        new_parent = (
            self._shown_deck_id if target is self._root else self.deck_id(target)
        )
        reparent_deck(self._tree, self.deck_id(source), new_parent, self._notify)

    # ── Name filter ──

    def filter(self, text: str) -> None:
        """Show only deck rows whose name (or descendants) match *text*.

        Matching branches are expanded so hits are visible, but only for the
        duration of the filter — clearing it restores the saved expansion
        state, not expand-all.
        """
        needle = text.strip().lower()
        if not needle:
            self._filtered = False
            self._set_all_visible(self._root, True)
            self._tree.blockSignals(True)
            try:
                self._apply_saved_expansion(self._root)
            finally:
                self._tree.blockSignals(False)
            return
        self._filtered = True
        self._filter_item(self._root, needle)

    def _filter_item(self, item: QTreeWidgetItem, needle: str) -> bool:
        """Recursively filter. Returns True if this item or any child matches."""
        match = False
        for i in range(item.childCount()):
            child = item.child(i)
            if child is None:
                continue
            child_match = self._filter_item(child, needle)
            name = (child.text(0) or "").lower()
            full = (child.data(0, _FULL_NAME_ROLE) or "").lower()
            if needle in name or needle in full:
                child_match = True
            child.setHidden(not child_match)
            if child_match:
                child.setExpanded(True)
                match = True
        return match

    @staticmethod
    def _set_all_visible(item: QTreeWidgetItem, visible: bool) -> None:
        for i in range(item.childCount()):
            child = item.child(i)
            if child is None:
                continue
            child.setHidden(not visible)
            DeckSection._set_all_visible(child, visible)
