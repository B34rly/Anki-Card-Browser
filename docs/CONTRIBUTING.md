# Contributing Guide

A walkthrough of the codebase to help new contributors get oriented quickly.
See [`ARCHITECTURE.md`](ARCHITECTURE.md) for the full module-by-module design —
this file stays high-level and points there for specifics.

## Quick Start

1. Clone this repo into your Anki add-ons directory:
   ```
   ~/.local/share/Anki2/addons21/card-browser/
   ```
2. Restart Anki — the **Cards** button appears in the top toolbar.
3. Edit any `.py`, `.css`, or `.js` file, then restart Anki (or use the Debug
   Console → `mw.addonManager.restartAddons()`) to see changes. The CSS/JS are
   cached per-process (`tray/assets.py`), so they need a restart too, not just
   a page refresh.

There are no external dependencies and no build step. The webview's CSS and JS
live as plain files under `web/` (`web/tray.css`, `web/js/*.js`) rather than
Python string constants, so they're editable with normal tooling and
syntax-checkable with `node --check web/js/<file>.js`.

## How the Add-on Loads

Anki discovers add-ons by looking for `__init__.py` in each subdirectory of
`addons21/`. Our `__init__.py` does two small things: hook the toolbar to add the
"Cards" button, and clear caches when a collection loads. Everything else is
imported lazily when that button is clicked.

```python
# __init__.py
from .core.card_data import clear_caches
from .viewer import open_card_browser

gui_hooks.top_toolbar_did_init_links.append(on_top_toolbar_did_init_links)
gui_hooks.collection_did_load.append(lambda col: clear_caches())
```

## Package Tour

The code is split into packages by layer; each has its own module docstring
worth reading first, and a full breakdown in ARCHITECTURE.md's *Module
Responsibilities*.

