"""The deck side of the browser: tree queries and mutations.

data: pure helpers over col.decks (used by the viewer's deck dropdown).
ops: prompt-driven deck mutations shared by the sidebar and tray menus.
"""
from .data import find_deck_node, get_top_level_decks, top_level_deck_of_card

__all__ = ["find_deck_node", "get_top_level_decks", "top_level_deck_of_card"]
