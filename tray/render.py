"""Full-page rendering and section/count updates for CardTray.

RenderMixin is one half of CardTray's implementation (the other is
refresh.RefreshMixin). It builds and pushes page content: full renders,
single-section rebuilds, header counts, the widget title, and lazy-load
fills. State it relies on (owned by CardTray, documented in tray.py):
_web, _builder, _sheets, _filters, _tracker, _collapsed_decks, _tree_root,
_tree_name, _scroll_anchor, _eager, _deferred, _mounted, _edit_mode,
_open_detail, _search_fallback.
"""
from __future__ import annotations

import json
from dataclasses import replace

from anki.cards import CardId
from anki.decks import DeckId
from aqt import mw

from ..core.card_data import (
    get_cards_metadata,
    get_flags_for_cards,
    get_notetypes_for_cards,
    get_subtree_cids,
    get_tags_for_decks,
    notetype_names,
)
from ..core.search import InvalidSearch, highlight_patterns
from ..rendering import (
    build_card_table,
    build_empty_deck_state,
    build_empty_state,
    build_selection_bar,
    card_answer_html,
    icon,
    render_normal_card,
)
from . import builder as builder_mod
from .assets import tray_css, tray_js
from .builder import RenderContext
from .filters import compute_allowed, order_cids
from .theme import get_state_colors


