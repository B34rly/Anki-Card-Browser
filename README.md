# Card Browser for Anki

A visual card browser for Anki. See all your cards at a glance — laid out as a
responsive grid organised by deck, or as a flat sortable table for triage —
with inline editing, bulk actions, keyboard navigation, and full Image
Occlusion support.

It runs inside Anki's main window (or as a separate window) and stays in sync
with everything else: edits from Anki's own Browser, Add Cards, sync, undo, or
other add-ons show up automatically without a full reload.

## Features

**Two ways to look at your cards**

- **Grid view** — every card is a card. Tall cards automatically span extra
  columns so images and tables get the room they need. Choose Compact,
  Comfortable, or Spacious density.
- **Table view** — a flat, globally sortable list for triage: front, deck,
  due, ease, interval, lapses, reviews. Click a column header to sort by it
  (again to reverse). Answers questions the grid can't, like "the worst lapse
  counts across my whole collection".
- **Cards or notes** — show each card individually, or group cards by their
  parent note with a field table and a per-card state breakdown.

**Find what you need**

- **Search** — the search box takes Anki's full search syntax (`dog cat`,
  `"a phrase"`, `front:dog`, `tag:leech`, `is:due`, `prop:ivl>=10`, `re:`, `-`,
  `or`, …), run by Anki's own engine within the deck on show. Plain-text terms
  are highlighted in the cards, with a live "N matches" count.
- **"All decks" scope** — browse and search your entire collection at once, or
  drill into a single top-level deck. Huge collections stay responsive: section
  bodies load as you scroll to them.
- **State filter chips** — New · Learning · Due · Upcoming · Suspended · Buried.
- **Advanced filters** — tag, flag, notetype, and ease / interval / lapse /
  review ranges. Active filters show as removable chips; a zero-match search
  offers a one-click "Clear all filters".
- **Saved searches & history** — star a query to save it by name; recent
  queries feed an autocomplete and a Recent menu.
- **Find duplicates** — Anki's own Find Duplicates dialog, from the button
  beside undo / redo; click a group there to see its notes here, across all
  decks.
- **Filtered deck from a search** — `Ctrl+G` (or the ☆ menu) opens Anki's
  Filtered Deck dialog on the search being shown, within the deck being shown;
  `Ctrl+Alt+G` makes it the deck's second filter.
- **Opens at the card you are reviewing** — open the browser during a review
  and it shows that card: its deck, scrolled to, with the focus ring on it.
- **Sidebar tree** — a **Decks** section with a collapsible tree of your
  subdecks; click one to jump to it, and it highlights as you scroll. Collapse
  state is remembered. Around it, the sections of Anki's own browser
  sidebar, where a click shows the matching cards of the deck on show:
  **Saved Searches**, **Today** (due, added, edited, studied…), **Flags**,
  **Card State**, **Note Types** (with their card types and fields), and
  **Tags**, every tag in the collection as a tree (a tag includes the tags
  beneath it; **Untagged** shows the cards with none). As in Anki,
  **Ctrl**-click narrows the current search by the row, **Shift**-click
  widens it, **Alt**-click excludes the row, and **Ctrl+Shift**-click swaps
  it for the term of the same kind; with a modifier held, a deck row works
  as a search term too.

**Edit and act on cards, without leaving**

- **Inline editing** — click any card for a full inspector: Q/A toggle, stats,
  review history, and directly-editable fields. Ctrl+Enter saves through
  Anki's undo system; the grid updates in place.
