"""CardTray — the widget that shows the deck tree as a card grid.

The class is deliberately thin: it owns the widget/webview, the state shared
by its mixins, the op-driven refresh pipeline, and the bridge dispatch that
routes JS pycmd messages to them. The mixins each hold one concern:

    render.RenderMixin                  builds and pushes page content
    refresh.RefreshMixin                applies targeted updates
    view_prefs.ViewPrefsMixin           persisted collapse / table / density
    detail_overlay.DetailOverlayMixin   the detail overlay and inline editor
    deck_commands.DeckCommandsMixin     deck header buttons and "+" menu
    card_commands.CardCommandsMixin     card menu, multiselect bar, drag-drop

HTML construction lives in builder.py / details.py; collection mutations in
actions.py; external-change snapshots in sync.py.

State contract (owned here, used by both mixins):
    _web              TrayWebView
    _builder          PageBuilder (display mode + per-render group maps)
    _sheets           PageSheets (notetype stylesheets the page holds)
    _filters          FilterState (from the viewer toolbar)
    _search_fallback  the search to return to if Anki rejects the current one
    _tracker          ChangeTracker (membership snapshot, mod watermark, and
                      the cards our own ops named as changed)
    _collapsed_decks  persisted collapsed deck ids
    _tree_root/_tree_name   the rendered DeckTreeNode + display name
    _scroll_anchor    (deck id, px depth) restored after full renders
    _eager            last full render's search-mode decision
    _deferred         last full render left section bodies to mount on approach
    _mounted          deck ids whose own cards a deferred page holds
    _edit_mode        view/edit toggle
    _open_detail      ("card"|"note", unit id) while the overlay shows one
    _op_toast         the toast of an op whose hook has not finished yet
    _table_view       flat triage table instead of the grid
    _density          grid density (compact / comfortable / spacious)
"""
from __future__ import annotations

import json
from dataclasses import replace

from anki.cards import CardId
from aqt import gui_hooks, mw
from aqt.qt import (
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
    pyqtSignal,
)
from aqt.webview import AnkiWebViewKind

from ..core.search import InvalidSearch, check_search
from . import actions
from .builder import PageBuilder
from .card_commands import CardCommandsMixin
from .deck_commands import DeckCommandsMixin
from .detail_overlay import DetailOverlayMixin
from .filters import FilterState
from .page_sheets import PageSheets
from .render import RenderMixin
from .refresh import RefreshMixin
from .sync import ChangeTracker
from .view_prefs import ViewPrefsMixin
from .webview import TrayWebView