class RenderMixin:
    # ── Full render ──

    def set_deck_tree(self, root_node, root_name: str) -> None:
        """Render all subdecks as collapsible sections in one webview."""
        # Reset scroll only when switching to a different top-level deck; a
        # refresh of the same deck keeps the user's position.
        new_root = (
            self._tree_root is None
            or self._tree_root.deck_id != root_node.deck_id
        )
        self._tree_root = root_node
        self._tree_name = root_name
        self._builder.reset_groups()
        if new_root:
            self._scroll_anchor = None
        self._render_deck_tree(emit_tags=True)

    def _render_deck_tree(self, emit_tags: bool = True) -> None:
        """Internal render — builds and pushes HTML for the current deck tree."""
        root_node = self._tree_root
        root_name = self._tree_name
        self._builder.reset_groups()

        col = mw.col
        if col is None:
            self._web.stdHtml("<p>No collection loaded.</p>")
            return

        # A fresh page starts with the overlay closed.
        self._open_detail = None

        # Restore the persisted collapse state (config is the source of truth,
        # kept current by set_collapsed saves) before building sections from it.
        self._collapsed_decks = self._load_collapsed(col)

        all_cids = get_subtree_cids(col, root_node.deck_id)

        # Fetch metadata for the whole subtree ONCE and thread it through the
        # section/count builders. Every section's cids are a subset of
        # all_cids, so meta.get(cid) serves them all without re-querying.
        meta = get_cards_metadata(col, all_cids)
        today = col.sched.today

        # Snapshot what this render shows, so external changes can be diffed
        # (membership by deck) and pinpointed (mod-time watermark).
        self._tracker.snapshot(meta)

        # Emit available flags/notetypes for the toolbar (only on deck
        # change). meta already carries every card's mid — no notetype SQL.
        # Tags are only announced as changed: reading them costs about as
        # much as the rest of this render, so deck_tags() does it on demand.
        if emit_tags:
            self.tags_changed.emit()
            self.flags_updated.emit(get_flags_for_cards(col, all_cids))
            self.notetypes_updated.emit(
                notetype_names(col, {m["mid"] for m in meta.values()})
            )

        # One filter pass over the whole subtree; sections intersect against it.
        allowed = self._filter_pass(col, root_node.deck_id, all_cids, meta, today)
        visible = all_cids if allowed is None else [c for c in all_cids if c in allowed]
        self.match_count_updated.emit(
            len(visible), len(all_cids), self._filters.active
        )
        # One eager decision per render; targeted section refreshes reuse it
        # (filters can't change without another full render) but may upgrade
        # small sections to eager — see refresh_section.
        self._eager = (
            allowed is not None and len(visible) <= builder_mod.EAGER_RENDER_LIMIT
        )
        # Above the defer limit, section bodies mount empty and fill on
        # approach (mount_section) — huge trees (notably "All decks") never
        # mount tens of thousands of placeholder divs at once. The root
        # deck's own cards are no section: the page has them from the start.
        self._deferred = len(visible) > builder_mod.SECTION_DEFER_LIMIT
        self._mounted = {root_node.deck_id}
        ctx = RenderContext(
            col=col, meta=meta, today=today, filters=self._filters,
            allowed=allowed, eager=self._eager, collapsed=self._collapsed_decks,
            deferred=self._deferred,
        )
        self.title = self._builder.title_text(
            col, root_name, visible, all_cids, meta, today
        )

        if self._table_view:
            # Flat triage table: globally sorted rows straight from the
            # metadata — no sections, no lazy machinery.
            ordered = order_cids(visible, meta, today, self._filters)
            deck_names = {d.id: d.name for d in col.decks.all_names_and_ids()}
            body = build_card_table(
                ordered, meta, today, deck_names,
                self._filters.sort_key, self._filters.sort_reverse,
            )
            if self._filters.active and not visible:
                body = build_empty_state(self._filters.search_text)
            self._render_page(body, restore_scroll=True)
            return

        root_own = get_subtree_cids(col, root_node.deck_id, children=False)
        root_items = order_cids(
            [c for c in root_own if allowed is None or c in allowed],
            meta, today, self._filters,
        )
        root_cards = self._builder.build_items(ctx, root_items) if root_items else ""

        child_sections = ""
        for child in root_node.children:
            # Under the all-decks root the children ARE the top-level decks —
            # their labels shouldn't be prefixed with the pseudo-deck's name.
            child_path = (
                child.name if root_node.deck_id == 0
                else f"{root_name}::{child.name}"
            )
            child_sections += self._builder.build_section(
                ctx, child, full_path=child_path, depth=0
            )

        # The all-decks root is synthetic — no deck to add cards/subdecks to.
        body = (
            self._builder.build_root_header(root_node.deck_id)
            if root_node.deck_id else ""
        )
        body += root_cards + child_sections
        if self._filters.active and not visible:
            # Sections without hits are hidden entirely, so a zero-match
            # filter would otherwise leave a silent, blank page.
            body += build_empty_state(self._filters.search_text)
        elif not all_cids:
            # A genuinely empty deck (no filters) — onboarding, not a blank
            # page. The add-card CTA is edit-mode-only (CSS-gated).
            add_did = root_node.deck_id or None
            body += build_empty_deck_state(add_did)

        self._render_page(body, restore_scroll=True)

    def _filter_pass(self, col, deck_id: int, card_ids, meta, today):
        """compute_allowed for the tray's filters over *deck_id*'s *card_ids*.

        set_filters only accepts a search Anki can parse, but Anki compiles
        a regex when a card first reaches one, so a search can still be
        rejected here: at once, or later when the cards change. It then
        gives way to the search before it (none, if that one fails too) and
        the failure is reported, so no render raises.
        """
        while True:
            try:
                return compute_allowed(
                    col, card_ids, meta, today, self._filters, deck_id
                )
            except InvalidSearch as err:
                self._filters = replace(
                    self._filters, search_text=self._search_fallback
                )
                self._search_fallback = ""
                self.search_failed.emit(str(err))

    def _render_page(self, body_html: str, restore_scroll: bool = False) -> None:
        """Render the full page with CSS, body content, overlay, and JS.

        The current edit/view mode is baked into the page (no post-render
        eval, so edit controls never flash in the wrong mode). Webview evals
        are queued until the DOM is ready, so the scroll restore lands after
        load.
        """
        color_map = get_state_colors()
        color_vars = ":root { " + " ".join(
            f"{k}: {v};" for k, v in color_map.items()
        ) + " }"
        mode_js = "true" if self._edit_mode else "false"
        patterns = highlight_patterns(mw.col, self._filters.search_text)
        self._web.stdHtml(
            f"<style>{color_vars}\n{tray_css()}</style>"
            # After the tray's own sheet, as the per-card copies were: a
            # notetype's rule still wins a tie with one of the tray's.
            f'<div id="card-sheets" hidden></div>'
            f"{body_html}"
            f'<div id="overlay" onclick="closeOverlay()">'
            f'  <div id="overlay-card" onclick="event.stopPropagation()">'
            f'    <button id="overlay-close" onclick="closeOverlay()" title="Close">{icon("x", 18)}</button>'
            f'    <button class="detail-nav detail-nav-prev" onclick="overlayNav(-1)" title="Previous card">{icon("chevron-left", 22)}</button>'
            f'    <button class="detail-nav detail-nav-next" onclick="overlayNav(1)" title="Next card">{icon("chevron-right", 22)}</button>'
            f'    <div id="overlay-card-content"></div>'
            f'  </div>'
            f'</div>'
            f"{build_selection_bar()}"
            f"<script>var _initialEditMode = {mode_js};"
            f" var _searchPatterns = {json.dumps(patterns)};"
            f" var _initialDensity = {json.dumps(self._density)};"
            f" var _chunkUnits = {builder_mod.CHUNK_UNITS};"
            f" var _cardSheets = {self._sheets.for_new_page()};</script>"
            f"<script>{tray_js()}</script>",
            context=self,
        )
        # Restore the prior scroll position (filter change / same-deck refresh).
        if restore_scroll and self._scroll_anchor is not None:
            did, depth = self._scroll_anchor
            self._web.eval(f"restoreScroll({did}, {depth})")

    # ── Single-section rebuild ──

    def refresh_section(self, deck_id: int) -> None:
        """Rebuild one deck section in-place and update ancestor header counts.

        On a deferred page only the deck's own cards are sent again, and
        only if the page has them: a rebuilt section would mount the cards
        of every subsection with it.
        """
        col = mw.col
        if col is None or self._tree_root is None:
            return
        if self._deferred:
            if deck_id in self._mounted:
                self._mount_section(col, deck_id)
            self._refresh_header_counts(col, deck_id)
            return

        found = self._find_node_context(deck_id)
        if found is not None:
            node, full_path, depth = found
            all_cids = col.decks.cids(DeckId(deck_id), children=True)
            meta = get_cards_metadata(col, all_cids)
            today = col.sched.today
            allowed = self._filter_pass(col, deck_id, all_cids, meta, today)
            # Small sections rebuild with full card HTML even when the page
            # rendered lazily: swapping already-loaded cards for placeholders
            # would collapse the section's height and throw the viewport.
            eager = (
                self._eager or len(all_cids) <= builder_mod.EAGER_RENDER_LIMIT
            )
            ctx = RenderContext(
                col=col, meta=meta, today=today, filters=self._filters,
                allowed=allowed, eager=eager,
                collapsed=self._collapsed_decks,
            )
            html = self._builder.build_section(ctx, node, full_path, depth)
            if not html:
                # The section is now filtered out entirely; a targeted replace
                # can't remove it cleanly, so re-render the tree.
                self._render_deck_tree(emit_tags=False)
                return
            self._eval_card_html(f"replaceSection({deck_id}, {json.dumps(html)})")

        # Update ancestor header counts (the rebuilt section's own header is
        # already fresh — build_section embeds current counts).
        self._refresh_header_counts(col, deck_id, include_self=False)

    # ── Header counts and title ──

    def _refresh_header_counts(self, col, deck_id: int, include_self: bool = True) -> None:
        """Update the header count badges for a section and/or its ancestors.

        Fetches metadata once — the topmost ancestor's subtree is a superset
        of every other target's — instead of re-querying per header.
        """
        if self._tree_root is None:
            return
        targets: list[int] = []
        if include_self and self._find_node_context(deck_id) is not None:
            targets.append(deck_id)
        # The tree root renders as the widget title, not a section header.
        targets.extend(
            a for a in self._ancestor_deck_ids(deck_id)
            if a != self._tree_root.deck_id
        )
        if not targets:
            return
        cid_lists = {d: col.decks.cids(DeckId(d), children=True) for d in targets}
        meta = get_cards_metadata(col, max(cid_lists.values(), key=len))
        today = col.sched.today
        for d, cids in cid_lists.items():
            sc = self._builder.state_counts_html(col, cids, meta, today)
            self._web.eval(f"updateHeaderCounts({d}, {json.dumps(sc)})")

    def _emit_filter_options(self, col, notes_changed: bool, cards_changed: bool) -> None:
        """Keep the toolbar's tag/flag dropdowns current after mutations.

        They were previously emitted only on deck change, so a tag added via
        the menu/bulk bar didn't appear in the filter dropdown until the
        deck was switched.
        """
        if self._tree_root is None:
            return
        all_cids = get_subtree_cids(col, self._tree_root.deck_id)
        if notes_changed:
            self.tags_changed.emit()
            self.notetypes_updated.emit(get_notetypes_for_cards(col, all_cids))
        if cards_changed:
            self.flags_updated.emit(get_flags_for_cards(col, all_cids))

    def _refresh_all_header_counts(self, col) -> None:
        """Update all section header counts without touching card content."""
        if self._tree_root is None:
            return
        root_cids = get_subtree_cids(col, self._tree_root.deck_id)
        meta = get_cards_metadata(col, root_cids)
        today = col.sched.today
        self._update_section_counts(col, self._tree_root, meta, today)
        self._update_title(col)

    def _update_section_counts(self, col, node, meta, today) -> None:
        """Recursively update header counts for all sections."""
        for child in node.children:
            deck_id = child.deck_id
            all_cids = col.decks.cids(DeckId(deck_id), children=True)
            sc = self._builder.state_counts_html(col, all_cids, meta, today)
            self._web.eval(f"updateHeaderCounts({deck_id}, {json.dumps(sc)})")
            self._update_section_counts(col, child, meta, today)

    def _update_title(self, col) -> None:
        """Recalculate and update the header title with current card counts."""
        if self._tree_root is None:
            return
        all_cids = get_subtree_cids(col, self._tree_root.deck_id)
        # Metadata is needed for notes-mode counts and state/criteria filters.
        needs_meta = bool(
            self._builder.display_mode == "notes"
            or self._filters.active_chips or self._filters.criteria
        )
        meta = get_cards_metadata(col, all_cids) if (needs_meta and all_cids) else None
        today = col.sched.today if all_cids else 0
        allowed = self._filter_pass(
            col, self._tree_root.deck_id, all_cids, meta or {}, today
        )
        visible = all_cids if allowed is None else [c for c in all_cids if c in allowed]
        self.title = self._builder.title_text(
            col, self._tree_name, visible, all_cids, meta, today
        )
        # Targeted refreshes change counts without a full render — keep the
        # toolbar's match label in step with the title.
        self.match_count_updated.emit(
            len(visible), len(all_cids), self._filters.active
        )

    # ── Tree lookups ──

    def deck_tags(self) -> list[str]:
        """Sorted tags of the notes in the rendered tree, read when called."""
        col = mw.col
        if col is None:
            return []
        return get_tags_for_decks(col, self._tree_deck_ids(col))

    def _tree_deck_ids(self, col) -> list[int]:
        """Deck ids of the rendered tree (root plus all descendants)."""
        if self._tree_root is None:
            return []
        if self._tree_root.deck_id == 0:  # the synthetic all-decks root
            return [0] + [d.id for d in col.decks.all_names_and_ids()]
        try:
            return list(col.decks.deck_and_child_ids(DeckId(self._tree_root.deck_id)))
        except Exception:
            return [self._tree_root.deck_id]

    def _find_node_context(
        self, deck_id: int, node=None, parent_path: str = "", depth: int = 0
    ) -> tuple | None:
        """Find (node, full_path, depth) for *deck_id* within the current tree."""
        if node is None:
            node = self._tree_root
            if node is None:
                return None
            # Under the all-decks root the children ARE the top-level decks;
            # their section labels must not be prefixed with the pseudo-deck
            # name (mirrors the full-render special case in _render_deck_tree).
            parent_path = "" if node.deck_id == 0 else self._tree_name
            # Root's children start at depth 0 (root itself is the title bar).
            for child in node.children:
                child_path = (
                    child.name if not parent_path
                    else f"{parent_path}::{child.name}"
                )
                if child.deck_id == deck_id:
                    return (child, child_path, 0)
                found = self._find_node_context(deck_id, child, child_path, 1)
                if found is not None:
                    return found
            return None
        for child in node.children:
            child_path = f"{parent_path}::{child.name}"
            if child.deck_id == deck_id:
                return (child, child_path, depth)
            found = self._find_node_context(deck_id, child, child_path, depth + 1)
            if found is not None:
                return found
        return None

    def _ancestor_deck_ids(self, deck_id: int) -> list[int]:
        """Deck IDs from the target up to (but not including) the tree root."""
        col = mw.col
        if col is None:
            return []
        deck = col.decks.get(DeckId(deck_id))
        if not deck:
            return []
        parts = deck["name"].split("::")
        ancestors: list[int] = []
        for i in range(len(parts) - 1, 0, -1):
            parent_name = "::".join(parts[:i])
            pid = col.decks.id_for_name(parent_name)
            if pid is not None:
                ancestors.append(pid)
        return ancestors

    # ── Lazy-load / preview serving ──

    def _eval_card_html(self, js: str) -> None:
        """Run *js*, which puts card content on the page, once the page holds
        the notetype stylesheets that content was built to use."""
        sheets_js = self._sheets.update_js()
        if sheets_js:
            self._web.eval(sheets_js)
        self._web.eval(js)

    def _on_mount_section(self, col, payload: str) -> None:
        """Serve a deferred section's cards container on approach."""
        # A mount reply that lands after the page switched out of deferred
        # mode (e.g. the user toggled table view) would rebuild the group
        # maps the new page expects empty — drop stale requests.
        if self._table_view or not self._deferred:
            return
        try:
            deck_id = int(payload)
        except ValueError:
            return
        self._mount_section(col, deck_id)

    def _mount_section(self, col, deck_id: int) -> None:
        """Send the container of *deck_id*'s own cards to a deferred page,
        in place of the empty one or of the one sent before.

        Filters are recomputed for just this deck's own cids — every filter
        is a per-card predicate, so the result matches what the full-tree
        pass would have allowed. Cards render as the usual placeholders and
        lazy-fill from there.
        """
        own_cids = col.decks.cids(DeckId(deck_id), children=False)
        meta = get_cards_metadata(col, own_cids)
        today = col.sched.today
        allowed = self._filter_pass(col, deck_id, own_cids, meta, today)
        items = order_cids(
            [c for c in own_cids if allowed is None or c in allowed],
            meta, today, self._filters,
        )
        ctx = RenderContext(
            col=col, meta=meta, today=today, filters=self._filters,
            allowed=allowed, eager=False, collapsed=self._collapsed_decks,
        )
        html = self._builder.build_items(ctx, items)
        self._mounted.add(deck_id)
        self._web.eval(f"mountSection({deck_id}, {json.dumps(html)})")

    def _has_cards_of(self, deck_id: int) -> bool:
        """Whether the page holds the units of *deck_id*'s own cards. Only a
        deferred page can be without them: until the section is mounted."""
        return not self._deferred or deck_id in self._mounted

    def _on_lazy_load(self, col, payload: str) -> None:
        """Handle lazy_load bridge command: render requested cards and inject."""
        cids_str = [c.strip() for c in payload.split(",") if c.strip()]
        results: dict[str, str] = {}
        for cid_s in cids_str:
            try:
                results[cid_s] = self._builder.unit_html(col, int(cid_s))
            except Exception:
                # The card vanished between render and lazy load (external
                # delete, stale group map). Drop its placeholder — leaving it
                # would make the JS rescue sweep re-request it forever.
                self._web.eval(f"removeCard({int(cid_s)})")
        if results:
            self._eval_card_html(f"fillCards({json.dumps(results)})")

    def _on_lazy_load_note_cards(self, col, payload: str) -> None:
        """Render the individual cards inside an expanded note group."""
        cids = [int(c.strip()) for c in payload.split(",") if c.strip()]
        if not cids:
            return
        combined = "\n".join(
            render_normal_card(col, cid, self._sheets.needed) for cid in cids
        )
        # The note-group body is keyed by its lead (first) cid.
        self._eval_card_html(f"fillNoteCards({cids[0]}, {json.dumps(combined)})")

    def _on_preview_card(self, col, payload: str) -> None:
        """Render a single card's answer for the overlay's preview area."""
        try:
            card = col.get_card(CardId(int(payload.strip())))
        except Exception:
            return  # the card vanished between render and preview request
        answer = card_answer_html(card, self._sheets.needed)
        self._eval_card_html(f"fillCardPreview({json.dumps(answer)})")

    def scroll_to_deck(self, deck_id: int) -> None:
        """Scroll the webview to a specific deck section."""
        self._web.eval(f"scrollToSection({deck_id})")

    def holds_card(self, cid: int) -> bool:
        """Whether *cid* is in the deck on show, filtered out or not."""
        return cid in self._tracker.known_cards

    def shows_card(self, cid: int) -> bool:
        """Whether *cid* is among the cards of the current page: in the deck
        on show and not filtered out."""
        col = mw.col
        if col is None or not self.holds_card(cid):
            return False
        allowed = self._filter_pass(
            col, self._tree_root.deck_id, [cid],
            get_cards_metadata(col, [cid]), col.sched.today,
        )
        return allowed is None or cid in allowed

    def reveal_card(self, cid: int) -> None:
        """Scroll the page to the unit *cid* is in and put the focus ring on
        it, opening its section if need be. Nothing happens for a card the
        page does not have."""
        deck_id = self._tracker.known_cards.get(cid)
        if deck_id is None:
            return
        self._web.eval(
            f'revealUnit({deck_id}, "{self._builder.unit_of(cid)}", "{cid}")'
        )

    def _on_reveal_card(self, col, payload: str) -> None:
        """The page mounted the section a reveal was waiting for."""
        self.reveal_card(int(payload))
