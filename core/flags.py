"""Card flags: their numbers and names."""
from __future__ import annotations

# Anki's default flag names, by flag number.
FLAG_NAMES: dict[int, str] = {
    1: "Red", 2: "Orange", 3: "Green", 4: "Blue",
    5: "Pink", 6: "Turquoise", 7: "Purple",
}


def flag_labels(col) -> dict[int, str]:
    """Each flag's name as the user sees it in Anki: renamed ones included.

    Anki keeps renamed flags in the collection config under ``flagLabels``.
    """
    renamed = col.get_config("flagLabels", {})
    if not isinstance(renamed, dict):
        renamed = {}
    return {n: renamed.get(str(n)) or name for n, name in FLAG_NAMES.items()}