- **Card actions** — flag (1–7), suspend/unsuspend, bury/unbury, forget,
  reschedule, set due date, grade now (answer without the reviewer),
  reposition, review now, add/remove tag, toggle
  mark, change deck, change notetype, create a copy of the note (in Anki's Add
  dialog), export the notes (in Anki's Export dialog), and delete — from a
  per-card menu or the inspector.
  Every action shows a toast and is undoable with Ctrl+Z.
- **Multiselect & bulk actions** — Ctrl/Cmd-click, Shift-click for ranges,
  Ctrl+A for everything in view, Ctrl+Alt+S to invert, or "Select notes" to add
  the other cards of the selected notes; a bottom bar applies flags, suspend, bury,
  change deck, add tag, toggle mark, find & replace, change notetype, or delete
  to the whole selection; Ctrl+Shift+G grades it.
- **Find & replace** across the selected notes (with field scoping, regex, and
  match-case), through Anki's own operation.
- **Drag & drop** — drag cards (or a whole selection, or note groups) onto a
  deck header or onto the sidebar tree to move them.
- **Organise tags and decks in the sidebar** — right-click a tag to rename or
  delete it (its child tags follow); drag a tag onto another tag, or a deck
  onto another deck, to move it there. All undoable.
- **Undo / Redo** buttons that show what they'll undo ("Undo Suspend"), plus
  the usual Ctrl+Z / Ctrl+Shift+Z.
- **Deck actions** — review due, force-review all (confirmed), add cards,
  add/rename/delete subdecks, export a deck (in Anki's Export dialog), and a quick "+ Add card" slot at the end of each
  deck.

**Made to be fast**

- **Keyboard-first** — arrows move a focus ring, Enter opens the inspector,
  Space selects, and single keys act (`s` suspend, `b` bury, `1–7` flag, `e`
  edit, `Del` delete; `Ctrl+K` toggles the mark, `Ctrl+Shift+G` grades,
  `Ctrl+Alt+E` copies the note and `Ctrl+Shift+E` exports the selected notes,
  as in Anki's browser). `Ctrl+F` or `/` jumps to search. Press `?` (or the
  toolbar button) for the full cheat-sheet.
- **Image Occlusion** — IO notes render as one card with every mask overlaid on
  the image; suspended occlusions are greyed.
- **Light & dark** — palette-aware styling throughout, for both the native
  controls and the card grid.

## Installation

**From AnkiWeb (recommended)** — in Anki: **Tools → Add-ons → Get Add-ons…**
and paste the add-on code from the AnkiWeb page. Restart Anki.

**From a packaged file** — download the `.ankiaddon` from the
[releases](https://github.com/B34rly/card-browser/releases), then in Anki:
**Tools → Add-ons → Install from file…** and pick it. Restart Anki.

**From source** — copy or symlink this folder into your Anki add-ons directory
and restart Anki:

| OS | Add-ons directory |
|----|-------------------|
| Linux | `~/.local/share/Anki2/addons21/` |
| Windows | `%APPDATA%\Anki2\addons21\` |
| macOS | `~/Library/Application Support/Anki2/addons21/` |

A **Cards** button appears in Anki's top toolbar.

## Usage

1. Click **Cards** in the top toolbar.
2. Pick a deck (or **All decks**) from the dropdown.
3. Browse the grid, or switch to table view. Search, filter, and sort from the
   toolbar; click a subdeck in the sidebar to jump to it, or a tag, flag,
   card state or note type to show its cards.
4. Toggle **View / Edit** mode with the eye/pencil button (next to the deck
   filter). Edit mode exposes card and deck actions, multiselect, and drag-drop.
5. In embedded mode, click any other toolbar button (Decks, Add, Browse…) to
   return to Anki.

Press `?` any time for the keyboard shortcuts.

## Configuration

**Tools → Add-ons → Card Browser → Config.** See [`config.md`](config.md) for
the full description.

| Key | Default | Effect |
|-----|---------|--------|
| `mode` | `"embedded"` | `"embedded"` (inline in the main window) or `"window"` (separate floating window). |
| `display_mode` | `"cards"` | `"cards"` (each card) or `"notes"` (group cards by note). |
| `default_edit_mode` | `true` | Open in Edit mode (`true`) or View mode (`false`). |
| `edit_target` | `"browser"` | Where the card-frame ✎ pencils go: `"browser"` (Anki's Browser) or `"inline"` (the inspector's field editor). Clicking a card always opens the inline inspector regardless. |

Density, grid/table view, collapse state, and saved searches are remembered
automatically (in the collection, so they sync with your profile).

## Requirements

- Anki ≥ 24.x (Qt6 / PyQt6). Developed and tested against Anki 25.09.
- No external dependencies beyond `anki` / `aqt` / PyQt.

## Contributing & internals

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for a tour of how it's built
and [`docs/CONTRIBUTING.md`](docs/CONTRIBUTING.md) for a contributor
walkthrough. The test suite (`python -m pytest tests/`) runs headless at three
levels — pure logic, a fake-webview widget, and a real offscreen WebEngine DOM.

## License

Released under the GNU AGPL v3 — the same license as Anki, which it links
against. See [`LICENSE`](LICENSE).
