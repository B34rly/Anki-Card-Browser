# Architecture

> Anki Card Browser add-on — a visual card viewer accessible from the main toolbar.

## Overview

The add-on adds a **"Cards"** button to Anki's top toolbar. Clicking it opens the
Card Browser, which displays all cards in your decks as a visual grid organized by
the deck hierarchy, with lazy loading, card-state indicators, filtering/sorting,
multiselect bulk actions, and both view and edit modes.

The browser can open in one of two **host modes** (set by the `mode` config key),
both wrapping the same `CardBrowserWidget`:

- **Embedded** (default) — the widget is placed into Anki's main window layout and
  Anki's own content (`mw.web` / `mw.bottomWeb`) is hidden. Clicking any other
  toolbar button returns to Anki.
- **Window** — the widget lives in a standalone floating `QMainWindow`.

## File Map

```
card-browser/
├── __init__.py             Entry point — adds the "Cards" toolbar button; clears caches on collection load
├── core/                   Collection data + domain logic — no Qt, no HTML
│   ├── card_data.py          Bulk SQL, tag queries, IO notetype detection, IO HTML parsing
│   ├── search.py             Card search through Anki's engine — deck scope, Anki's error messages, joining searches, terms to highlight
│   ├── card_state.py         Card state classification — new/learn/review, countdown, filter/sort
│   ├── note_grouping.py      Note-level grouping + state summaries for notes display mode
│   ├── tag_tree.py           The collection's tags as a tree split one level at a time + the search a tag stands for
│   ├── remembered_names.py   A set of names kept in the collection's config (which sidebar rows are open)
│   ├── name_filter.py        The sidebar filter's rule for whether a row's name matches
│   ├── sidebar_searches.py   The sidebar's fixed rows (today, flags, card state, note types, saved searches) + their searches
│   └── flags.py              Flag numbers and names, including the user's renamed flags
├── rendering/              Pure HTML builders — no Qt, no collection mutation
│   ├── frames.py              Card frame chrome, flag/tag/menu HTML, deck-path labels, build_selection_bar
│   ├── io_cards.py            Image Occlusion SVG masks + the grouped IO card
│   ├── notes.py               Note field tables, cloze styling, multi-card note groups
│   ├── detail.py              Detail-overlay markup: Q/A toggle, action bar, chrome + stats
│   ├── table.py               Flat triage table: one metadata-only row per card
│   ├── sanitize.py            Scrubs card display HTML of executable vectors (event handlers, script/iframe)
│   ├── card_sheets.py         Card sides without their notetype stylesheet + the page element that holds each sheet once
│   ├── state_badge.py         The state badge (icon + countdown) shown in a card's corner
│   └── __init__.py            Re-exports the public builder surface (`from ..rendering import …`)
├── decks/                  The deck side of the browser
│   ├── data.py                Pure data helpers over col.decks — deck tree queries
│   └── ops.py                 Prompt-driven deck mutations (add/rename/delete/add-cards), deck export and moving a deck, shared by sidebar + tray
├── sidebar/                The sidebar: one tree of sections
│   ├── tree.py                SidebarTree widget (QTreeWidget) — places the sections, routes clicks, menus, card drops and row drags
│   ├── decks.py               DeckSection — the Decks section: deck rows, collapse state, the filter's view of them, context menu, moving a deck by drag
│   ├── searches.py            SearchSection — a section of rows that each stand for one search, read when opened
│   ├── tags.py                TagSection — the Tags section, rows created as they are expanded; tag menu and moving a tag by drag
│   ├── tag_ops.py             Tag rename / delete / re-parent, each a CollectionOp
│   ├── icons.py               Anki's own icon for a row, through Anki's theme manager
│   ├── row_filter.py          Shows, of a section's built rows, those the sidebar filter lets through
│   ├── tag_filter.py          Builds the Tags section's rows while the filter is on, a level at a time
│   ├── drag_assist.py         Scrolls the tree and opens rows under a dragged row
│   └── rows.py                What sections share about a row (which rows can be dragged)
├── tray/                   The card tray: webview + Python↔JS bridge
│   ├── tray.py                 CardTray widget — state contract, op-driven refresh pipeline, bridge dispatch table
│   ├── view_prefs.py           ViewPrefsMixin — persisted collapse state, grid/table view, density
│   ├── detail_overlay.py       DetailOverlayMixin — detail overlay orchestration + inline field editing
│   ├── deck_commands.py        DeckCommandsMixin — deck header review buttons and "+" menu commands
│   ├── card_commands.py        CardCommandsMixin — card menu, multiselect bar, drag-drop move, delete
│   ├── render.py               RenderMixin — full renders, section rebuilds, header counts, lazy-load serving
│   ├── refresh.py              RefreshMixin — targeted refreshes, refresh_note, sync_external_changes, _refresh_modified
│   ├── builder.py              PageBuilder + RenderContext + EAGER_RENDER_LIMIT + IO-group helpers
│   ├── details.py              Detail-overlay HTML assembly (single card / IO group / note group)
│   ├── page_sheets.py          PageSheets — which notetype stylesheets the page holds, so each is sent once
│   ├── actions.py              Card mutations + prompt dialogs (scheduling, tags, change-deck, delete)
│   ├── filters.py              FilterState + compute_allowed / order_cids
│   ├── sync.py                 ChangeTracker — membership snapshot + mod-time watermark
│   ├── theme.py                State colours from Anki's theme, as CSS variables for the page
│   ├── assets.py               Loads web/tray.css and the concatenated web/js/*.js
│   └── webview.py              TrayWebView — drag-source gating
├── viewer/                 The outer widget + host modes
│   ├── widget.py               CardBrowserWidget — assembles the panels; deck navigation, View/Edit mode, grid/table toggle
│   ├── layout.py               Panel builders: deck panel, search row, view row
│   ├── filtering.py            FilteringMixin — search box + history, state chips, filter dropdowns, sort
│   ├── auto_refresh.py         AutoRefreshMixin — refresh on structural changes and finished syncs
│   ├── undo.py                 UndoMixin — undo / redo buttons
│   ├── duplicates.py           FindDuplicatesMixin — Anki's Find Duplicates dialog, its groups shown here
│   ├── card_navigation.py      CardNavigationMixin — going to one card (opening during a review)
│   ├── filtered_deck.py        FilteredDeckMixin — Anki's Filtered Deck dialog on the search being shown
│   ├── filter_bar.py           Advanced filter panel + criteria builders + active-filter chips
│   ├── on_demand_combo.py      OnDemandComboBox — a combo that asks for its rows when opened or focused
│   ├── searches.py             Saved searches (☆ menu) — named queries in the collection config
│   ├── hosts.py                CardBrowserWindow / EmbeddedBrowser + open_card_browser()
│   └── style.py                Qt stylesheet + toolbar SVG icons
├── web/                    CSS + JS for the webview
│   ├── tray.css                Styles
│   └── js/                     10_mode_menus.js … 35_units.js … 90_toast.js — concatenated in name order into one script
├── docs/
│   ├── ARCHITECTURE.md      This file
│   ├── ROADMAP.md           Feature/UX/risk backlog and improvement plan
│   └── CONTRIBUTING.md      Code walkthrough for contributors
└── tests/                  Three-level pytest suite (285 tests, see Testing below)
```

## Module Responsibilities

### `__init__.py` (entry point)
Registers a `gui_hooks.top_toolbar_did_init_links` callback that inserts a "Cards"
link into Anki's toolbar (calling `open_card_browser()` from `viewer/hosts.py`), and a
`gui_hooks.collection_did_load` callback that clears module-level caches so per-
collection state (IO notetype lookups) never leaks across profile switches.

### `core/` — collection data & domain logic

No Qt, no HTML — plain functions over `col` and dicts, so they're cheap to
unit-test directly.

**`card_state.py`** (state classification)
- `card_state_from_meta(meta, today)` → `"new"`, `"learn"`, `"review-due"`,
  `"review-soon"`, `"review-mid"`, `"review-later"`, or `""`. `today` is required
  (`col.sched.today`).
- `card_countdown_from_meta(meta, today)` → human-readable countdown.
- `group_flag(flag_values)` → the flag shared by every card in a group, or 0 when
  they disagree (used by IO/note-group rendering and the detail overlay).
- `filter_cards_by_states` / `filter_cards_by_criteria` → matching card-ID sets.
- `sort_cards(card_ids, meta, today, sort_key, reverse)` → sorted IDs (10 modes).
- `STATE_PRIORITY` / `FILTER_CHIP_STATES`.

**`card_data.py`** (data access)
- `get_cards_metadata(col, card_ids)` — one chunked SQL join fetching
  `id, type, queue, due, nid, mid, did, factor, ivl, lapses, reps, flags, mod, sfld`.
- `get_card_decks(col, card_ids)` / `get_deck_cards(col, deck_ids)` — cid → deck id
  maps, keyed by card id or by deck id respectively (membership diffing walks the
  indexed `cards.did` column via the latter, so it's far cheaper than looking the
  same cards up by id).
- `get_sibling_cards(col, card_ids)` — every card of those cards' notes.
- `get_note_cards(col, note_ids)` — nid → [cids] (one chunked query, not one call
  per note); used to resolve which rendered units a note-level edit touched.
- `filter_cards_by_tag` / `get_tags_for_cards` / `get_flags_for_cards` — chunked queries (shared
  `_query_in_chunks` helper).
- `get_tags_for_decks(col, deck_ids)` — the tags of a whole deck tree, read by
  deck id (one pass over its notes); `get_tags_for_cards` is for a selection.
- `get_flags_for_decks` / `get_notetypes_for_decks` — the flags and notetypes
  present in a deck tree, read by deck id for the toolbar's lists after each
  op: neither reads the tree's cards one id at a time.
- `is_io_mid(col, mid)` — cached Image Occlusion notetype check; `clear_caches()`
  resets the cache on profile change.
- `get_note_fields(col, nid)` / `get_card_template_names(col, nid)` — field-name/
  value pairs and per-card template names, used by the note field table and the
  detail overlay's type line.
- `extract_io_data(answer_html)` — regex extraction of image src + mask shapes
  (including each mask's `ordinal`, so per-mask suspension can be shown).

**`note_grouping.py`**
- `group_cards_by_note(col, card_ids, meta=None)` — ordered `NoteGroup`s (accepts
  pre-fetched metadata to avoid a redundant query).
- `note_state_summary` / `note_summary_counts` — per-note and aggregate counts.

**`tag_tree.py`**
- `tag_roots(col)` — the top-level tags as `TagNode`s, from `col.tags.all()`
  (40 ms at 52,500 tags). `TagNode.children()` splits the next level when
  asked. Anki's own `col.tags.tree()` gives the same tree (a test compares
  them) but builds every node up front: 262,000 nodes and 0.8 s on that
  collection.
- `tag_search` / `untagged_search` / `any_tag_search` — the Anki search
  strings the sidebar's tag rows stand for, built by `col.build_search_string`
  so escaping is Anki's.
- For the sidebar filter: `matching_roots(col, needle)` and
  `TagNode.matching_children(needle)` give a level's tags that match or have
  a match below; below a tag that does not match itself only the paths to a
  match are kept, so the paths without one are never split.
  `TagNode.has_match_below(needle)` says whether a level below holds a match.

**`remembered_names.py`** — `RememberedNames(get_col, key, default, limit)`:
a set of names read once from the collection's config and written back on
every change, optionally keeping only the latest *limit*. The sidebar uses
it for the open sections, the open tags and the open note types.

**`name_filter.py`** — the sidebar filter's rule, one for every section and
Anki's: `name_matches(name, needle)` is true when the typed text, case
ignored, is found in the row's own name (one component of a deck or tag
path, so text with `::` matches nothing). `needle_of(text)` normalises what
was typed.

