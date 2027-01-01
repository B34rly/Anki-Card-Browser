"""A set of names kept in the collection's config, for state that should
outlive the window: which sidebar sections, tags and note types are open.

The names are read once and written on every change. Only the add-on's own
config keys are used; Anki's own sidebar state is left alone.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable


class RememberedNames:
    """The names saved under *key* in the collection *get_col* gives.

    *default* is what a collection that never saved the key starts with.
    With a *limit*, only that many are kept: the ones added last.
    """

    def __init__(
        self,
        get_col: Callable[[], object],
        key: str,
        default: Iterable[str] = (),
        limit: int | None = None,
    ):
        self._get_col = get_col
        self._key = key
        self._limit = limit
        # A dict for its order: the oldest names are first.
        self._names: dict[str, None] = dict.fromkeys(self._saved(default))

    def __contains__(self, name: str) -> bool:
        return name in self._names

    def __iter__(self):
        return iter(list(self._names))

    def add(self, name: str) -> None:
        if name in self._names:
            return
        self._names[name] = None
        while self._limit is not None and len(self._names) > self._limit:
            del self._names[next(iter(self._names))]
        self._save()

    def discard(self, *names: str) -> None:
        known = [name for name in names if name in self._names]
        for name in known:
            del self._names[name]
        if known:
            self._save()

    def _saved(self, default: Iterable[str]) -> list[str]:
        col = self._get_col()
        saved = col.get_config(self._key, None) if col is not None else None
        if not isinstance(saved, list):
            return list(default)
        return [name for name in saved if isinstance(name, str)]

    def _save(self) -> None:
        col = self._get_col()
        if col is not None:
            col.set_config(self._key, list(self._names))
