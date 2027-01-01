"""The sidebar filter's rule for whether a row's name matches what was typed.

One rule for every section, and Anki's: the typed text, case ignored, is
found somewhere in the row's own name. A row's name is one component of a
deck or tag path, so text with "::" in it matches nothing.
"""
from __future__ import annotations


def needle_of(text: str) -> str:
    """What to look for, for *text* as typed; "" means no filter."""
    return text.strip().casefold()


def name_matches(name: str, needle: str) -> bool:
    return needle in name.casefold()