class CardTray(
    QWidget, RenderMixin, RefreshMixin, ViewPrefsMixin, DetailOverlayMixin,
    DeckCommandsMixin, CardCommandsMixin,
):
    """Displays cards in a single AnkiWebView with hover, expand, and menu."""

    # Emits deck_id of the section currently visible at the top of the scroll
    visible_section_changed = pyqtSignal(object)

    # Emits when a new subdeck is created (so the viewer can refresh the tree)
    subdeck_created = pyqtSignal()

    # The current deck's tag set may have changed (deck switch, note op).
    # Carries no list: listeners call deck_tags() when they show one.
    tags_changed = pyqtSignal()

    # Emits sorted list of flag ints for the current deck
    flags_updated = pyqtSignal(list)

    # Emits a tag name when a card's tag pill is clicked (viewer sets the
    # toolbar's tag filter — the combo lives on the Qt side)
    tag_filter_requested = pyqtSignal(str)

    # Emits sorted [(mid, name)] notetype pairs for the current deck
    notetypes_updated = pyqtSignal(list)

    # A table column header was clicked — the Qt toolbar owns sort state
    sort_requested = pyqtSignal(str)

    # Emits (visible, total, filters_active) card counts after each render,
    # so the toolbar can show a match count right next to the search box
    match_count_updated = pyqtSignal(int, int, bool)

    # Anki rejected the search text; carries its message. The search that
    # was showing stays in force
    search_failed = pyqtSignal(str)

    # The page asked for the toolbar's search box (Ctrl+F or / in the grid)
    search_focus_requested = pyqtSignal()

    # The page asked for a filtered deck from the current search (Ctrl+G;
    # True with Alt held: as the deck's second filter)
    filtered_deck_requested = pyqtSignal(bool)

    # The page's empty-state "Clear all filters" button was clicked
    clear_filters_requested = pyqtSignal()

    def __init__(
        self, title: str = "", parent=None, display_mode: str = "cards",
        edit_target: str = "browser",
    ):
        super().__init__(parent)

        self._sheets = PageSheets()
        self._builder = PageBuilder(display_mode, self._sheets.needed)
        # Where the Edit affordances go: Anki's Browser, or the inline field
        # editor in the detail overlay (config `edit_target`).
        self._edit_target = edit_target
        self._filters = FilterState()
        self._search_fallback: str = ""
        self._tracker = ChangeTracker()
        self._edit_mode: bool = False
        self._density: str = "comfortable"
        self._deferred: bool = False
        self._mounted: set[int] = set()
        self._table_view: bool = False
        self._collapsed_decks: set[int] = set()
        self._open_detail: tuple[str, int] | None = None
        self._op_toast: str | None = None
        self._eager: bool = False
        self._tree_root = None
        self._tree_name: str = ""
        # Scroll anchor (top-visible section deck id, px scrolled into it)
        # restored after a full re-render; None resets it on a deck switch.
        self._scroll_anchor: tuple[int, int] | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._header = QLabel(title)
        self._header.setStyleSheet(
            "font-size: 14px; font-weight: 600; padding: 8px 12px;"
        )
        layout.addWidget(self._header, 0)

        self._web = TrayWebView(parent=self, kind=AnkiWebViewKind.DEFAULT)
        self._web.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self._web.set_bridge_command(self._on_bridge_cmd, self)
        layout.addWidget(self._web, 1)

        # One refresh pipeline for every collection change: our own mutations
        # run through CollectionOp, so they fire this hook just like edits
        # from Anki's Browser, Add Cards, undo, or other add-ons.
        self._needs_refresh_on_show = False
        gui_hooks.operation_did_execute.append(self._on_operation_did_execute)

    # ── Simple properties ──

    @property
    def title(self) -> str:
        return self._header.text()

    @title.setter
    def title(self, value: str):
        self._header.setText(value)

    @property
    def display_mode(self) -> str:
        return self._builder.display_mode

    @display_mode.setter
    def display_mode(self, value: str) -> None:
        self._builder.display_mode = value

    @property
    def has_filters(self) -> bool:
        """True when any content/tag/state/criteria filter is active."""
        return self._filters.active

    @property
    def edit_mode(self) -> bool:
        return self._edit_mode

    @edit_mode.setter
    def edit_mode(self, value: bool) -> None:
        self._edit_mode = value
        self._sync_page(f"setEditMode({'true' if value else 'false'})")

    def _sync_page(self, js: str) -> None:
        """Apply a view-state change to the rendered page, if there is one.

        Until the first render the webview holds a blank document without the
        tray's script, and AnkiWebView queues evals only while a load is
        pending, so an eval sent then would run there and throw. Nothing is
        lost by skipping it: _render_page bakes the state into the page.
        """
        if self._tree_root is not None:
            self._web.eval(js)

    def set_filters(
        self,
        search_text: str = "",
        active_chips: set[str] | None = None,
        tag_filter: str = "",
        sort_key: str = "deck",
        sort_reverse: bool = False,
        criteria: dict | None = None,
    ) -> None:
        """Update filter/sort state and re-render if a deck tree is loaded.

        *search_text* is Anki search syntax. If Anki rejects it, search_failed
        carries its message and the previous search stays, together with
        whatever else changed; when nothing else did, the page is left alone.
        """
        previous = self._filters
        filters = FilterState(
            search_text=search_text,
            active_chips=active_chips or set(),
            tag_filter=tag_filter,
            sort_key=sort_key,
            sort_reverse=sort_reverse,
            criteria=criteria or {},
        )
        if mw.col is not None:
            try:
                check_search(mw.col, search_text)
            except InvalidSearch as err:
                self.search_failed.emit(str(err))
                filters = replace(filters, search_text=previous.search_text)
                if filters == previous:
                    return
        self._filters = filters
        if filters.search_text != previous.search_text:
            self._search_fallback = previous.search_text
        if self._tree_root is not None:
            self._render_deck_tree(emit_tags=False)

    def cleanup(self) -> None:
        try:
            gui_hooks.operation_did_execute.remove(self._on_operation_did_execute)
        except ValueError:
            pass
        self._web.cleanup()

    # ── The op-driven refresh pipeline ──

    def _on_operation_did_execute(self, changes, initiator) -> None:
        """React to any collection op — ours or external — with the minimal
        refresh. Structural (deck/notetype) changes are left to the viewer,
        which rebuilds the whole browser including the deck dropdown."""
        if changes.deck or changes.notetype:
            # The viewer's handler runs after this one, and its render is
            # the one that takes the op's toast along.
            return
        try:
            self._refresh_after_op(changes)
        finally:
            # A toast no render took along is on the page that stayed.
            self._op_toast = None

    def _refresh_after_op(self, changes) -> None:
        col = mw.col
        if col is None or self._tree_root is None:
            return
        if not (changes.card or changes.note or changes.study_queues):
            return
        if not self.isVisible():
            self._needs_refresh_on_show = True
            return
        if self._table_view:
            # Table rows aren't card frames, so the DOM a targeted patch
            # would address does not exist. A full render is cheap here
            # (metadata-only rows), so just converge, but still keep the
            # overlay and the filter dropdowns in step, exactly as the
            # targeted path does below.
            od = self._open_detail  # the full render clears this
            self.refresh_tree()
            if od is not None:
                kind, oid = od
                if kind == "note":
                    self._push_note_detail(col, oid)
                else:
                    self._push_card_detail(col, oid)
            self._emit_filter_options(col, bool(changes.note), bool(changes.card))
            return
        try:
            structural = self.sync_external_changes(col)
            if structural != "full" and (changes.card or changes.note):
                self._refresh_modified(
                    col, notes=bool(changes.note),
                    structural_handled=structural == "spot",
                )
            # A full render resets the overlay (and clears _open_detail);
            # targeted paths re-push it so it can't go stale — and if its
            # unit was deleted, the failed push closes it.
            self._refresh_open_detail(col)
            # Tags live on notes, flags on cards — keep the toolbar's filter
            # dropdowns in step with whichever this op touched.
            self._emit_filter_options(
                col, bool(changes.note), bool(changes.card)
            )
        except Exception:
            # Never leave a stale view (or break the hook chain) because a
            # targeted refresh hit an edge case — converge with a full render,
            # still refreshing the filter dropdowns the render skips.
            self.refresh_tree()
            try:
                self._emit_filter_options(
                    col, bool(changes.note), bool(changes.card)
                )
            except Exception:
                pass

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._needs_refresh_on_show:
            self._needs_refresh_on_show = False
            self.refresh_tree()

    def show_toast(self, msg: str) -> None:
        """Transient in-page feedback (bottom-center pill, auto-hides)."""
        self._web.eval(f"showToast({json.dumps(msg)})")

    def show_op_toast(self, msg: str) -> None:
        """Feedback for an op, from its success callback.

        Anki fires the op hook right after that callback, and the refresh
        answering the op may replace the page this toast goes to. The
        message is therefore kept until the hook has been answered, and a
        page rendered before then starts with it (_render_page).
        """
        self._op_toast = msg
        self.show_toast(msg)

    def show_shortcuts(self) -> None:
        """Open the in-page keyboard cheat-sheet (toolbar ? button)."""
        self._web.eval("toggleKbHelp(true)")

    # ── Bridge dispatch (pycmd messages from the page JS) ──

    def _on_bridge_cmd(self, cmd: str) -> None:
        col = mw.col
        if col is None or ":" not in cmd:
            return
        action, payload = cmd.split(":", 1)

        handler = self._BRIDGE.get(action)
        if handler is not None:
            handler(self, col, payload)
            return
        # Per-card / per-group actions all operate on a comma-separated cid
        # list; flags arrive as flag_0 … flag_7.
        if action in actions.CARD_ACTIONS or action.startswith("flag_"):
            cids = [CardId(int(c)) for c in payload.split(",") if c]
            if cids:
                self._on_card_action(col, action, cids)

    def _on_scroll(self, col, payload: str) -> None:
        # payload is "<deck_id>:<depth>"; deck_id 0 means a raw pixel offset.
        try:
            did_s, depth_s = payload.split(":")
            self._scroll_anchor = (int(did_s), int(depth_s))
        except ValueError:
            pass

    def _on_visible_section(self, col, payload: str) -> None:
        self.visible_section_changed.emit(int(payload))

    def _on_filter_tag(self, col, payload: str) -> None:
        self.tag_filter_requested.emit(payload)

    def _on_focus_search(self, col, payload: str) -> None:
        self.search_focus_requested.emit()

    def _on_filtered_deck(self, col, payload: str) -> None:
        self.filtered_deck_requested.emit(payload == "2")

    def _on_clear_filters(self, col, payload: str) -> None:
        self.clear_filters_requested.emit()

    def _on_sort(self, col, payload: str) -> None:
        self.sort_requested.emit(payload)

    # Dispatch table: bridge action → handler(self, col, payload). Card/flag
    # actions are matched separately in _on_bridge_cmd (open-ended names).
    _BRIDGE = {
        "scroll": _on_scroll,
        "visible_section": _on_visible_section,
        "filter_tag": _on_filter_tag,
        "focus_search": _on_focus_search,
        "filtered_deck": _on_filtered_deck,
        "clear_filters": _on_clear_filters,
        "set_collapsed": ViewPrefsMixin._on_set_collapsed,
        "sort": _on_sort,
        "mount_section": RenderMixin._on_mount_section,
        "reveal_card": RenderMixin._on_reveal_card,
        "lazy_load": RenderMixin._on_lazy_load,
        "lazy_load_note_cards": RenderMixin._on_lazy_load_note_cards,
        "preview_card": RenderMixin._on_preview_card,
        "card_detail": DetailOverlayMixin._on_card_detail,
        "note_detail": DetailOverlayMixin._on_note_detail,
        "detail_closed": DetailOverlayMixin._on_detail_closed,
        "save_note": DetailOverlayMixin._on_save_note,
        "review_due_deck": DeckCommandsMixin._on_review_due_deck,
        "force_review_deck": DeckCommandsMixin._on_force_review_deck,
        "add_card": DeckCommandsMixin._on_add_card,
        "edit_card": DetailOverlayMixin._on_edit_card,
        "add_subdeck": DeckCommandsMixin._on_add_subdeck,
        "add_sibling_subdeck": DeckCommandsMixin._on_add_sibling_subdeck,
        "rename_deck": DeckCommandsMixin._on_rename_deck,
        "delete_deck": DeckCommandsMixin._on_delete_deck,
        "export_deck": DeckCommandsMixin._on_export_deck,
        "move_cards": CardCommandsMixin._on_move_cards,
        "delete_card": CardCommandsMixin._on_delete_card,
        "bulk": CardCommandsMixin._on_bulk_action,
        "select_notes": CardCommandsMixin._on_select_notes,
    }
