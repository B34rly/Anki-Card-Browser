"""External-change tracking: what did the last render show, what changed since.

ChangeTracker keeps what lets the tray answer "what exactly changed" when
Anki only says *that* something changed (OpChanges carries no ids):

- ``known_cards``: cid → deck id for everything rendered, diffed against the
  live collection to spot adds / removals / moves between sections.
- ``shown``: under active filters, the cards the page shows (the ones the
  filters let through), so that a changed card can be told apart: still
  shown, no longer shown, or newly matching.
- ``mod_watermark``: epoch-seconds; cards/notes with ``mod`` at or past it
  changed since the last sweep.
- the cards an op of the tray's own named as changed (``name_changed``), for
  the ops that leave ``mod`` as it was: Anki's flag op does. The watermark
  cannot see those, and the tray knows which cards it sent.
"""
from __future__ import annotations

import time

from ..core.card_data import get_cards_metadata


class ChangeTracker:
    def __init__(self) -> None:
        self.known_cards: dict[int, int] = {}
        self.shown: set[int] | None = None  # None: no filter, all of them
        self.mod_watermark: int = int(time.time())
        self._named: set[int] = set()

    def snapshot(self, meta: dict, allowed: set[int] | None) -> None:
        """Record what a full render is about to show: the cards of *meta*,
        or under active filters those of them in *allowed*."""
        self.known_cards = {cid: m["did"] for cid, m in meta.items()}
        self.shown = None if allowed is None else allowed & meta.keys()
        self.mod_watermark = int(time.time())
        self._named.clear()

    def name_changed(self, cids) -> None:
        """Have the next sweep report *cids* as modified, whatever their
        ``mod`` says."""
        self._named.update(int(c) for c in cids)

    def shows(self, cid: int) -> bool:
        """Whether the page shows *cid*: known, and not filtered out."""
        return cid in self.known_cards and (
            self.shown is None or cid in self.shown
        )

    def diff_membership(self, current: dict[int, int]):
        """Diff the live cid→deck map against the snapshot and adopt it.

        Returns (added, removed, moved, previous): sets of cids plus the old
        snapshot (used to find a moved card's source deck).
        """
        previous = self.known_cards
        self.known_cards = current
        added = current.keys() - previous.keys()
        removed = previous.keys() - current.keys()
        moved = {
            c for c in current.keys() & previous.keys()
            if current[c] != previous[c]
        }
        return added, removed, moved, previous

    def consume_modified(self, col, tree_deck_ids: list[int], notes: bool = True):
        """In-tree cards/notes modified since the last sweep, then advance.

        Returns ``(card_rows, nids, changed_anywhere)``: ``card_rows`` is
        ``[(cid, nid), …]`` and ``nids`` note ids whose ``mod`` is at or past
        the watermark, restricted to the rendered tree via the indexed
        ``cards.did`` column (no full-table scan on the common path). This
        pinpoints *which* items an external op touched, regardless of where
        the edit came from. ``changed_anywhere`` is False only when the
        *whole collection* has no matching row — the undo signature (undo
        restores old mod times), which callers answer with a full re-render.
        Second-resolution overlap can re-report an item; refreshes are
        idempotent so that is harmless. The cards named since the last sweep
        are among ``card_rows`` wherever they are, and are then forgotten.

        *notes* off leaves the notes out, for an op that reports no note
        change: ``notes.mod`` has no index, so looking costs a read of the
        whole table.
        """
        wm = self.mod_watermark
        self.mod_watermark = int(time.time())
        named = [
            (cid, m["nid"])
            for cid, m in get_cards_metadata(col, list(self._named)).items()
        ]
        self._named.clear()
        dids = tree_deck_ids
        if not dids or len(dids) > 900:
            # No tree, or too many decks for one IN clause (SQLite parameter
            # limit) — fall back to whole-table sweeps; callers filter by nid.
            cards = col.db.all("SELECT id, nid FROM cards WHERE mod >= ?", wm)
            nids = (
                col.db.list("SELECT id FROM notes WHERE mod >= ?", wm)
                if notes else []
            )
            return cards + named, nids, True
        ph = ",".join("?" * len(dids))
        cards = col.db.all(
            f"SELECT id, nid FROM cards WHERE did IN ({ph}) AND mod >= ?",
            *dids, wm,
        )
        nids = col.db.list(
            f"SELECT id FROM notes WHERE mod >= ? AND id IN "
            f"(SELECT nid FROM cards WHERE did IN ({ph}))",
            wm, *dids,
        ) if notes else []
        cards += named
        if cards or nids:
            return cards, nids, True
        changed = col.db.scalar(
            "SELECT 1 FROM cards WHERE mod >= ? LIMIT 1", wm
        ) or (notes and col.db.scalar(
            "SELECT 1 FROM notes WHERE mod >= ? LIMIT 1", wm
        ))
        return [], [], bool(changed)