**`sidebar_searches.py`**
- `today_rows`, `flag_rows`, `card_state_rows`, `notetype_rows`,
  `saved_search_rows` — the sidebar's fixed rows as `SearchRow(label, search,
  icon, children)`. Labels, order and search nodes are those of Anki's sidebar
  (`aqt/browser/sidebar/tree.py`); a note type's children are its card types
  and then its fields. `any_flag_search` / `any_notetype_search` are the
  searches of the two section rows that have one.

**`flags.py`**
- `FLAG_NAMES` (defaults) and `flag_labels(col)`, which applies the names the
  user gave flags in Anki (collection config `flagLabels`).

### `rendering/` — pure HTML builders

Split by shape (frames = base card chrome, io_cards = Image Occlusion, notes =
field tables/note groups, detail = the inspector overlay, card_sheets = card
sides and their shared stylesheets); `rendering/__init__.py`
re-exports the full public surface so consumers just `from ..rendering import
<builder>`.

**`state_badge.py`** — `build_state_badge(state, countdown)` → the badge HTML
shown in a card's corner, and its `STATE_ICONS`.

**`card_sheets.py`** — see *Card stylesheets*.
- `card_question_html(card, sheets)` / `card_answer_html(card, sheets)` — one
  side of a card, sanitised, without the notetype's CSS that Anki's renderer
  puts in front of it; the sheet is added to *sheets* (notetype id → CSS)
  instead. The side is wrapped in `<div class="card-side" data-notetype>`,
  the element its notetype's sheet is confined to. Every place that shows
  rendered card content goes through these.

**`frames.py`**
- `render_normal_card(col, cid, sheets)` — full single-card frame; records the
  card's notetype sheet in *sheets*.
- `frame_classes` / `build_tag_strip` / `build_flag_indicator` / `build_flag_row` /
  `build_card_menu` — shared chrome used by cards, IO groups and note groups alike.
- `format_deck_path(full_path)` — truncated, leaf-bolded deck-path label.
- `build_selection_bar()` — the fixed bulk-action bar shown during multiselect
  (static page chrome; buttons call `selectionAction()` in JS rather than baking
  in id lists). See *Multiselect*.
- `FLAG_COLORS`.

**`io_cards.py`**
- `build_svg_mask(mask, suspended)` — one SVG shape (rect/ellipse/polygon).
- `build_io_container(img_src, masks, suspended_ordinals)` — image + SVG overlay,
  shared by the grouped IO card and the IO detail view.
- `build_io_card_html(...)` — the full grouped IO card.

**`notes.py`**
- `build_note_fields_table(fields)` — field table with cloze markers styled.
- `build_note_card_count(summary)` — compact per-note state-count span.
- `build_note_group_html(...)` — multi-card note block (identified by
  `data-group-lead`, the lead card id).

**`detail.py`**
- `build_qa_content(question_html, answer_html)` — the Q/A side-toggle block.
- `build_detail_actions(...)` — the overlay's horizontal action bar.
- `build_detail_html(...)` — assembles header, actions, content and stats into the
  full overlay body (the prev/next nav arrows live in the static overlay shell
  built by `tray/render.py::_render_page`, not in this per-detail HTML).
- `build_revlog_table(rows)` — the single-card detail's review-history table
  (last 8 revlog rows, newest first).
- `build_editable_fields(...)` — the detail's in-place field editor: a
  `#detail-fields` section of contenteditable blocks, one per field. In a
  card detail it is the Q/A toggle's third tab (`build_qa_content`'s
  `fields_html`, edit mode only) so the rendered card and its raw fields
  never show at once; in a note detail it is the content itself. Typing
  marks it dirty (revealing the Revert/Save bar); Save/Revert wire to
  `saveNoteEdit()`/`revertNoteEdit()`.

### `decks/` — deck tree queries and mutations

**`data.py`** — stateless functions over `mw.col.decks`:
`get_top_level_decks()` (`[(deck_id, name), ...]` for the combo box),
`find_deck_node(deck_id)` (DFS lookup of a `DeckTreeNode`) and
`top_level_deck_of_card(cid)` (where the dropdown has to be to show a card).

**`ops.py`** — prompt-driven flows shared by the sidebar context menu and the
tray's header "+" menus, so the dialogs and validation exist once:
`open_add_cards` (via Anki's dialog manager), `prompt_new_subdeck`,
`prompt_rename_deck`, `confirm_delete_deck`. Each returns True when the
collection changed so the caller can refresh. `open_export_deck` opens Anki's
Export dialog with the deck chosen (`mw.onExport`); it changes nothing.
`reparent_deck` (a deck row dropped on another in the sidebar) runs as a
`CollectionOp`: it lands on Anki's undo stack, and `operation_did_execute`
refreshes the views.

### `sidebar/` — the sidebar tree

**`tree.py`** — **`SidebarTree`**, a `QWidget` wrapping a `QTreeWidget`. It
owns the view, its look and its signals, and places the sections in Anki's
order: **Saved Searches**, **Today**, **Flags**, **Card State**, **Decks**,
**Note Types**, **Tags**. A section reads nothing until it is opened. Which
sections are open is remembered in the collection's config
(`cardBrowser_sidebar_sections`, the section titles) and put back when the
tree is built; a collection that never saved it starts with only Decks
open. Only the user's own opening and closing is saved, not what is done to
the filtered view. Anki's own sidebar settings are not read or written. What a section's rows are and mean is the
section's business; the tree routes clicks, expansion, the context menu and
card drops to the section that owns the row.
- A deck click emits `deck_selected(deck_id, full_name)`; a click on a row
  that stands for a search (a tag, a flag, a card state, a note type, a saved
  search, and the **Flags**, **Note Types** and **Tags** rows themselves)
  emits `search_requested(query, join, negate)`: the row's Anki search
  string and what the modifier keys held during the click ask for, with
  Anki's meanings. No key: replace the search. Ctrl: `Join.AND`. Shift:
  `Join.OR`. Ctrl+Shift: `Join.SAME_KIND` (replace the terms of the same
  kind). Alt: negate the row's search, alone or with any of the others.
- A deck row jumps on a plain click. With a modifier held it is a search row
  like the others, standing for `deck:<full name>`.
- `refresh_searches(saved_searches)` rebuilds the search sections other than
  Tags. The saved searches are handed in (their store lives in
  `viewer/searches.py`); the rest is read from the collection.
- `filter(text)` is the filter over the whole tree: it normalises the text
  (`core/name_filter.py`) and hands it to every section; empty text ends the
  filter and the sections put themselves back. See `row_filter.py` and
  `tag_filter.py` below for what is shown.
- `highlight_deck()` follows the tray's visible section only while no
  non-deck row is selected, so a clicked tag stays selected and in view.
- `edit_mode` gates the context menus, card drops and row drags. Card drops
  are accepted on deck rows only and emit `cards_dropped(deck_id, cids)`.
- A deck or tag row can be dragged onto another row of its own section, or
  onto its section row; `row_drop_section()` asks the sections which of them,
  if any, takes the drop. The dragged row is the one selected when the drag
  starts (`startDrag`), not the current row at the drop, which the deck
  highlight can change in between; if the rows are rebuilt while the drag is
  under way, that row is gone and the drag is offered no drop. It is never
  moved by Qt: the drop
  starts an operation on the collection and the tree is rebuilt from the
  result. No other row can be dragged (`rows.not_draggable`).
- The context menu goes to the one section that owns the row. A deck menu
  action that changed the collection emits `subdeck_created`, on which the
  viewer rebuilds the deck rows; the clicked row is gone after that.
- `notice(message)` carries a short message when such an operation has
  finished; the viewer shows it as the tray's op toast (`show_op_toast`).

**`decks.py`** — **`DeckSection`** owns the **Decks** row and the deck rows
below it.
- `populate()` rebuilds the deck rows from an Anki `DeckTreeNode`; the other
  sections are left alone.
- Expansion state is persisted per collection (`cardBrowser_sidebar_collapsed`,
  a separate set from the tray's — the two views collapse independently) and
  restored on every populate. Only user clicks write state: populate and the
  filter block the tree's signals, and while the filter is on clicks on that
  ephemeral view are not saved either.
- `filter(needle)` shows the deck rows the sidebar filter lets through
  (`row_filter.py`); ending it restores the saved expansion state. A
  populate while the filter is on applies it to the new rows.
- Context menu: "Add card", "Add child subdeck", "Add sibling subdeck"
  (siblings only for non-root decks), "Rename deck", "Export deck", "Delete
  deck", through the flows in `decks/ops.py`.
- A deck row dropped on another deck row becomes its subdeck; dropped on the
  **Decks** row it goes directly under the deck on show (the top level under
  "All decks"). Not offered onto itself, its own subdecks, the parent it
  already has, or a filtered deck (which takes no subdecks). A deck that
  lands beside one of the same name is renamed by Anki (`Beta+`); the notice
  names the deck as it is afterwards.

**`searches.py`** — **`SearchSection`**, one instance per section whose rows
are known as a whole: a title, a function giving its rows (`SearchRow`s from
`core/sidebar_searches.py`, nested for note types) and, for Flags and Note
Types, the search of the section row. Rows are read when the section is
opened and again on `refresh()` if it is open; rows the user had expanded are
expanded again, also after a restart: their labels are kept in the
collection's config (`cardBrowser_sidebar_open_<section>`; in practice only
`..._note_types` is ever written, the other sections have no rows that
open), and a label no longer among the section's rows is dropped when the
rows are read. A section that was read and is empty shows no arrow.

**`tags.py`** — **`TagSection`** owns the **Tags** row and everything below
it: **Untagged**, then the collection's tags as a tree (all of them, as in
Anki's browser, not only those of the deck on show: reading a deck's tags
costs a scan of its notes, 0.66 s at 35,000 cards).
- Built on demand. Nothing is read until the section is opened; a tag's child
  rows are created when that tag is expanded (`core/tag_tree.py` splits one
  level at a time). At 35,000 cards and 52,500 tags: 56 ms to open the
  section, 33 ms to open a tag with 4,367 children.
- `refresh()` (wired to the tray's `tags_changed`) drops the rows and, if the
  section is open, reads them again.
- Which tags are open is remembered in the collection's config
  (`cardBrowser_sidebar_open_tags`, full names) and reapplied on every
  rebuild and after a restart; a tag under a closed tag keeps its state.
  Anki keeps this in its tag table, but reading it takes `col.tags.tree()`
  (0.8 s at 52,500 tags), so the add-on keeps its own list: at most the 500
  opened last, and a name is dropped when the level it was on is built and
  it is no longer a tag with tags below it there. Bringing the tree up with
  every section and a 4,367-child tag open takes 81–98 ms at 35,000 cards.
- `search_for(item)` gives the search a row stands for: `tag:<full name>`
  (which Anki matches against the tag and every tag below it), `-tag:_*` for
  **Untagged**, `tag:_*` for the section row.
- A tag row's context menu: "Rename tag" (the last component; the tags below
  follow) and "Delete tag" (after confirmation, removes it and the tags below
  it from every note). A tag row dropped on another tag row moves under it;
  dropped on the **Tags** row it moves to the top level.
- A tag renamed or moved to a name that is already in use is merged with
  that tag without a question, as in Anki: its notes carry the existing tag
  afterwards. One undo step takes it apart again.

**`icons.py`** — `row_icon(RowIcon)` gives the `QIcon` for a row. The rows
name their icons as data (`RowIcon` in `core/sidebar_searches.py`: the name
of Anki's icon file and, for flags and card states, the name of the
`aqt.colors` entry it is tinted with), so `core/` needs no Qt; this module
loads the file from Anki's `icons:` resources through
`theme_manager.icon_from_resources`, which is what Anki's sidebar does, so
files, colours and the light/dark handling are Anki's. One `QIcon` is kept
per icon and theme, shared by every row that shows it. An icon is chosen
when its row is built: after a change of Anki's theme, rows keep the icons
they were built with until they are rebuilt.

**`row_filter.py`** — the sidebar filter over rows that exist as items (the
Decks section and every `SearchSection`). `show_matching(root, needle)`
shows a row if its name matches (`core/name_filter.py`), if a row below it
matches (it is then opened, so the match is in view), or if a row above it
matches (so a match can be opened and browsed); it closes the other rows it
shows, and hides the section row too when nothing is let through. A section
row counts as a row: typing "tags" shows the whole Tags section, closed.

**`tag_filter.py`** — the same rule for the Tags section, whose rows do not
exist until their level is opened. `fill_filtered()` adds the rows of one
level that are let through and opens the levels below that hold a match,
nearest the top first, until 2,000 rows have been made that way (rows the
filter hides are not made and do not count); the levels after that stay
closed with their matches inside, and are built the same way when the user
opens them. Nothing is left out. At 52,500 tags a one-letter filter that
nearly every tag matches takes about 100 ms, a five-letter one about 40 ms.

Each section keeps the filter's text while it is on (`_needle`): a rebuild
(`populate`, `refresh`) applies it to the new rows, what the user opens and
closes in the filtered view is not remembered, and ending the filter puts
back the section row's open state and the rows the user had open.

