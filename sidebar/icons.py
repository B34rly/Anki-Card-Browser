"""The icons of the sidebar's rows: Anki's own, drawn the way Anki draws them.

A row names its icon as data (core.sidebar_searches.RowIcon); this module
turns the name into a QIcon through Anki's theme manager, so the files, the
light/dark handling and the flag and card-state colours are Anki's.
"""
from __future__ import annotations

from functools import lru_cache

from aqt import colors
from aqt.qt import QIcon
from aqt.theme import ColoredIcon, theme_manager

from ..core.sidebar_searches import RowIcon


def row_icon(icon: RowIcon) -> QIcon:
    """The QIcon for *icon* in the current theme; one instance per icon, so
    thousands of tag rows share theirs."""
    return _icon(icon, theme_manager.night_mode)


@lru_cache(maxsize=None)
def _icon(icon: RowIcon, night_mode: bool) -> QIcon:
    # night_mode is part of the key only: the theme manager reads it itself.
    path = f"icons:{icon.name}.svg"
    if icon.color is None:
        return theme_manager.icon_from_resources(path)
    return theme_manager.icon_from_resources(
        ColoredIcon(path=path, color=getattr(colors, icon.color))
    )
