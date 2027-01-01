"""The collection's tags as a tree that is worked out one level at a time,
and the searches a tag stands for.

Anki's own ``col.tags.tree()`` builds every node up front: on a collection
with 52,500 nested tags that is 260,000 nodes and 0.8 s. ``col.tags.all()``
returns the same names in 40 ms, so the tree here starts from the names and
splits a level only when it is asked for.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from anki.collection import SearchNode

from .name_filter import name_matches

SEPARATOR = "::"


@dataclass(frozen=True)
class TagNode:
    """One component of a tag path, e.g. ``b`` of ``a::b::c``."""

    name: str
    full_name: str
    # What follows this node in every tag below it ("c" for a::b::c).
    _tails: tuple[str, ...]

    @property
    def has_children(self) -> bool:
        return bool(self._tails)

    def children(self) -> list[TagNode]:
        return _split_level(self._tails, self.full_name + SEPARATOR)

    def has_match_below(self, needle: str) -> bool:
        """True if the name of a tag below this one matches *needle* (as
        ``name_filter.name_matches`` has it)."""
        return any(_path_matches(tail, needle) for tail in self._tails)

    def matching_children(self, needle: str) -> list[TagNode]:
        """The children whose name matches *needle* or that have such a tag
        below them. Below one that does not match itself, only the tags that
        lead to a match are kept."""
        return _matching_level(self._tails, self.full_name + SEPARATOR, needle)


def tag_roots(col) -> list[TagNode]:
    """The top-level tags of *col*, in Anki's order (by name, case ignored)."""
    return _split_level(col.tags.all(), "")


def matching_roots(col, needle: str) -> list[TagNode]:
    """The top-level tags of *col* for a filter: see ``matching_children``."""
    return _matching_level(col.tags.all(), "", needle)


def _matching_level(names: Iterable[str], prefix: str, needle: str) -> list[TagNode]:
    # A path with a matching part belongs to a node that matches or to one
    # with a match below, so the paths without one need not be split at all.
    return _split_level([n for n in names if _path_matches(n, needle)], prefix)


def _split_level(names: Iterable[str], prefix: str) -> list[TagNode]:
    """Group *names* by their first component into the nodes of one level.

    Tags differing only in case are one tag to Anki, so they are one node
    here, spelled the way it is first met.
    """
    spelling: dict[str, str] = {}
    tails: dict[str, list[str]] = {}
    for name in names:
        head, _, tail = name.partition(SEPARATOR)
        key = head.casefold()
        if key not in spelling:
            spelling[key] = head
            tails[key] = []
        if tail:
            tails[key].append(tail)
    return [
        TagNode(spelling[key], prefix + spelling[key], tuple(tails[key]))
        for key in sorted(spelling)
    ]


def _path_matches(path: str, needle: str) -> bool:
    """True if a component of the tag path *path* matches *needle*."""
    if needle not in path.casefold():
        return False
    # Found in the path as a whole: within one component, unless the needle
    # has a colon and may lie across a separator.
    return ":" not in needle or any(
        name_matches(name, needle) for name in path.split(SEPARATOR)
    )


def tag_search(col, full_name: str) -> str:
    """The search for notes with the tag *full_name* or a tag below it."""
    return col.build_search_string(SearchNode(tag=full_name))


def any_tag_search(col) -> str:
    """The search for notes with at least one tag."""
    return col.build_search_string(SearchNode(tag="_*"))


def untagged_search(col) -> str:
    """The search for notes with no tag."""
    return col.build_search_string(SearchNode(negated=SearchNode(tag="_*")))