**`drag_assist.py`** — **`DragAssist`**, told where a row drag is over the
tree: it scrolls while the drag is held within the view's auto-scroll margin
of the top or bottom edge, and opens a closed row the drag rests on for 600 ms
(Anki's delay). Qt's views do both in their own `dragMoveEvent`, which the
tree does not call because that path is Qt moving rows itself. Only a row
the dragged row could be dropped on is opened (the tree's `may_open`
answer, from `row_drop_section`), so a tag drag does not read the Flags or
Note Types section. The rest is timed anew when scrolling brings another row
under a drag that is held still. A row opened this way is opened as if by
the user: a tag's children are read, a deck's expansion is saved. It stops
when the drag ends or leaves the tree.

**`tag_ops.py`** — the three tag mutations (`col.tags.rename`, `remove`,
`reparent`), each a `CollectionOp`, so each is one undo step and the refresh
comes from `operation_did_execute`: the tray re-renders the changed notes and
announces `tags_changed`, which rebuilds the Tags section.

### `tray/` — the card tray widget

**`tray.py`** — **`CardTray`**, deliberately thin: it owns the widget/webview, the
state shared by its mixins, the op-driven refresh pipeline
(`_on_operation_did_execute`, see *Refresh Strategy*) and the bridge dispatch
that routes JS `pycmd` messages to them. Each mixin holds one concern (below);
HTML construction lives in `builder.py`/`details.py`; collection mutations in
`actions.py`; external-change snapshots in `sync.py`. State contract (owned
here, used by every mixin): `_web` (`TrayWebView`), `_builder` (`PageBuilder`),
`_filters` (`FilterState`), `_tracker` (`ChangeTracker`), `_collapsed_decks`,
`_tree_root`/`_tree_name`, `_scroll_anchor`, `_eager`, `_deferred`, `_mounted`,
`_edit_mode`, `_open_detail`, `_op_toast`, `_table_view`, `_density`.
- **`_on_bridge_cmd(cmd)`**: dispatches `pycmd` messages via the `_BRIDGE` table,
  whose entries point at handlers on `CardTray` and its mixins; per-card/flag
  actions not in the table (any `CARD_ACTIONS` name, or `flag_N`) are matched
  separately and routed to `_on_card_action`.
- **`_on_filter_tag`**: relays a clicked tag pill's `filter_tag:<tag>` payload
  to `tag_filter_requested`, which the viewer's toolbar uses to set the tag
  filter combo.
- **Signals**: `visible_section_changed`, `subdeck_created`, `tags_changed`,
  `flags_updated`, `notetypes_updated`, `tag_filter_requested`,
  `match_count_updated`, `search_focus_requested`, `filtered_deck_requested`,
  `clear_filters_requested`,
  `sort_requested`.

**`view_prefs.py`** — **`ViewPrefsMixin`**: the view preferences persisted in the
collection config, and applying a change to the page.
- **`set_all_collapsed(collapsed)`**: collapses or expands every section of
  the current tree at once (persisted, like individual toggles); other trees'
  saved state is untouched.
- **Collapse persistence**: collapsed deck ids are stored in the collection config
  (`cardBrowser_collapsed_decks`), saved on every toggle and reloaded at the top
  of each render, so they survive restarts (independent of Anki's own
  `deck["collapsed"]`).
- **Grid / table view** (`cardBrowser_view`): `load_table_view(col)`,
  `set_table_view(on, persist)`.
- **Density** (`cardBrowser_density`): `load_density(col)`,
  `set_density(density, persist)` switches the body class live via
  `setDensity()`.

**`detail_overlay.py`** — **`DetailOverlayMixin`**: which unit the overlay shows
(`_open_detail`), pushing its body, and the inline field editor it hosts.
- **Detail overlay orchestration**: `_push_card_detail` / `_push_note_detail`
  build and `eval` the overlay; `_refresh_open_detail` re-pushes it after an
  action changes its unit (closing it if the unit vanished).
- **In-place field editing**: every card/note detail carries an editable
  `#detail-fields` section (see *Detail Overlay*), so there is no separate
  edit push. `_on_edit_card` (the explicit ✎ buttons on card frames) obeys
  the `edit_target` config: `"inline"` opens the unit's detail and evals
  `focusDetailFields()`; `"browser"` — and IO notes always (occlusion JSON
  fields) — opens Anki's Browser. `_on_save_note` parses the
  `save_note:<json>` payload, refuses (and toasts) if the field count no
  longer matches the note's notetype, then runs `update_note` as a
  `CollectionOp` whose success callback toasts "Saved" and re-pushes the
  same detail with the saved content.

**`deck_commands.py`** — **`DeckCommandsMixin`**: the deck header's bridge
commands. `review_due_deck` / `force_review_deck` start Anki's reviewer (the
latter confirms, then resets the subtree to due today as a `CollectionOp`);
`add_card` opens Add Cards for the deck; `add_subdeck`,
`add_sibling_subdeck`, `rename_deck` and `delete_deck` delegate to
`decks/ops.py` and emit `subdeck_created` so the viewer rebuilds the sidebar
and the tray; `export_deck` opens Anki's Export dialog for the deck.

**`card_commands.py`** — **`CardCommandsMixin`**: starts the op for card-level
bridge commands; the page update comes from the refresh pipeline.
- **Card-level handlers**: `_on_card_action` (single unit), `_on_bulk_action`
  (multiselect bar — see *Multiselect*), `_on_move_cards`
  (drag-and-drop — see *Drag & Drop*), `_on_delete_card`.
- **`move_units_to_deck(deck_id, cids_str)`**: public entry for drops that land
  outside the page (the sidebar tree); same path as an in-page drop.

**`render.py`** — **`RenderMixin`**: full-page rendering and section/count updates.
- **`set_deck_tree` / `_render_deck_tree`**: fetches whole-subtree card metadata
  once, snapshots it for change tracking, runs the filter pass once
  (`compute_allowed`), decides the eager-render mode, then builds the root's own
  cards plus every child section and pushes the page. Resets scroll only when the
  top-level deck actually changes; a same-deck refresh restores the
  section-anchored scroll position.
- **`_render_page()`**: assembles the full HTML page (CSS vars + styles + body +
  overlay + selection bar + script) with the current edit/view mode baked in, and
  optionally restores the saved scroll anchor after load.
- **`refresh_section(deck_id)`**: rebuilds one deck section in place and updates
  ancestor header counts; renders eagerly (full card HTML, not placeholders)
  when the section is small enough (≤ `EAGER_RENDER_LIMIT`) even on an
  otherwise-lazy page, so a targeted rebuild can't collapse already-loaded
  cards into placeholders and throw the viewport; falls back to a full render
  if the section is now entirely filtered out. On a deferred page it sends
  only the deck's own cards again, and only for a mounted section (see
  *Deferred sections*).
- **Header counts and title**: `_refresh_header_counts(col, deck_ids)` recounts
  the headers of those decks and of the decks above them, from one metadata
  fetch of their cards; no other header can have changed. `_update_title`
  takes the tree's cards from the tracker's membership snapshot, which the
  op's diff has just brought up to date.
- **Tree lookups**: `_tree_deck_ids`, `_find_node_context`, `_ancestor_deck_ids`,
  and `deck_tags()`: the rendered tree's tags, read when called. No render
  reads them (on a large deck that costs as much as the rest of the render);
  renders and note ops only emit `tags_changed`.
- **Deferred sections**: `_on_mount_section` answers the page's request for a
  section's cards; `_mount_section(col, deck_id)` builds and sends them and
  records the deck in `_mounted`; `_has_cards_of(deck_id)` says whether the
  page holds the units of a deck's own cards (see *Deferred sections*).
- **Lazy-load / preview serving**: `_on_lazy_load`, `_on_lazy_load_note_cards`,
  `_on_preview_card`, `scroll_to_deck`. `reveal_card(cid)` sends the page to
  the unit a card is in (`revealUnit`, see *Going to a card*); `holds_card` /
  `shows_card` say whether the deck on show has the card and whether the
  filters let it through. `_eval_card_html(js)` is how every
  eval that puts card content on the page is sent (fills, previews, unit and
  section replaces, the detail overlay): it first sends the notetype
  stylesheets that content needs and the page lacks.

**`refresh.py`** — **`RefreshMixin`**: targeted, scroll-preserving page updates —
our own mutations and external ones — replacing only the affected DOM instead of
reloading, falling back to a full render whenever a targeted update can't be
proven correct.
- **`_replace_unit`**: surgically replace one rendered unit (IO/note groups
  rebuild as groups via `PageBuilder.unit_html`).
- **`refresh_note(col, nid, cids)`**: re-renders every on-screen shape a note's
  cards render as (cards can span sections, producing several groups and/or
  standalone cards), then updates counts/title once. Under active filters
  it hands the cards to `_refresh_filtered`.
- **`_refresh_filtered(col, cids)`**: the targeted update under active
  filters. Runs the filters for the changed cards alone (the search too:
  `find_cards(..., among=cids)`, not a search of the deck) and compares the
  answer with what the page shows (`ChangeTracker.shown`): a card that still
  matches is replaced, one that no longer matches is removed, each as its
  unit. A card that now matches, a group that loses some of its cards and a
  section that loses its last match rebuild that section (`refresh_section`),
  or the page when it is the root deck's own cards, a deferred page or the
  last match of all.
- **`_refresh_modified(col, structural_handled=False)`**: resolves the notes an
  op's mod-time watermark says changed (`consume_modified`) and
  `refresh_note()`s each one — works no matter where the edit came from. Falls
  back to a full render for bulk changes, or when nothing matches the
  watermark (undo restores old mod times).
- **`sync_external_changes(col)`**: diffs the tree's cid→deck map against the
  render snapshot and spot-applies membership changes — additions, removals,
  and moves, including our own (see *Refresh Strategy*).
- **`consume_modified` / `refresh_tree`**: thin wrappers — `consume_modified`
  scopes `ChangeTracker.consume_modified` to the rendered tree; `refresh_tree`
  triggers a full (scroll-preserving) re-render of the current tree.

**`builder.py`** — **`PageBuilder`**: owns the per-render group maps (`io_groups`,
`note_groups`: lead cid → member cids) and turns collection data into the tray's
HTML; never touches the webview. The notetype sheets its card content needs go
into the dict it was constructed with (`PageSheets.needed`).
- `expand_group_cids(cids)` — expands lead cids to full group membership (used by
  drag-drop and multiselect bulk actions).
- `unit_html(col, cid)` — the single full-HTML dispatch shared by lazy loading,
  eager rendering and targeted replaces, so a card renders identically no matter
  which path built it.
- `build_io_group` / `build_note_group` — full HTML for IO and multi-card note
  groups.
- Lazy placeholders: `_placeholder_html` (shared frame), `_card_placeholder`,
  `_group_placeholder`.
- `build_items` → `_build_cards_items` / `_build_notes_items` — the `.deck-cards`
  container of one deck's own cards, dispatched by display mode; placeholders
  normally, or full HTML up front when `RenderContext.eager` is set (see
  *Performance*). Units are wrapped in `.card-chunk` grids of `CHUNK_UNITS` each;
  a group is one unit and never split. The container carries its units' ids in
  render order (`data-units`), which the page takes as the deck's unit order (see
  *Unit order*).
- `build_section(ctx, node, full_path, depth)` — recursive collapsible deck
  section: own cards + child sections, collapse state, header counts, the "+"
  menu and Review/Force-review buttons. Under active filters, empties are hidden
  entirely and the rest forced open (a match inside a collapsed section would
  otherwise sit invisible in a height-0 body and never lazy-load).
- `build_root_header` / `state_counts_html` / `title_text`.
- A `RenderContext` dataclass bundles everything one render pass needs (`col`,
  `meta`, `today`, `filters`, `allowed`, `eager`, `collapsed`), computed once by
  the caller, so section building stays a pure function of its inputs.
  `EAGER_RENDER_LIMIT = 120` (see *Performance*).
- Shared IO helpers used by both card building and the detail overlay:
  `extract_group_io`, `io_suspended_ordinals`, `cards_state_summary`.

**`details.py`** — `build_card_detail` / `build_io_detail` / `build_note_detail`:
assemble collection data (stats, due-date text, template names, tags) into
`rendering.detail`'s HTML builders; `build_card_detail` also attaches the
single card's review-history table (last 8 revlog rows). Card and note
details embed `build_editable_fields` (the in-place editor); the note
detail's read-only fields table renders only for view mode (`view-only`).
Pure builders — `CardTray` decides when to push them into the overlay. The
two that show rendered card content take *sheets* and record its notetype
sheet there.

**`page_sheets.py`** — **`PageSheets`**: `needed` collects the notetype sheets
of card content that was built and not yet sent; `for_new_page()` turns them
into the `_cardSheets` object of a page render's script and `update_js()` into
a `setCardSheets` call naming only the sheets the page lacks or holds an older
text of. See *Card stylesheets*.

