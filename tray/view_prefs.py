"""Persisted view preferences for CardTray: collapsed sections, grid/table
view and grid density.

ViewPrefsMixin owns reading and writing these to the collection config, so
they survive restarts and scope per profile, and applying a change to the
page. Shares CardTray's state contract (see tray.py).
"""
from __future__ import annotations

import json

from aqt import mw

# Collection-config key for the persisted set of collapsed deck ids;
# independent of Anki's own deck["collapsed"].
_COLLAPSE_CFG_KEY = "cardBrowser_collapsed_decks"


class ViewPrefsMixin:
    # ── Collapsed sections ──

    def _load_collapsed(self, col) -> set[int]:
        """Read the saved set of collapsed deck ids from the collection config."""
        try:
            saved = col.get_config(_COLLAPSE_CFG_KEY, [])
            if isinstance(saved, list):
                return {int(d) for d in saved}
        except Exception:
            pass
        return set()

    def _save_collapsed(self, col) -> None:
        """Persist the current collapsed-deck set to the collection config."""
        try:
            col.set_config(_COLLAPSE_CFG_KEY, sorted(self._collapsed_decks))
        except Exception:
            pass

    def set_all_collapsed(self, collapsed: bool) -> None:
        """Collapse or expand every section of the current tree (persisted).

        Only this tree's decks are touched — other trees keep their saved
        collapse state.
        """
        col = mw.col
        if col is None or self._tree_root is None:
            return
        tree = set(self._tree_deck_ids(col)) - {self._tree_root.deck_id}
        if collapsed:
            self._collapsed_decks |= tree
        else:
            self._collapsed_decks -= tree
        self._save_collapsed(col)
        self._render_deck_tree(emit_tags=False)

    def _on_set_collapsed(self, col, payload: str) -> None:
        # Persisted so it survives reopen. The payload carries the explicit
        # end state (not a toggle), so a replay or a race with a re-render
        # can't invert what the user sees.
        did_s, flag = payload.split(":")
        if flag == "1":
            self._collapsed_decks.add(int(did_s))
        else:
            self._collapsed_decks.discard(int(did_s))
        self._save_collapsed(col)

    # ── Grid / table view ──

    _VIEW_KEY = "cardBrowser_view"

    @classmethod
    def load_table_view(cls, col) -> bool:
        try:
            return col.get_config(cls._VIEW_KEY, "grid") == "table"
        except Exception:
            return False

    @property
    def table_view(self) -> bool:
        return self._table_view

    def set_table_view(self, on: bool, persist: bool = True) -> None:
        """Switch between the spatial grid and the flat triage table."""
        on = bool(on)
        if on == self._table_view:
            return
        self._table_view = on
        if persist and mw.col is not None:
            try:
                mw.col.set_config(self._VIEW_KEY, "table" if on else "grid")
            except Exception:
                pass
        self.refresh_tree()

    # ── Density ──

    _DENSITY_KEY = "cardBrowser_density"
    _DENSITIES = ("compact", "comfortable", "spacious")

    @classmethod
    def load_density(cls, col) -> str:
        """The persisted grid density (falls back to comfortable)."""
        try:
            saved = col.get_config(cls._DENSITY_KEY, "comfortable")
        except Exception:
            saved = "comfortable"
        return saved if saved in cls._DENSITIES else "comfortable"

    def set_density(self, density: str, persist: bool = True) -> None:
        """Switch the grid density live (body class + grid re-measure)."""
        if density not in self._DENSITIES:
            density = "comfortable"
        if density == self._density:
            return
        self._density = density
        if persist and mw.col is not None:
            try:
                mw.col.set_config(self._DENSITY_KEY, density)
            except Exception:
                pass
        self._sync_page(f"setDensity({json.dumps(density)})")
