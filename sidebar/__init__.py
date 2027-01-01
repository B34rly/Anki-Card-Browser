"""The sidebar: one tree of sections, in Anki's order.

tree: the SidebarTree widget, which places the sections and routes events.
decks: the Decks section, the subdecks of the deck on show.
tags: the Tags section, whose rows are created as they are expanded.
"""
from .tree import SidebarTree

__all__ = ["SidebarTree"]