**`actions.py`** — card mutations behind the tray's menus, detail overlay, and
drag-drop; nothing here touches the webview.
- `CARD_ACTIONS` — the bridge action names routed to `apply_scheduling_action`.
- `apply_scheduling_action` — flags, suspend/unsuspend/bury/unbury/forget,
  review-now; `set_due`, `grade_now` and `reposition` prompt first.
  `grade_now` answers the cards with the rating chosen in a small dialog
  (Anki's Cards > Grade Now). Answering counts towards the deck's day, so the
  op reports a deck change and the viewer renders the page again.
- `prompt_tag_action` — prompts then bulk-adds/removes a tag, returning
  nid → [cids] for every affected note (tags show on every card of a note).
- `toggle_mark` — adds Anki's `marked` tag to the notes behind the cards, or
  removes it when every one of them has it already.
- `open_create_copy` — hands the note behind a card to Anki's Add dialog
  (`set_note`), for the deck the card is in.
- `open_export_notes` — opens Anki's Export dialog for the notes behind the
  cards ("Selected Notes").
- `prompt_change_deck`, `resolve_normal_deck` (refuses filtered/dyn decks as move
  targets), `move_cards`, `confirm_delete`.

**`filters.py`** — `FilterState` dataclass (`.active` when any filter is set) and
the per-render filter pass: `compute_allowed` (search → tag → state →
criteria, once over the whole subtree; it raises `InvalidSearch` for a search
Anki rejects, which `RenderMixin._filter_pass` handles for every caller) and
`order_cids` (per-section sort).

**`sync.py`** — **`ChangeTracker`**: what answers "what exactly changed" when
Anki's `OpChanges` only says *that* something did: two per-render snapshots,
and the cards an op of the tray's own named.
- `known_cards` (cid → deck id) and `mod_watermark`, set by `snapshot()`.
- `shown` — under active filters the cards the filters let through, which is
  what the page shows; `None` without filters (every known card).
  `snapshot()` sets it from the render's filter pass, `_refresh_filtered`
  keeps it in step, and `shows(cid)` answers from it. The title's counts and
  `CardTray.shows_card` read it instead of running the filters again.
- `name_changed(cids)` — cards the next sweep reports whatever their `mod`
  says, for an op of ours that does not stamp it (see *Refresh Strategy*).
  A full render forgets them, as it shows every card afresh.
- `diff_membership(current)` → `(added, removed, moved, previous)` — also
  adopts *current* as the new `known_cards` snapshot, so it doubles as the
  record step: our own moves/adds/removes fold in exactly like an external
  change would, and the next diff won't re-report them.
- `consume_modified(col, tree_deck_ids, notes)` — in-tree cards/notes modified
  since the last sweep (scoped via the indexed `cards.did` column), then
  advances the watermark. Notes are looked at only for an op that reports a
  note change: `notes.mod` has no index, so the look reads the whole table.

**`theme.py`** — `get_state_colors()` → CSS custom-property values for the state
colours, read from Anki's theme and injected into each page render.

**`assets.py`** — `tray_css()` / `tray_js()`, `lru_cache`'d reads of `web/tray.css`
and the concatenated, sorted `web/js/*.js` files. The JS lives as real files
(editable with proper tooling, syntax-checkable with `node --check`) rather than
Python string constants; because it's all one script, function declarations
hoist across file boundaries and only the few top-level statements (listener
registration, initial calls) are order-sensitive.

**`webview.py`** — **`TrayWebView`**, an `AnkiWebView` that accepts drops only
from in-app drag sources (see *Drag & Drop*).

### `viewer/` — the outer widget + host modes

**`widget.py`** — **`CardBrowserWidget`**, the core `QWidget`, used by both host
modes. It assembles the panels built by `layout.py` and `filter_bar.py` around
the tray and owns deck navigation, the View/Edit mode and the grid/table
toggle; the rest of its behaviour lives in three mixins (`filtering.py`,
`auto_refresh.py`, `undo.py`, below).
- **Left panel**: top-level deck `QComboBox`, the sidebar filter `QLineEdit`,
  the view/edit toggle and a refresh button, and a `SidebarTree`. The filter
  box calls `SidebarTree.filter(text)` 200 ms after the last key, or at once
  on Enter (`_filter_sidebar`).
- **Right panel**: a two-row filter toolbar, a collapsible advanced filter panel
  (built by `filter_bar.py`), and a `CardTray` webview.
- Connected via a `QSplitter`.
- Reads config (`display_mode`, `default_edit_mode`, `edit_target`) on
  construction, normalising unknown values to the documented defaults;
  `edit_target` is passed straight through to `CardTray`.

It wires signals between components: clicking a sidebar deck scrolls the tray;
clicking a sidebar search row (tag, flag, card state, note type, saved search)
puts its search in the card-search box, joined to what is there if a modifier
key is held, and applies it (`FilteringMixin.join_search`); a deck change, a refresh and closing the saved-search menu rebuild the
sidebar's search rows (`_refresh_sidebar_searches`); scrolling the tray highlights the sidebar; creating/deleting subdecks
refreshes both; the tray's `tags_changed` refreshes the sidebar's Tags section.

**`layout.py`** — the panel builders `build_deck_panel`, `build_search_row` and
`build_view_row`. Each creates one panel's controls, stores the ones the widget
needs later as attributes on it, wires their signals to the widget's handlers
and returns the panel. No behaviour lives there.

**`filtering.py`** — **`FilteringMixin`**: gathers the toolbar's state and pushes
it to the tray (`_apply_filters` is the single exit), and keeps the controls in
step with what the tray reports back. The flag and notetype combos are refilled
from the lists the tray emits. The tag combo is an `OnDemandComboBox`
(`on_demand_combo.py`): the tray's `tags_changed` only marks its rows stale, and
`_load_tag_rows` fetches `tray.deck_tags()` when the combo is next opened or
focused.

**Filter toolbar (Row 1):** card search (`QLineEdit`, Anki search syntax, 300 ms
debounce, history-fed `QCompleter`; Ctrl+F — a `QShortcut` here plus the `focus_search`
bridge for when the webview has focus — puts the cursor in it), a
saved-searches button (☆, `viewer/searches.py`), a live "N matches" label
(`match_count_updated` signal, visible only while filtering; it reads
"Invalid search" with Anki's message as its tooltip while the box holds a
query Anki rejects, see *Filtering, Sorting & Search*), and state filter
chips (`New` | `Learning` | `Due` | `Upcoming` | `Suspended` | `Buried`). A
direct filter change (chip click, sort change, "Clear all filters") stops a
pending debounce timer first, so a search-then-click can't render the page
twice. Clicking a tag pill on a card (`tagClicked` in JS → `filter_tag` bridge
command → `tag_filter_requested` signal) sets the tag combo the same way.

**Filter toolbar (Row 2):** "Filters" toggle (opens the advanced panel),
collapse-all / expand-all buttons (⊟/⊞, call `tray.set_all_collapsed`), the
active advanced filters as removable chips (`filter_bar.py::update_filter_chips`
— each chip clears just its own filter; replaced the old summary label), the
sort dropdown (10 modes) and an asc/desc direction toggle.

**`auto_refresh.py`** — **`AutoRefreshMixin`**: rebuilds the dropdown, sidebar
and tray on structural (deck / notetype) changes and after a sync (see
*Refresh Strategy* below), and the sidebar's Tags section on a change to the
tag list that touches no note (an unused tag removed), which the tray does
not report.

**`undo.py`** — **`UndoMixin`**: the undo / redo buttons, kept in step with the
collection's undo stack after every op.

**`duplicates.py`** — **`FindDuplicatesMixin`**: the find-duplicates button
(in the deck panel's button row, which has width to spare under the panel's
minimum; the filter toolbar's rows set the window's minimum width) opens
Anki's Find Duplicates dialog (`DuplicatesDialog`, Anki's class with only the click on a group
overridden). A clicked group arrives as an `nid:` search; `show_duplicates`
applies it with `set_search_query` and moves the deck dropdown to "All decks",
since the duplicates of a note can be in any deck. The dialog's "Tag
Duplicates" runs Anki's own op, which reaches the page through the op pipeline.

**`card_navigation.py`** — **`CardNavigationMixin`**: `show_card(cid)` moves
the dropdown to the card's top-level deck unless the deck on show has the
card, clears the filters (with a toast) only when they hide it, and asks the
tray to reveal it. See *Going to a card*.

**`filtered_deck.py`** — **`FilteredDeckMixin`**: `create_filtered_deck` opens
Anki's Filtered Deck dialog on the search the view runs
(`core/search.py::scoped_search`: the box's query within the deck being
shown), as the deck's first filter or its second. It is reached by Ctrl+G /
Ctrl+Alt+G (a `QShortcut` pair plus the page's `filtered_deck` bridge command,
like Ctrl+F) and from the ☆ menu. State chips, the tag filter and the ranges
are applied outside the search, so a toast says they are not part of the deck;
a query Anki rejects gets Anki's message as a toast and no dialog.

**`filter_bar.py`** — `FLAG_NAMES`; `build_filter_panel` (tag/flag/notetype
combos plus min/max ranges for ease (%), interval (days), lapses and reviews,
and a "Clear all filters" button — the notetype combo is populated from the
tray's `notetypes_updated` signal); `build_criteria` (gathers the combo/spinbox
values into the criteria dict — ease is entered as % but filtered in permille,
hence ×10); `update_filter_chips` (rebuilds the removable-chip row from the
active tag filter + criteria — each chip's click silently resets just its own
control, then re-applies filters once).

**`searches.py`** — Saved searches: named search queries persisted as a
`{name: query}` dict in the collection config (`cardBrowser_saved_searches`,
syncs with the profile). `open_saved_search_menu` builds the ☆ button's menu
(apply / Recent section / "Save current search…" / "Create filtered deck…" /
Remove submenu);
`load_saved_searches` returns them name-sorted. Search history
(`cardBrowser_search_history`, most-recent-first, deduped, max 12) is recorded
by `push_history` when a valid query is committed (Enter / focus-out) and feeds both
the menu's Recent section and the search box's completer.

**`hosts.py`**
- **`CardBrowserWindow`** — singleton `QMainWindow` wrapping the widget; cleans up
  on close.
- **`EmbeddedBrowser`** — singleton that shows/hides the widget inside `mw`'s layout.
  It hides `mw.web` and `mw.bottomWeb` while active and **re-asserts** that on the
  `deck_browser_did_render` / `overview_did_refresh` hooks (so an op-triggered
  re-render of Anki's own screen can't pop it back on top of the widget).
  `mw.bottomWeb` must be hidden with `setVisible(False)` — its `hide()` merely
  collapses the height to 1 px, and Anki re-expands it asynchronously after every
  render, which flashed the bottom toolbar back over the browser.
- A module-level `profile_will_close` hook closes the window host and tears down
  the embedded widget, so no state from the old collection survives a profile
  switch. The host singletons and their hooks remain; they no-op until reopened.
- **`open_card_browser()`** picks the host from the `mode` config key. Opened
  while Anki's main window is in its review state, it then calls the widget's
  `show_card` for the reviewer's card, as Anki's own browser opens at it.

**`style.py`** — `_QSS` (the Qt stylesheet for native widgets, palette-aware for
light/dark), the toolbar SVG icon templates, and `_svg_icon()`.

### `web/` — CSS + JS

**`tray.css`** — Uses CSS system colours (`Canvas`, `CanvasText`, `GrayText`,
`Highlight`) and `color-mix()` for automatic light/dark theming, plus
state-colour custom properties injected by Python. Key classes: `.card-frame`
(+ `.suspended`, `.state-*`, `.selected`), `.card-state-badge`, `.deck-header` /
`.deck-body` / `.deck-cards` (a deck's own cards) / `.card-chunk` (the grid; boxes of
neighbouring chunks may overlap, see *Interlock*), `.card-actions`, `.card-menu`,
`.note-group` / `.note-fields-table`, `.header-plus-btn` / `.plus-menu`,
`#overlay` / `#overlay-card`, `#selection-bar`, and `body.view-mode` (hides
edit-only elements).

**`js/`** — numbered files, concatenated in name order by `assets.tray_js()` into
one script (see `assets.py` above):
- **`10_mode_menus.js`** — edit/view mode toggle (`setEditMode`), card/deck 3-dot
  menus (`toggleMenu`, `cardAction`, `editCard`, `deleteCard`).
- **`20_overlay.js`** — detail overlay: `expandCard` / `expandNoteGroup` open it
  (unless the click was a selection gesture — see *Multiselect*), `showCardDetail`
  swaps or directionally slides in the new content, `overlayNav` steps through
  the page's units (see *Unit order*), `closeOverlay` (Escape when nothing is selected), the note-group
  card-preview dropdown and per-card expand/collapse.
- **`30_sections.js`** — header "+" dropdown, animated section collapse/expand,
  scroll-spy (`IntersectionObserver` reporting the topmost visible section).
- **`35_units.js`** — the page's unit order: for each unit container, the ids of
  its units in render order, taken from `data-units` (`adoptUnitLists`) and kept
  right by `forgetUnit` / `moveUnitId`. `unitIds`, `unitStep`, `unitRange` and
  `hasUnit` answer questions of order and membership without the nodes; `unitEl`
  and `_detailUnits` give the nodes of units that have one, and `shapeEl` is the
  one way from an id to its node. `scrollToUnit(id)` is the one way to bring a
  unit into view by its id. See *Unit order*.