- **`core/`** — collection data and domain logic. No Qt, no HTML: `card_data.py`
  (SQL/IO parsing), `search.py` (card search through Anki's engine),
  `card_state.py` (state classification, sort/filter), `note_grouping.py`
  (note-level grouping), `tag_tree.py` (the tags as a lazily split tree),
  `name_filter.py` (what the sidebar filter matches),
  `sidebar_searches.py` (the sidebar's fixed rows and their searches),
  `flags.py` (flag names). Safe to reason about without a webview in the
  picture.
- **`rendering/`** — pure HTML builders, split by shape: `frames.py` (base card
  chrome + the multiselect bar), `io_cards.py` (Image Occlusion), `notes.py`
  (field tables / note groups), `detail.py` (the inspector overlay),
  `card_sheets.py` (card sides and the notetype stylesheets they share). Import the
  package (`from ..rendering import …`), not the submodules directly.
- **`decks/`** — the deck side: `data.py` (pure queries), `ops.py` (prompt-driven
  mutations shared by the sidebar and the tray's header menus).
- **`sidebar/`** — the sidebar: `tree.py` (the `SidebarTree` widget, which
  places the sections and routes events), `decks.py` (the Decks section),
  `searches.py` (a section of rows that each stand for one search),
  `tags.py` (the Tags section, built as it is expanded), `row_filter.py` /
  `tag_filter.py` (what the filter box shows of them).
- **`tray/`** — the card tray webview and the Python↔JS bridge. `tray.py` owns
  the widget, the refresh pipeline and bridge dispatch; its mixins each hold
  one concern: `render.py` / `refresh.py` (full renders vs. targeted updates),
  `view_prefs.py` (persisted collapse / table / density), `detail_overlay.py`
  (the overlay and inline editor), `deck_commands.py` and `card_commands.py`
  (bridge command handlers). `builder.py` turns collection data into
  HTML; `details.py` builds the detail-overlay data; `actions.py` holds the
  mutations; `page_sheets.py` tracks which notetype stylesheets the page
  holds; `filters.py`, `sync.py`, `assets.py`, `webview.py` are focused
  helpers. Start with `tray/tray.py`'s module docstring — it documents the
  shared state contract used across the package.
- **`viewer/`** — the outer widget and its two host modes: `widget.py`
  (`CardBrowserWidget`: assembles the panels, deck navigation, mode), `layout.py`
  (panel builders), `filtering.py` / `auto_refresh.py` / `undo.py` /
  `duplicates.py` / `filtered_deck.py` / `card_navigation.py` (its behaviour
  mixins), `filter_bar.py` (advanced filter panel), `hosts.py`
  (window/embedded hosts + `open_card_browser()`), `style.py` (Qt stylesheet +
  icons).
- **`web/`** — `tray.css` plus `web/js/*.js`. The JS files are numbered and
  concatenated in name order into one script by `tray/assets.py`, so they're
  really one program split across files for readability — function
  declarations hoist across the boundary, so ordering only matters for
  top-level statements (event listener registration, initial calls).

### Where to make changes

| I want to...                          | Edit this                          |
|----------------------------------------|-------------------------------------|
| Change card visual styling             | `web/tray.css`                      |
| Change webview interactions/behavior   | `web/js/*.js`                       |
| Change card state logic                | `core/card_state.py`                |
| Change state colors or the state badge | `tray/theme.py`, `rendering/state_badge.py` |
| Change how cards are rendered as HTML  | `rendering/frames.py` / `io_cards.py` / `notes.py` |
| Show rendered card content somewhere new | `card_question_html` / `card_answer_html` (`rendering/card_sheets.py`), pushed with `_eval_card_html` (`tray/render.py`) |
| Change the detail overlay              | `rendering/detail.py`, `tray/details.py`, `tray/detail_overlay.py` |
| Change note grouping / summaries       | `core/note_grouping.py`             |
| Change SQL queries or IO parsing       | `core/card_data.py`                 |
| Change how a search is run, scoped or highlighted | `core/search.py`, `web/js/45_search.js` |
| Change bridge dispatch / full renders  | `tray/tray.py`, `tray/render.py`    |
| Change targeted refresh / drag-drop / bulk-move logic | `tray/refresh.py`    |
| Change scheduling/tag/deck mutations   | `tray/actions.py`                   |
| Change how a card or deck bridge command is handled | `tray/card_commands.py`, `tray/deck_commands.py` |
| Change a persisted view preference     | `tray/view_prefs.py`                |
| Change filter/sort behavior            | `tray/filters.py`                   |
| Change external-change detection       | `tray/sync.py`                      |
| Change the window layout / toolbar controls | `viewer/layout.py`, `viewer/widget.py` |
| Change how toolbar filters, search or sort behave | `viewer/filtering.py`          |
| Change the window / embedded hosts     | `viewer/hosts.py`                   |
| Change the advanced filter panel       | `viewer/filter_bar.py`              |
| Change the sidebar tree (look, signals, drops) | `sidebar/tree.py`           |
| Change the sidebar's Decks section     | `sidebar/decks.py`                  |
| Change the sidebar's Tags section      | `sidebar/tags.py`, `core/tag_tree.py` |
| Change tag rename / delete / move      | `sidebar/tag_ops.py`                |
| Change what the sidebar filter matches | `core/name_filter.py`               |
| Change which rows the sidebar filter shows or opens | `sidebar/row_filter.py`, `sidebar/tag_filter.py` (tags) |
| Change scrolling / row opening under a dragged sidebar row | `sidebar/drag_assist.py` |
| Change a sidebar search row (today, flags, card state, note types) | `core/sidebar_searches.py` |
| Add a sidebar section of search rows   | `sidebar/tree.py` (a `SearchSection`), rows in `core/sidebar_searches.py` |
| Change deck data queries               | `decks/data.py`                     |
| Change deck add/rename/delete dialogs  | `decks/ops.py`                      |

## Common Tasks

### Adding a new card action

1. Add a button to the shared menu builder in `rendering/frames.py`
   (`build_card_menu` — used by single cards, IO groups, and note groups alike)
   and/or the detail overlay's `build_detail_actions` in `rendering/detail.py`.
2. Add a JS handler (usually in `web/js/10_mode_menus.js`) that calls
   `pycmd('your_action:payload')` — reuse `cardAction`/`selectionAction` where
   possible so it works from the card menu, the detail overlay, and the
   multiselect bar for free.
3. Add a handler to `tray/card_commands.py` and register it in the `_BRIDGE`
   table in `tray/tray.py`, or add it
   to `CARD_ACTIONS` in `tray/actions.py` if it's a plain scheduling action, and
   do a targeted DOM update where possible so scroll is preserved (see
   ARCHITECTURE.md's *Refresh Strategy*).

### Adding a new deck action

1. Add a button/menu item to the deck header HTML in `tray/builder.py`
   (`build_section` / `build_root_header`).
2. `deckAction` (`web/js/20_overlay.js`) / `plusAction` already forward
   `pycmd`.
3. Add a handler to `tray/deck_commands.py` and register it in the `_BRIDGE`
   table in `tray/tray.py`.

### Adding a new card state

1. Add the state string to `card_state_from_meta()` in `core/card_state.py`.
2. Add it to `STATE_PRIORITY`.
3. Add CSS (`.card-frame.state-xxx` and `.state-xxx .card-state-badge`) in
   `web/tray.css`.
4. Add color variables in `get_state_colors()` (`tray/theme.py`), and a badge
   icon in `rendering/state_badge.py` if the state needs its own.

### Measuring load performance

`tests/load_benchmark.py` opens the largest deck of a collection in the
offscreen web engine, with the real tray code, and prints what each step of
loading and scrolling costs:

```
python tests/load_benchmark.py                      # a generated 35,000-card deck
python tests/load_benchmark.py --cards 2000         # a smaller one
python tests/load_benchmark.py path/to/collection.anki2 --json after.json
```

A collection given by path is copied and only the copy is opened; close Anki
first so that the copy is complete. `--json` also saves the numbers, for
comparing before and after a change; do that on one machine with nothing else
running. At full size a run can take 15 minutes or more, because every batch of
filled cards blocks the page for minutes. The generated deck comes from
`tests/synthetic_deck.py`, which tests can import too.

The full-size run is not part of the test suite. `tests/test_load_benchmark.py`
checks the generator and the script on a few dozen cards.

## Conventions

- **No external dependencies** — only Anki / aqt / PyQt.
- **System colors over hardcoded** — CSS uses `Canvas` / `CanvasText` / `color-mix()`.
- **Anki IDs are 64-bit** — use `object` (not `int`) in Qt signals to avoid C++ overflow.
- **Bulk over individual** — prefer chunked SQL over repeated `col.get_card()`; fetch
  metadata once per render and thread it through.
- **Lazy over eager** — cards render as placeholders first, full content on scroll.
- **Targeted over full** — update the DOM in place to preserve scroll; reserve full
  `stdHtml` renders for deck/filter changes.
- **Escape untrusted text** — user/template text (tags, field names, deck
  paths, …) is escaped Python-side (`html.escape`, aliased `_esc`) before it's
  ever embedded into HTML sent to the webview.
- **Rendering stays pure** — `rendering/` builders take plain data and return
  HTML strings; they never touch `mw`, the webview, or the collection beyond a
  `col` handle passed in for one lookup. Collection access and grouping logic
  live in `core/` and `tray/builder.py` / `tray/details.py`.