- **`40_lazy.js`** — a second `IntersectionObserver` (400 px margin) batches
  `data-lazy` keys and requests renders via `pycmd('lazy_load:…')`; a bridge-race
  retry and a periodic rescue sweep keep placeholders from sticking; `fillCards` /
  `fillNoteCards` inject the results. A third observer requests deferred sections
  on approach; `mountSection` swaps the container Python sends in for the one
  the section has (`sectionCards`): the empty one, or cards sent before.
- **`42_card_sheets.js`** — `setCardSheets` adds or replaces a notetype's
  `<style>` in `#card-sheets`, keeping notetype-id order; `scopedSheetText`
  rebuilds the notetype's CSS so that it applies inside that notetype's card
  sides only. Runs once at load for the sheets baked into the page
  (`_cardSheets`), ahead of the first grid layout.
- **`45_search.js`** — search UX: `highlightMatches` wraps the search's
  plain-text terms in `<mark class="search-hit">` inside `.card-content`
  (text-node splitting only, so card markup is never re-parsed; re-run by lazy
  fills and targeted replaces). The terms arrive as `_searchPatterns`, regex
  sources baked into the page by `_render_page`, none for a search without
  plain-text terms. Ctrl/Cmd+F and `/` send
  `focus_search:` so the Qt toolbar focuses the search box.
- **`48_interlock.js`** — makes a deck's chunks look like one dense grid: each
  chunk starts where the holes of the chunk before it start and is packed
  around spacers that stand where the earlier cards are. A chunk the browser
  packs anew is reported with `chunkChanged`: by `layoutGrid` when it measures
  a unit of the chunk, and by `placeUnit` and `_removeUnit`, which change a
  chunk's units and no measurement. `dropEmptyChunk` reports the chunk that
  lost its predecessor (`chunkSeamChanged`), and `50_grid.js` that no
  arrangement is worth keeping (`chunksRemeasured`, with the layout of every
  chunk; `dropInterlocks` at once when the window's width changes, ahead of
  that layout). See *Interlock*.
- **`50_grid.js`** — variable-width grid layout: measures cards and assigns
  row/column spans so tall content spans extra columns, never more than the
  grid has. Works on one `.card-chunk` at a time. A unit is measured once: it
  keeps its spans in its inline style and, in `data-measured-width`, the chunk
  width they were measured at, and `layoutGrid` measures only the units without
  a record for the current width. New elements from Python have none; an image
  load and `unitResized` (a note group showing or hiding its cards) drop one
  unit's; a density change (`remeasureAllGrids`) and a late web font drop them
  all; a resize changes the width the records are compared with. Code that
  resizes a unit in place in any other way has to call `unitResized`. The
  file's header has the full list. Packing is the browser's; what happens at
  the seam between two chunks is `48_interlock.js`.
- **`55_chunks.js`** — keeps chunks bounded as units come and go between Python
  builds: `placeUnit` inserts a unit and splits a chunk that outgrows twice
  `CHUNK_UNITS`, `dropEmptyChunk` removes one that ran empty. Short chunks are left
  alone (refilling them would move cards the user did not touch) until the next
  section or full build makes even ones.
- **`60_dnd.js`** — drag & drop: delegated listeners so units rebuilt by targeted
  refreshes keep working; dragging a selected unit drags the whole selection (see
  *Multiselect*); external drags are refused so a drop can never navigate the page.
- **`70_select.js`** — multiselect: `toggleSelect`, `_selectRangeTo` (shift-click
  range) and `selectAll` (both from the unit order), `invertSelection`,
  `selectNotes` (sends `select_notes:<ids>`; Python answers with
  `selectUnits`), `clearSelection`, `updateSelectionBar`, `selectionAction`
  (sends `bulk:<action>:<ids>`). See *Multiselect*.
- **`75_keyboard.js`** — the single place every keyboard binding lives: one
  document-level keydown listener dispatches through a declarative `KEYMAP`
  (each binding names its contexts — typing/help/overlay/grid); owns the grid
  focus ring (`_kbFocusId`; left/right follow the unit order, up/down go by
  position on screen; single-key actions routed through the bulk path) and renders the `?` cheat-sheet from the same table so it
  can't drift.
- **`80_updates.js`** — targeted DOM updates: `_cardEl`/`_groupEl` give
  `replaceCard`/`removeCard` and `replaceGroup`/`removeGroup` separate,
  card-shaped vs. group-shaped lookups, so a card op can't tear out a whole
  note group whose lead shares the cid; removing a unit purges it from the
  JS selection set and updates the selection bar; `replaceSection` re-applies
  the live selection to the rebuilt subtree (`_reapplySelection`, see
  `70_select.js`); `moveUnit` moves a unit to another section, in the unit
  order and then its element into that section's chunk (silent cross-section
  moves — see *Drag & Drop*); `replaceSection` adopts the rebuilt section's
  unit lists and removing a unit drops it from its list;
  plus `updateHeaderCounts` and section-anchored scroll save/restore.
- **`90_toast.js`** — `showToast`: transient in-page action feedback
  (bottom-center pill, auto-hides), evaled from op success callbacks, and
  shown on load when the page was rendered with an `_initialToast`. While
  the selection bar is open the toast sits above it (CSS, from the bar height
  that `updateSelectionBar` measures).

## Refresh Strategy

The browser keeps itself in sync without full page reloads wherever possible.

- **One op-driven pipeline serves every mutation.** The add-on's own mutations
  (suspend, review-now, delete, scheduling, bulk actions, drag-drop moves) all
  run through `CollectionOp` (`tray/actions.py::_start_op`) — exactly like
  edits from Anki's own Browser, Add Cards, undo, or other add-ons — so both
  fire `operation_did_execute` and there's no separate "our own mutations"
  path to keep in sync. As a bonus, our own ops get native undo entries for
  free; success feedback is an in-page toast (`showToast`, evaled from the
  op's success callback — see `web/js/90_toast.js`) rather than Anki's native
  tooltip window, which looks foreign over the styled grid. Anki runs the
  success callback and then fires the hook, so a render answering the op
  replaces the page that toast went to. An op's feedback therefore goes
  through `CardTray.show_op_toast`, which also keeps the message in
  `_op_toast`; `_render_page`, the one place a page is replaced, bakes a
  kept message into the new page (`_initialToast`) and drops it, and the
  tray's handler drops it once it has answered an op without a render, so a
  later render does not repeat it. A deck or notetype change is the viewer's
  to render: the tray's handler, which runs first, leaves the message for
  that render. `show_toast` stays for messages no op hook follows. Two
  handlers are registered on the hook, split by what changed:
  - `CardBrowserWidget._on_operation_did_execute` (`viewer/auto_refresh.py`) handles
    `changes.deck` / `changes.notetype` — repopulates the deck dropdown and
    fully re-renders (renames keep ids but change labels/templates).
  - `CardTray._on_operation_did_execute` (`tray/tray.py`) handles everything
    else (`changes.card` / `changes.note` / `changes.study_queues`).
    `OpChanges` only says *that* something changed (boolean flags, no ids), so
    the tray keeps two snapshots per render to work out *what*
    changed (`tray/sync.py::ChangeTracker`): a **`cid → deck id` map** (membership)
    and a **`mod`-time watermark** (content; queried over the rendered tree via the
    indexed `cards.did` column, not a whole-table scan). It runs, in order:
    1. not visible → defer a full refresh to the next `showEvent`;
    2. `sync_external_changes()` → diff the membership map: sections that
       gained new cards are rebuilt in place, moved units have their rendered
       element *relocated* into the target section (`moveUnit`, anchored at
       the render-order position — no rebuild, no flash), removed cards are
       dropped from the DOM. Falls back to one full re-render for bulk
       changes (>40), active filters, removals touching a rendered group or
       partial-group moves (a group moving whole travels as one unit), or
       adds/move targets in the root deck's own card area;
    3. unless membership was already fully re-rendered, `changes.card` /
       `changes.note` → `_refresh_modified()`: ask the watermark which
       cards (and, for `changes.note`, notes) actually changed and `refresh_note()` each one in place —
       this works no matter where the edit came from. If nothing matches the
       watermark (undo restores old mod times) or the change is bulk-sized,
       fall back to a full re-render;
    4. `_refresh_open_detail()` re-pushes the open detail overlay so it can't
       go stale from an action that changed its unit, closing it if the unit
       vanished — it leaves an open inline edit form (`_open_detail = ("edit",
       cid)`) alone rather than clobbering unsaved DOM-only text;
    5. `_emit_filter_options()` (`tray/render.py::RenderMixin`) keeps the
       toolbar's dropdowns in step with whichever the op touched, instead of
       only on the next deck change: a card change re-fetches the tree's flags
       and emits `flags_updated`; a note change re-fetches its notetypes
       (`notetypes_updated`) and emits `tags_changed`, which marks the tag
       dropdown stale so that it re-reads the tags when next opened (tags are
       never read as part of a refresh).
    The whole handler is wrapped so any targeted-refresh edge case converges to a
    full (scroll-preserving) re-render instead of leaving a stale view.
- **Deferred sections.** Above `SECTION_DEFER_LIMIT` visible cards a render
  ships every section's own cards as an empty container, and the page asks for
  them as the section nears the viewport (`mount_section` → `_mount_section` →
  `mountSection`). The root deck's own cards are not a section: they are all
  on the page from the start, as placeholders. Ops go through the same
  pipeline as on any other page. What differs is that a deck's units may not
  be on the page, and Python knows which are: `_mounted` holds the decks
  whose cards it has sent since the render (the root's included), and
  `_has_cards_of(deck_id)` is the question every step asks:
  - a changed card of a mounted deck is replaced in place; one of an
    unmounted deck is not built at all, since its section is built from the
    collection when it mounts. Header counts and the title are updated
    either way;
  - a unit moves as a node (`moveUnit`) only between two mounted decks. Moved
    into an unmounted deck it is removed from the page; moved out of one it
    has no node, so the target is treated like a section that gained a card;
  - a section that gained a card is not rebuilt (`replaceSection` would bring
    every subsection along with its cards mounted): `refresh_section` sends
    the deck's own cards again if they are mounted, and nothing otherwise;
  - under active filters a changed card is replaced or removed in place as
    on any page (`_refresh_filtered`); where that needs a section rebuilt,
    the page is rendered again.

  Table view is the one mode whose ops are answered with a full render: its
  rows are not card frames, and it is built from metadata alone.
- **Sync** (`sync_did_finish`) → full refresh. Synced changes carry their original
  remote mod times, so the watermark can't see them.
- **Embedded mode** additionally re-hides Anki's content on
  `deck_browser_did_render` / `overview_did_refresh` so an op-driven re-render of
  Anki's own screen can't cover the widget.

All targeted refreshes preserve scroll position exactly. Full re-renders restore a
**section-anchored** scroll position: raw pixel offsets are meaningless across a
re-render (cards lazy-load at variable heights), so JS reports the deck section at
the viewport top plus the pixel depth into it (`scroll:<deckId>:<depth>`), and
`restoreScroll` re-measures that section's live position after the render. Only an
actual top-level deck change resets to the top.

## Card Stylesheets

Anki's renderer returns a card's side as `<style>` + the notetype's CSS +
the side's HTML. The tray shows the side without that prefix
(`rendering/card_sheets.py`) and keeps one `<style data-notetype="…">` per
notetype in the page's `#card-sheets` element, placed right after the tray's
own stylesheet so that a notetype's rule still wins a tie with a tray rule.

- **Who sends it.** Whatever builds card content records the notetype's sheet
  in `PageSheets.needed`. A page render bakes the recorded sheets into its
  script as `_cardSheets` (eager renders; a lazy page starts with none). Every
  later push of card content goes through `RenderMixin._eval_card_html`, which
  first sends `setCardSheets({notetype id: css})` for the sheets the page
  lacks. A sheet therefore crosses the bridge once per page, not once per
  card, and `setCardSheets` is the one place that turns CSS text into a
  `<style>`.
- **Notetype edits.** A notetype op makes the viewer render the page again,
  and a new page starts with no sheets, so it gets the current ones.
  `PageSheets` also compares the CSS text, not just the id: if a sheet changed
  without a render, the next content sent for that notetype replaces the
  `<style>` in place, restyling the cards already shown.
- **Scoped to the notetype's cards.** Every rendered side is wrapped in
  `<div class="card-side" data-notetype="…">`. `scopedSheetText` gives that
  element the custom property `--cb-notetype` and puts the sheet's rules in
  `@container style(--cb-notetype: …) { … }`, a query that holds only for
  elements inside such a side. A notetype's rule therefore cannot match
  another notetype's cards or the tray's own elements, and the side element
  itself is not matched either. The selectors are not rewritten: each keeps
  its specificity and its place in the cascade, and may name an ancestor
  outside the card (`.nightMode .cloze` works through the class Anki puts on
  `<body>`). No element in the tray has the reviewer's `card` class, so a
  `.card` rule matches nothing, as before.
- **Rules for the page.** A rule whose selector matches `<html>` or `<body>`
  (`:root { --accent: … }`, `body { font-family: … }`) would style nothing
  inside the query. It is repeated for the side element, at no specificity
  (top-level rules only, not one inside `@media`).
  `.card-side` is `display: contents`, so what is inherited (fonts, colours,
  custom properties) reaches the content as it would from the page, and
  margins, backgrounds and sizes meant for a page have no effect.
- **How the text is rebuilt.** The CSS is not wrapped as text: a stray `}`
  would close the wrapper and `@import` is only valid first. The browser
  parses it in a document that is never shown
  (`document.implementation.createHTMLDocument`), and the new sheet is put
  together from the parsed rules: `@import` and `@namespace` first, the rest
  inside the query. `@font-face` and `@keyframes` stay global by nature, and
  so does whatever an `@import` brings in.
- **What is not scoped.** A `<style>` element inside a card template is still
  page-wide. Raw field HTML that the tray lays out itself (the notes-mode
  field table, the field editor, the Image Occlusion view) is not a card side
  and gets no notetype CSS.
- **Engine support.** Style queries on custom properties need Chromium 111.
  Anki 24.x ships Qt 6.6 (Chromium 112). On an older engine the query never
  holds and cards show without their notetype's CSS.
- **Sanitising.** The sides go through `sanitize_card_html`. Sheet text
  reaches the page only as a JS string: in the page's script with every `<`
  written as `\u003c`, so that it can neither end the `<script>` element nor
  open a comment in it, and as the argument of an eval.

## Communication Patterns

### Python → JavaScript
- `stdHtml(html)` — full page render (deck change, filter change). Queued JS evals
  run after the DOM is ready.
- `eval(js)` — targeted updates: `setCardSheets`, `fillCards`, `fillNoteCards`, `fillCardPreview`,
  `replaceCard`, `replaceGroup`, `replaceSection`, `removeCard`, `removeGroup`,
  `moveUnit`, `updateHeaderCounts`, `setEditMode`, `scrollToSection`,
  `restoreScroll`, `showCardDetail`, `closeOverlay`, `clearSelection`,
  `showToast`, `selectUnits`, `setDensity`, `mountSection`, `focusDetailFields`,
  `toggleKbHelp`.
- View state set before the first render (`edit_mode`, `set_density`) is not
  evaled: the webview then holds a blank document without the tray's script,
  and an eval is only queued while a load is pending. `CardTray._sync_page`
  skips the push and `_render_page` bakes the state into the page.

### JavaScript → Python (`pycmd('action:payload')`, dispatched by `_on_bridge_cmd`)

| Command | Payload | Effect |
|---|---|---|
| `scroll` | `deck_id:depth` | Stores the section-anchored scroll position (`deck_id` 0 = raw offset) |
| `visible_section` | deck_id | Emits signal → sidebar highlights deck |
| `filter_tag` | tag | A clicked tag pill → emits `tag_filter_requested` → viewer sets the tag filter combo |
| `focus_search` | `1` | Ctrl/Cmd+F or `/` in the grid → emits `search_focus_requested` → viewer focuses the search box |
| `filtered_deck` | `1` or `2` | Ctrl/Cmd+G in the grid (`2` with Alt) → emits `filtered_deck_requested` → viewer opens Anki's Filtered Deck dialog on the current search, as the first or second filter |
| `clear_filters` | `1` | Empty-state "Clear all filters" button → emits `clear_filters_requested` → viewer resets every filter control |
| `set_collapsed` | `deck_id:0/1` | Records a section's explicit collapse state and persists it to the collection config |
| `sort` | sort_key | A table column header was clicked → emits `sort_requested` → viewer sets the sort (or flips direction) |
| `reveal_card` | cid | The page mounted the deferred section a reveal was waiting for → `reveal_card` again, now that the card's unit is known |
| `mount_section` | deck_id | Deferred-mode: serve one section's cards container on approach → `mountSection()` swaps it in for the empty one. Python sends the same call unasked when a mounted section's cards have to be built again |
| `lazy_load` | cids | Renders cards/groups and injects via `fillCards()` |
| `lazy_load_note_cards` | cids | Renders a note group's individual cards |
| `preview_card` | cid | Renders a card's answer into the overlay preview |
| `card_detail` | cid | Builds the detail overlay for a card / IO group (dispatches to the note-group detail instead when `cid` is a group lead); answers with `showCardDetail(html, id, isRefresh)` |
| `note_detail` | lead cid | Builds the detail overlay for a note group (fields, card-preview select, stats) |
| `detail_closed` | `1` | JS closed the overlay — stop pushing detail refreshes |
| `save_note` | `<json {nid, unit, fields}>` | Inline editor Save: validates the field count against the note's current notetype, then runs `update_note` as an op; success toasts "Saved" and swaps back to the read view |
| `move_cards` | `deck_id:cids` | Drag-and-drop: moves the unit(s) to the deck (group leads expand to their members; dragging a selected unit moves the whole selection) — see *Drag & Drop* |
| `select_notes` | lead cids | Selection bar "Select notes": answers with `selectUnits(ids)`, every card of the selected units' notes; the page adds the ones that are its visible units |
| `bulk` | `action:lead cids` | Multiselect bar / keyboard: applies *action* (incl. `find_replace`, `change_notetype`) to the selection (leads expand to group members) — see *Multiselect* |
| `review_due_deck` | deck_id | Opens Anki's reviewer for that deck |
| `force_review_deck` | deck_id | Confirms, sets all cards due today, starts review |
| `add_card` | deck_id | Opens Anki's Add Cards dialog for that deck |
| `edit_card` | cid | Explicit ✎ buttons on card frames. Obeys `edit_target`: `"browser"` (default) opens Anki's Browser filtered to that card; `"inline"` pushes the inline field editor into the overlay instead (IO notes always go to the Browser) |
| `add_subdeck` / `add_sibling_subdeck` | deck_id | Prompts for a name, creates the subdeck |
| `rename_deck` | deck_id | Prompts for a new name, renames the deck and its subdecks |
| `delete_deck` | deck_id | Deletes an empty deck (after confirmation) |
| `export_deck` | deck_id | Opens Anki's Export dialog with the deck chosen |
| `suspend` / `unsuspend` / `review_now` / `bury` / `unbury` / `forget` | cids | Scheduling/state action on the card(s) + targeted refresh |
| `flag_0` … `flag_7` | cids | Set the flag on the card(s) (`flag_0` clears) + targeted refresh |
| `set_due` / `reposition` | cids | Prompt, then set due date / reposition new card(s) |
| `grade_now` | cids | Prompt for a rating, then answer the card(s) with it; the viewer re-renders (the op reports a deck change) |
| `add_tag` / `remove_tag` | cids | Prompt, then add/remove a tag on the note(s); refreshes each note |
| `toggle_mark` | cids | Mark the note(s) with Anki's `marked` tag, or unmark them when all are marked; refreshes each note |
| `change_deck` | cids | Prompt for a deck and move the card(s); re-renders the tree |
| `change_notetype` | cids | Opens Anki's Change Notetype dialog for the card(s)' notes |
| `create_copy` | cids | Opens Anki's Add dialog filled in from the first card's note (fields, tags, notetype) for that card's deck; nothing is added until its Add |
| `export_notes` | cids | Opens Anki's Export dialog for the notes behind the card(s); from the keyboard it arrives as a `bulk` action and leaves the selection in place |
| `delete_card` | cids | Deletes card(s)/note (after confirmation) and removes from the DOM |

## Filtering, Sorting & Search

The toolbar provides three composable levels of filtering. The filter pass runs
**once over the whole subtree** per render (`tray/filters.py::compute_allowed`);
each deck section then intersects its own card ids against the allowed set and
sorts them (`order_cids`), so the hierarchy is preserved with no per-section SQL.
Sections a filter empties are hidden; the header title shows `(filtered / total)`
when any filter is active, and the tray also emits
`match_count_updated(visible, total, active)` so the toolbar shows "N matches"
right next to the search box. A filter set that matches nothing renders an
in-page empty state (`rendering.build_empty_state`) whose "Clear all filters"
button routes back to the toolbar via the `clear_filters` bridge command.
The search's plain-text terms are highlighted in the rendered cards
(`web/js/45_search.js`, patterns baked into the page as `_searchPatterns`).

### Search

There is one search path: whatever is in the search box is **Anki search
syntax**, parsed and run by the collection (`core/search.py::find_cards`), so
a query means here what it means in Anki's browser: `dog cat` is two terms,
`"dog cat"` a phrase, `front:dog`, `tag:`, `is:`, `prop:`, `re:`, `-`, `or` and
brackets all work, and a plain word follows Anki's rules for case, accents and
markup in fields. Nothing is matched in Python.

- **Scope.** `find_cards` joins the query to a `deck:` node for the deck whose
  cards are being filtered (`scoped_search`, which is also the string handed
  to Anki's Filtered Deck dialog; `col.build_search_string`, so the deck name is
  escaped by Anki and an `or` in the query cannot escape the deck). The scope
  is the deck on show for a full render and the section's own deck for a
  section refresh or mount, so the cost follows the deck, not the collection.
  Callers intersect the result with the cards they show. `did:` is not used:
  in Anki 25.09 every term after it is ignored.
- **The other filters** (tag combo, state chips, criteria) stay predicates
  over the metadata the render already holds, applied after the search in
  `compute_allowed`. They are not folded into the query because the state
  chips use this browser's own classification (`card_state_from_meta`, the
  one behind the card badges and header counts), which Anki's `is:` terms do
  not reproduce.
- **A query Anki rejects** never reaches a render. `CardTray.set_filters`
  parses it first (`check_search`); on failure it emits `search_failed(message)`
  with Anki's own message, keeps the previous search, applies whatever else
  changed and leaves the page alone if nothing did. Anki compiles a regex only
  when a card first reaches it, so `re:[` passes the parse and fails when run:
  `RenderMixin._filter_pass`, which every filter pass goes through, then falls
  back to the previous search (`_search_fallback`) and emits the same signal.
  The viewer shows "Invalid search" where the match count goes, with the
  message as tooltip, and toasts the message when the query is entered; an
  invalid query is not added to the history.
- **Highlighting** marks the query's plain-text terms only: those without a
  keyword or field name and not negated (`tag:x -dog cat` marks "cat").
  `core/search.py::highlight_patterns` reads them from the string Anki
  normalises the query to and turns Anki's wildcards into regex. The marks
  are a reading aid, not a record of what Anki matched.
- **From code**: `FilteringMixin.set_search_query(query)` is the one entry
  point for "show the cards matching this Anki query in the current view". It
  puts the query in the box and applies it at once; the saved-search menu
  uses it, and so should anything else that searches.
  `FilteringMixin.join_search(query, join, negate)` is the same for a query
  that is to be joined to the one in the box, and is what the sidebar's rows
  (`search_requested`) call. `core/search.py::combine_searches` works out the
  result with `col.join_searches` / `col.replace_in_search_node`, as Anki's
  sidebar does; if Anki rejects it (the box holds a query it cannot parse)
  the box and the results stay, and the message is shown as for an entered
  query.
- **Cost** at 35,000 cards in one deck (Anki 25.09, `tests/synthetic_deck.py`):
  a plain word 115 ms, a negated word 128 ms, `re:` 96 ms, `is:due` 6 ms,
  `tag:` 288 ms. The search runs on the UI thread once per applied change,
  300 ms after the last keystroke.

```
card_ids (whole subtree, once per render)
  ├── Search           core.search.find_cards(col, query, deck_id)   Anki's engine, within the deck
  ├── Tag filter       filter_cards_by_tag(col, cids, tag)
  ├── State filter     filter_cards_by_states(meta, today, chips)  New | Learning | Due | Upcoming | Suspended | Buried
  └── Criteria filter  filter_cards_by_criteria(meta, criteria)    flag, notetype, ease/interval/lapse/review ranges
card_ids (per deck section)
  └── Sort             sort_cards(cids, meta, today, key, reverse)  10 modes
```

### Available Sort Modes

| Sort Key | Column(s) | Order (ascending) |
|---|---|---|
| `deck` | (original) | Default deck order |
| `due` | `cards.due` | Soonest due first; new cards last |
| `state` | `STATE_PRIORITY` | Most urgent first |
| `sort_field` | `notes.sfld` | Alphabetical A→Z |
| `ease` | `cards.factor` | Low → high (struggling first) |
| `interval` | `cards.ivl` | Short → long |
| `lapses` | `cards.lapses` | Most failed first |
| `reps` | `cards.reps` | Most reviewed first |
| `created` | `cards.id` | Newest first |
| `modified` | `cards.mod` | Recently changed first |

The asc/desc toggle reverses any mode.

## Display Modes

`display_mode` selects how the tray builds each section:
- **`cards`** — every card is its own frame.
- **`notes`** — cards are grouped by note. Single-card notes look like cards mode;
  multi-card notes render as a note group (`data-group-lead`) with a field table, an
  aggregate state badge, and an expandable per-card list. IO notes always render as
  a single grouped card. Section/title headers show both note and card counts.

## View / Edit Modes

Toggled by the eye/pencil button (defaults to **Edit**, set by `default_edit_mode`):
- **View mode** (read-only): the per-card edit pencil, the 3-dot action menu, and
  the deck "+" buttons are hidden via CSS (`body.view-mode`); `cardAction`/
  `deleteCard` also early-return when not in edit mode. The otherwise-empty root
  header bar collapses. Multiselect and drag-drop are edit-mode-only gestures.
- **Edit mode** (default): the edit pencil (Anki's Browser or the inline field
  editor, per `edit_target`), the full card/group action menu (flag, tags,
  change deck, scheduling, delete…), the deck "+" menus (add / rename /
  delete), multiselect and drag-drop are all exposed.

The mode flows `CardBrowserWidget._on_mode_toggled()` (`viewer/widget.py`) →
`CardTray.edit_mode` (→ `setEditMode()` in JS, which also clears any active
selection) and `SidebarTree.edit_mode` (`sidebar/tree.py`, gates the context menu and card drops).

## Detail Overlay

Clicking any card or group opens a full inspector overlay instead of a plain
enlarged view. JS sends `card_detail` / `note_detail`; Python builds the whole
overlay body (`tray/details.py` + `rendering/detail.py::build_detail_html`) and
answers with `showCardDetail(html, id, isRefresh)` — op-driven re-pushes carry
`isRefresh=true`, and JS drops one whose id no longer matches the shown
overlay, so a refresh racing the close animation can't reopen it. The overlay
card is sized `min(920px, 92vw)` — noticeably larger than the inline card
frames — so field tables and stats have room without wrapping awkwardly. The
overlay's chrome — the close button and the prev/next nav arrows — is static
shell HTML written once by `tray/render.py::_render_page` (`#overlay-card` is
a fixed, non-scrolling flex column; only `#overlay-card-content` inside it
scrolls), not part of the per-detail HTML, so it can't be scrolled away or
duplicated by a refresh.

- **Header** — flag dot, deck path, state badge, notetype · template line, tags.
- **Action bar** (edit mode only) — edit, flag swatches, suspend/bury, review
  now, set due, grade now, forget, reposition (new cards), add tag, change
  deck, delete.
  Actions go through the same bridge commands as the card menus; the tray
  tracks the open overlay (`_open_detail`) and the op pipeline's
  `_refresh_open_detail` pushes a refreshed detail after each action (marked
  `isRefresh` so a push racing the close animation is dropped, not reopened),
  so the overlay always reflects the card's current state.
- **Content** — single cards get a Question/Answer toggle; IO groups get the
  masked image; note groups get the field table plus a per-card preview select.
- **Stats grid** — due (date + countdown), interval, ease, reviews, lapses,
  created, modified (group details show card/state counts instead).
- **Review history** — single-card details append a table of the card's last
  8 revlog entries (when, kind, rating, interval, time taken), newest first
  (`rendering/detail.py::build_revlog_table`); IO/note-group details omit it.
- **Navigation** — edge arrows or ←/→ step through the page's units in order
  (`overlayNav`, from the unit order: the unit stepped to needs no node); the overlay content slides left or right in the travel
  direction (`showCardDetail` in `web/js/20_overlay.js`) instead of swapping
  instantly, so stepping through a deck reads as continuous motion rather than a
  jump-cut.

**In-place field editing** — the detail view *is* the edit surface: every
card/note detail embeds a `#detail-fields` section (`rendering/detail.py::
build_editable_fields`, edit mode only) — in a card detail as the Fields
tab of the Question/Answer toggle (one pane at a time, so render and raw
fields never duplicate each other; for cloze/templated notetypes the two
genuinely differ), in a note detail as the content itself. One
contenteditable block per field, inside the same popup as the action bar,
stats and history. Typing marks the section dirty: the Revert/Save bar
appears, and refresh pushes back off (`showCardDetail` drops `isRefresh`
pushes while dirty) so an op landing mid-edit can't wipe the DOM-only text.
Save (`saveNoteEdit()`, or Ctrl+Enter) sends `save_note:<json>`; the success
path re-pushes the same detail with the saved content. Revert re-requests
the detail; Escape steps out of the field first, then closes. The overlay's
✎ Edit button is pure client-side (`focusDetailFields()` — scrolls to and
focuses the first field). The explicit ✎ pencils on card frames (`editCard`
→ `edit_card` → `_on_edit_card`) obey the `edit_target` config: `"inline"`
opens the detail popup pre-focused on the fields, `"browser"` (default)
opens Anki's Browser. IO notes always go to the Browser — their fields hold
occlusion JSON a free-form editor would corrupt (their detail's Edit button
routes to `editCard` too).

A full re-render resets the overlay; `detail_closed` from JS clears the state.

## Multiselect

While in edit mode, Ctrl/Cmd-click toggles a card frame or note group into a
selection instead of opening the detail overlay; Shift-click selects the
contiguous range of units from the last toggled one; once any unit is
selected, **plain clicks also toggle membership** rather than opening the
overlay, so the grid becomes select-first for the rest of the gesture. **Ctrl/
Cmd+A** (`selectAll()`, `web/js/70_select.js`) selects every *visible*
unit — not-yet-loaded lazy placeholders included, but skipping units inside a
collapsed section (`.deck-body.collapsed`) so the selection matches what the
user can see — and is ignored while the overlay is open or a form control is
focused. **Ctrl/Cmd+Alt+S** or the bar's "Invert selection"
(`invertSelection()`) swaps selected and unselected over the same visible
units. The bar's "Select notes" (`selectNotes()`) adds the other cards of the
selected cards' notes: the page cannot tell which cards share a note, so it
asks Python (`select_notes`), which answers with all of those notes' cards,
and `selectUnits()` keeps the ones that are visible units here. Ranges,
select-all and these two take their ids from the unit order (see *Unit
order*) and then mark whichever of those units have a node. Selection ids are
unit ids (a node's `data-cid`, `data-group-lead`, or `data-lazy`), tracked
client-side in `web/js/70_select.js`.

A fixed bottom bar (`rendering.build_selection_bar()`, injected once per page by
`tray/render.py::_render_page`) shows the selection count and buttons for flag
(0–7), suspend, unsuspend, bury, change-deck, add-tag, and delete, then the
buttons that change the selection itself: invert, select notes, and close.
Every action button calls `selectionAction()`, which sends
`pycmd('bulk:<action>:<lead cids>')` — the selected units' own ids, not their
expanded members. The bar is never wider than the window: its buttons wrap
onto further rows. While it is open, `body.selection-open` adds bottom padding
to the page, as much as the bar is measured to cover, so the fixed bar can't
cover the last grid row.

`CardTray._on_bulk_action` (`tray/card_commands.py`) handles it:
- expands each lead to its full IO/note-group membership
  (`PageBuilder.expand_group_cids`);
- `change_deck` / `delete` / `add_tag` / `remove_tag` prompt (via `tray/actions.py`,
  the same helpers the single-card menus use) then apply; `toggle_mark` uses
  its helper there without a prompt;
- any other action (`flag_N`, suspend, unsuspend, bury, unbury, forget,
  `grade_now` from Ctrl+Shift+G, …) goes through
  `actions.apply_scheduling_action`;
- every action runs its own `CollectionOp`; the refresh comes solely from the
  op pipeline (see *Refresh Strategy*) — there is no bulk-specific refresh path;
- `eval`s `clearSelection()` once an op actually started — a cancelled prompt
  leaves the selection untouched.

Dragging a unit that's part of the current selection drags the **whole
selection** (`web/js/60_dnd.js` checks `_selected` before falling back to just
the dragged unit), so a multi-select drop moves every selected unit through the
same `move_cards` bridge command as a single-card drag (see *Drag & Drop*).

Selection is cleared by: **Esc** (only when the detail overlay isn't already
open — Esc closes the overlay first if one is showing); **leaving edit mode**
(`setEditMode(false)` calls `clearSelection()`); and after a bulk action or a
drag-drop move actually starts an op. Targeted DOM updates keep the live
selection in step with whatever the op pipeline rebuilds: `replaceCard`/
`replaceGroup` (`web/js/80_updates.js`) re-apply `.selected` to the new
element when its id was selected; `replaceSection` re-applies it across the
whole rebuilt subtree (`_reapplySelection`, `web/js/70_select.js`); a
placeholder that fills in via `fillCards` (`web/js/40_lazy.js`) does the same
for its unit; and `removeCard`/`removeGroup` purge a deleted/moved-out id from
the selection and refresh the selection bar — so a targeted refresh can never
silently leave the selection stale.

## Unit order

A *unit* is what one grid cell or table row stands for: a card, a note group or
an image-occlusion group, named by its lead card id. Which units the page has,
and in what order, is data the page holds beside the DOM (`web/js/35_units.js`),
so that nothing that depends on order or membership needs a node per card.

- **Where it comes from.** Python writes the ids of a container's units, in
  render order, into `data-units` on the container: `.deck-cards`
  (`PageBuilder.build_items`) and the table body (`rendering/table.py`). They
  come from the same list the unit HTML is built from. `adoptUnitLists` takes
  them over whenever a container enters the page (page load, `replaceSection`,
  `mountSection`) and empties the attribute, which stays as the mark of a unit
  container. A deferred section's empty container has no `data-units` and so no
  units until its replacement arrives.
- **What keeps it right.** A full render starts from fresh lists. Between
  renders, `removeCard` / `removeGroup` drop the unit (`forgetUnit`) and
  `moveUnit` moves it in the lists first (`moveUnitId`) and places the node by
  the result. Filling or replacing a unit keeps its id, and splitting or
  dropping a chunk is layout only: neither touches a list.
- **Page order** is the containers in document order, each with its list. A
  container inside a collapsed section is skipped where only visible units count.
- **Who reads it.** `overlayNav` (previous / next), `_selectRangeTo` and
  `selectAll`, the keyboard's left/right step, and its check that the focused
  unit is still on the page.
- **What still needs a node.** Marking a unit (`.selected`, `.kb-focus`) and
  scrolling it into view; moving the focus ring up or down and placing it for
  the first time, which go by position on screen; toggling one unit's selection
  and the suspend / bury toggle keys, which act on the focused unit's node.
  `unitEl` and `_detailUnits` serve these and only see units in the document.
- **Going to a card.** `revealUnit(deckId, unitId, cardId)` (`75_keyboard.js`,
  sent by `CardTray.reveal_card`) opens the collapsed sections around the
  deck's body (`expandSectionPath`, shared with `scrollToSection`), scrolls
  with `scrollToUnit` (`35_units.js`) and puts the focus ring on the unit.
  Python names the unit (`PageBuilder.unit_of`: a grouped card's lead), since
  the page's lists hold units, not the cards inside a group. In deferred mode
  a section's groups are only worked out when it is mounted: `revealUnit`
  then requests the mount through the usual `mount_section`, and `mountSection`
  sends `reveal_card` back so that Python can name the unit. Cards fill after
  the page is shown and are taller than their placeholders, so the revealed
  unit is held: `fillCards` calls `keepRevealed`, which scrolls to it again,
  until the first wheel, mouse, key or touch input. A step that takes units
  out of the document only has to make `scrollToUnit` give the unit a node.
- **From an id to its node.** Every node that stands for a card or a unit has
  an element id made of its shape and its id: `card-<cid>` on a card frame or
  table row (beside `data-cid`), `group-<lead cid>` on a note group
  (`data-group-lead`), `lazy-<unit id>` on a placeholder (`data-lazy`). Python
  writes it wherever it writes the data attribute. `shapeEl(shape, id)` looks
  it up in the browser's own index of element ids, and `unitEl`, `fillCards`
  and the targeted updates (`_cardEl` / `_groupEl`) all go through it. A
  selector run on the document would visit every node of the page for each
  card; the id index costs the same at any size, stays right without upkeep
  when a node is filled, replaced, moved or removed, and answers with nothing
  for a unit whose node is not in the document.

## Interlock

The browser packs every `.card-chunk` on its own, and dense packing cannot put
a card of one chunk into a hole of another. Left alone, a chunk therefore ends
ragged, and in a wide window with a run of wide cards at its end it leaves
whole columns empty. `web/js/48_interlock.js` gives the look of the single
grid back; its header is the contract, this is the overview.

- **Outline.** What a chunk offers the next one: the taken cells of its grid
  from its highest hole down to its last row, as runs per column, and the
  number of rows that is (the depth). Taken cells are the chunk's units and its
  own spacers, so a hole of an earlier chunk that nobody filled is passed down
  the deck. Holes under five rows (no card is that short; a placeholder is
  four) count as taken, and nothing more than 3000 rows above the chunk's end
  is offered. The outline is read from the laid-out chunk and changes with it:
  a fill, an image, a replaced or resized unit, a unit added or removed,
  another width or density.
- **Following.** A chunk follows its predecessor by starting `depth` rows above
  that chunk's end (`--interlock-rows`, which `tray.css` turns into a negative
  top margin) and holding one invisible spacer per taken run. The browser's
  dense packing then puts the chunk's cards into the holes. Spacers and the
  custom property live in the chunk's **shadow tree**; the units are shown
  through its one slot. A chunk's children are therefore its units and nothing
  else, for `35_units.js`, `55_chunks.js`, the tests and every selector. The
  first chunk of a deck follows nothing: decks do not interlock with each
  other, and a deck of one chunk has no shadow tree at all.
- **Spacer runs are cut.** Blink does not try every row for a card that does
  not fit: it continues at the row where the nearest item crossing the current
  row ends. One long spacer beside a shorter one would hide the hole under the
  shorter one, so every run is cut wherever any run ends.
- **The cascade.** A chunk whose outline changed makes the next chunk follow
  anew, which may change that chunk's outline, and so on. This runs once per
  task, in a microtask after the layout calls, in document order. It stops at
  a chunk whose predecessor's outline is the one it already follows, at the
  end of the deck, and at a chunk that is in a collapsed section or further
  than 2000 px from the window together with its predecessor. Such a chunk is
  left stale (it may overlap its predecessor, unseen) until an
  `IntersectionObserver` with the same margin reports it near, which it also
  does for a chunk of a section that opens. Collapsed is read from the
  height of the section bodies around the chunk, not from `.collapsed`: the
  class is still there while a section opens, which is when the observer
  reports its chunks, and it reports them once. A pass that has
  run 50 ms hands the rest to the next animation frame. Following a chunk
  whose units are all measured costs one packing of that chunk.
- **What may move.** A chunk's own change packs the whole chunk anew, as
  before. A change in another chunk moves only placeholders and cards filled
  in the same task: the filled units an earlier pass left in the chunk are
  pinned to their cells (`.interlock-pinned`, `--pin-*`), and the group is
  moved down by the fewest rows that clear the new outline, never apart, and
  up (until it touches) only when the group is the whole chunk. A group that
  would have to go down by more than the height of the window has lost the holes
  it sat in (that chunk was packed anew above them) and is packed anew too. Its place is kept relative to the filled units of the chunk before,
  so a card sitting in a hole stays there while that chunk's end changes.
  Pins last until the chunk's own next change: a layout that measures
  nothing (a window that only changed height) is none. When every unit is
  measured anew (`chunksRemeasured`: page width, density, font) all
  interlocks are dropped and every chunk is compared again by the pass after
  the layout, as a spacer may name a column that no longer exists. For a
  window's width the layout waits until the width is still, and the
  interlocks are dropped when the width changes (`dropInterlocks`). A
  scrollbar that comes or goes changes no width: the page keeps its room
  (`scrollbar-gutter: stable` in `tray.css`). While a pass changes chunks, the reader's place is
  held by scrolling: the first unit on screen, of the last chunk on screen
  that has one, which an earlier pass left in place. A card filled in the
  same task is never held (the pass may pack it anywhere), nor one of a chunk
  with a change of its own in that task (the change packs it anew), and a
  pass that finds no such unit scrolls nothing.
- **Pointer.** Chunk boxes overlap; units never do. Every unit is a
  `.card-frame`, which is positioned, and so lies above every chunk box for
  painting and for the pointer: a later chunk's box does not cover an earlier
  chunk's cards.
- **For windowing.** Per chunk the module keeps its outline and, of the
  outline it follows, the runs, depth and signature (`_interlockOf`). With the
  chunk's height that is everything a chunk needs from its predecessor: a
  chunk can be packed while the predecessor's nodes are gone, if the
  predecessor's outline is kept. A shadow root is not part of `innerHTML` or
  `outerHTML` and the state is keyed by the element, so a chunk rebuilt from
  markup follows nothing until a pass has compared it; rebuilding one means
  creating the element and letting `chunkChanged` run, not restoring markup.

Known limits: reading upward, or jumping into the middle of a deck, fills
chunks above cards that are already shown. A chunk that is filled from its end
upward is packed anew with every fill, as it always was, and its cards move;
the cards of the next chunk that sit in its holes then lose their places and
are packed anew as well. Keeping cards still while the page above them fills
needs their heights before they are shown, which is the scroll-stability step.

## Drag & Drop

Card frames and note groups are HTML5-draggable (edit mode only). Dragging a
unit that's part of the current multiselect drags the whole selection instead
(see *Multiselect*). Deck section headers (and the root header) accept drops;
dropping sends `move_cards:<deck_id>:<lead cids>`, handled by
`CardTray._on_move_cards` (`tray/card_commands.py`): it expands each lead to its full
group membership (`PageBuilder.expand_group_cids`) and calls
`tray/actions.py::move_cards`, which refuses filtered (dyn) decks as targets
(`resolve_normal_deck`) and otherwise runs a `set_deck` `CollectionOp`.

The page update comes from the same op pipeline as every other mutation (see
*Refresh Strategy*): the `set_deck` op fires `operation_did_execute`, and
`sync_external_changes()` (`tray/refresh.py`) diffs the membership map and
**relocates the moved unit's DOM node** into the target section (`moveUnit`
in `web/js/80_updates.js`) — neither section rebuilds, so nothing re-mounts
or flashes, and the node keeps its lazy observer and selection state for
free. Python computes the unit's render-order position in the target
(`_apply_unit_moves`: own cids + active sort) and passes the following cids
as anchor candidates; units are applied in reverse render order so one moved
unit can anchor on another. Header counts refresh separately (count-only
evals). It falls back to one full (scroll-preserving) re-render whenever the
targeted path can't be proven correct: a bulk-sized change (>40 cards),
active filters (the target section might not even be in the DOM), a group
moving only partially or scattering to several decks (stale group maps — a
group moving whole travels as one unit), or a move *into* the tree root's
own card area (a bare card grid, not an addressable section; moves out of it
relocate like any other). `_on_move_cards` `eval`s `clearSelection()` once
the op actually starts.

The move needs no special-casing in the membership diff: `ChangeTracker
.diff_membership` adopts the live cid→deck map as its new snapshot on every
call, so our own move folds in exactly like an external change would (undo
still shows up as a diff and is spot-applied).

Two platform quirks are handled: in-page HTML5 drags re-enter the widget as
native Qt drops, so `TrayWebView.dragEnterEvent` (`tray/webview.py`) allows drops
only when the drag has an in-app source; external drags (files/text from other
apps) are additionally refused by the page's own dragover/drop handlers
(`web/js/60_dnd.js`), so a stray drop can never navigate the webview.

## Performance

- **Lazy loading** — cards render as lightweight placeholders (state badge only);
  full HTML is built only when a placeholder scrolls within 400 px of the viewport,
  in batches of up to 20. Two hardening layers keep placeholders from sticking:
  the flush retries while the `pycmd` bridge is still connecting, and a 1.5 s
  sweep re-queues any placeholder that was asked for and is still unfilled
  near the viewport (covers requests lost to a re-render racing the bridge).
  It goes through the placeholders the observer asked for, not through the
  page, so a sweep costs the same at any deck size.
- **One stylesheet per notetype** — a card's HTML does not carry its notetype's
  CSS; the page holds each sheet once (see *Card stylesheets*). With a copy in
  every card, a fill of 20 cards made the page parse and apply 20 sheets.
- **Chunked layout** — a deck's cards are split into grids of `CHUNK_UNITS`
  (`tray/builder.py`), so a fill, an image load or a targeted update packs one
  chunk, whatever the size of the deck. Dense packing cannot reach across
  a chunk boundary; `48_interlock.js` packs each chunk around the end of the
  one before, which costs one more packing of the following chunk when a
  chunk's end changes (see *Interlock*).
- **Kept measurements** — measuring is what a layout costs: it forces a reflow
  of the chunk, and a card trying a wider span forces a second one. Each unit
  therefore keeps its measurement (`50_grid.js`), and a fill of 20 cards
  measures those 20, not the 80 already in the chunk. The record lives on the
  unit's element, so a unit that is moved, detached and re-attached keeps it.
- **Eager search rendering** — when filters are active and the whole result set
  is ≤ `EAGER_RENDER_LIMIT` (120) cards, sections render full card HTML up
  front: results appear instantly and there is no lazy round-trip to lose.
- **Single metadata fetch per render** — a full deck-tree render fetches card
  metadata once for the whole subtree and threads it through every section's count
  and item builders, instead of re-querying per section (which was O(N × depth)).
  Targeted refreshes fetch fresh metadata once for the affected scope (header
  count updates fetch the cards of the decks that lost or gained a card and of
  the decks above them, once, and reuse them for every header on those paths).
- **Single filter pass per render** — content/tag/state/criteria filters run once
  over the whole subtree (`compute_allowed`); sections intersect against the
  result instead of re-running search SQL per section.
- **Chunked bulk SQL** — metadata/tag/flag queries run over card IDs in
  500-ID chunks via a shared helper, avoiding per-card `col.get_card()` calls.
- **IO grouping** — Image Occlusion cards sharing a note render as one visual card
  with an SVG overlay, reducing DOM nodes.
- **Targeted DOM updates** — scheduling/edit/delete actions, bulk multiselect
  actions, drag-drop moves, and external changes all funnel through the same
  op-driven pipeline (`sync_external_changes` / `_refresh_modified` in
  `tray/refresh.py`), which replaces just the affected element(s), preserving
  scroll and avoiding full-page flashes; only membership changes and newly
  matching cards under filters, bulk-sized changes, or changes touching the tree root or a rendered group fall back to
  a full render. This holds at any deck size, deferred sections included (see
  *Refresh Strategy*). What an op still costs in proportion to the tree is
  the membership diff (one indexed read of the tree's card and deck ids) and,
  for an op that changes notes, the sweep of `notes.mod`. Header counts, the
  title and the toolbar's flag and notetype lists do not read the tree.

## Testing

Run from the add-on root: `python3 -m pytest tests/ -q` (needs the pip
`anki`/`aqt`/`PyQt6` packages; everything runs headless on the offscreen Qt
platform). The suite works at three levels, all against a **real temporary
Anki collection** — no mocked data layer (285 tests total):

1. **Pure logic** (`test_card_state.py`, `test_card_data.py`,
   `test_note_grouping.py`, `test_card_rendering.py`) — state classification,
   filtering/sorting, SQL helpers, HTML builders.
2. **Widget logic** (`test_tray_render.py`, `test_detail_overlay.py`,
   `test_inline_edit.py`, `test_op_pipeline.py`, `test_toast.py`,
   `test_viewer_widget.py`) — a real `CardTray` (and, for `test_viewer_widget.py`,
   a real `CardBrowserWidget`) whose `AnkiWebView` is swapped for a `FakeWebView`
   that records every `stdHtml`/`eval`, and `mw` swapped for a fake wrapping the
   real collection. Covers renders, filters, bridge commands, the inline editor,
   the op-driven refresh pipeline, toasts, and targeted refreshes end-to-end on
   the Python side.
3. **Live DOM** (`test_dom_lazy_load.py`, `test_dom_chunks.py`, `test_dom_grid.py`,
   `test_dom_interlock.py`,
   `test_dom_unit_order.py`,
   `test_dom_state_sync.py`, `test_dom_card_sheets.py`,
   `test_drag_drop.py`, `test_multiselect.py`, via `webview_harness.py`) — the
   exact page HTML loaded into a real offscreen `QWebEngineView` with `pycmd`
   shimmed. The body sits in the page Anki builds around it: `anki_page.py`
   runs the installed Anki's `stdHtml`, so the page has Anki's `webview.css`,
   its font and zoom rules, its classes on `<html>` and `<body>` and its
   scripts, and a test sees what those do to the tray's elements. If the
   installed Anki does not ship those files, the tests at this level are
   skipped and say so. Tests drive real clicks/drags, round-trip bridge traffic through
   the tray, and can grab screenshots. This level reproduces browser-only bugs
   (e.g. the lazy-load bridge race). `test_drag_drop.py` and `test_multiselect.py`
   each combine a few Python-side (mixin-level) cases with one or two of these
   DOM-driven ones, since drag/select gestures need real DOM events but their
   refresh fallout is easiest to assert from the Python side.

CI (`.github/workflows/ci.yml`) runs the full suite plus `pyflakes` and
`node --check` on every `web/js/*.js` file, on push/PR and monthly against the
latest `anki`/`aqt` release (to catch upstream API breaks early).

Host integration (embedded mode, Anki hooks, profile switches) still needs
manual smoke testing in live Anki.
