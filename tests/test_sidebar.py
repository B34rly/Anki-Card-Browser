"""Sidebar deck tree: collapse persistence and name-filter behaviour.

The sidebar's expansion state is persisted per collection (key
cardBrowser_sidebar_collapsed, separate from the tray's set) and restored on
every populate; the name filter's match-expansion is temporary.
"""
from __future__ import annotations

from conftest import addon_module, deck_node

_CFG_KEY = "cardBrowser_sidebar_collapsed"


def _make_tree(fake_mw):
    sidebar = addon_module("decks.sidebar")
    w = sidebar.DeckTree()
    w.populate(deck_node(fake_mw.col, "Parent"), "Parent")
    return w


def _saved(col) -> set[int]:
    return set(col.get_config(_CFG_KEY, []))


def test_collapse_persists_across_populate(qapp, fake_mw):
    col = fake_mw.col
    col.decks.id("Parent::Alpha::Deep")  # give Alpha a child worth collapsing
    alpha_did = col.decks.id_for_name("Parent::Alpha")

    w = _make_tree(fake_mw)
    item = w._find_item(alpha_did)
    assert item.isExpanded()  # default: everything open

    item.setExpanded(False)  # user collapse → persisted
    assert alpha_did in _saved(col)

    w2 = _make_tree(fake_mw)  # fresh widget = reopen/restart
    assert not w2._find_item(alpha_did).isExpanded()

    w2._find_item(alpha_did).setExpanded(True)  # user expand → un-persisted
    assert alpha_did not in _saved(col)


def test_populate_does_not_write_state(qapp, fake_mw):
    """Programmatic expansion during populate must not touch the config."""
    col = fake_mw.col
    col.decks.id("Parent::Alpha::Deep")
    alpha_did = col.decks.id_for_name("Parent::Alpha")
    col.set_config(_CFG_KEY, [alpha_did])

    w = _make_tree(fake_mw)
    assert not w._find_item(alpha_did).isExpanded()
    assert _saved(col) == {alpha_did}  # unchanged by the restore pass


def test_filter_expansion_is_temporary(qapp, fake_mw):
    col = fake_mw.col
    col.decks.id("Parent::Alpha::Deep")
    alpha_did = col.decks.id_for_name("Parent::Alpha")

    w = _make_tree(fake_mw)
    w._find_item(alpha_did).setExpanded(False)
    assert alpha_did in _saved(col)

    w.filter("deep")  # match inside Alpha → visually expanded
    assert w._find_item(alpha_did).isExpanded()
    assert alpha_did in _saved(col)  # ...but not persisted

    w.filter("")  # clearing restores the saved state, not expand-all
    assert not w._find_item(alpha_did).isExpanded()
    alpha_item = w._find_item(alpha_did)
    assert not alpha_item.isHidden()


# ── card drops from the grid (via _DropTreeWidget) ──


class _FakeMime:
    def __init__(self, text):
        self._text = text

    def hasText(self):
        return self._text is not None

    def text(self):
        return self._text or ""


class _FakeDragEvent:
    def __init__(self, text, in_app=True):
        self._mime = _FakeMime(text)
        self._src = object() if in_app else None

    def source(self):
        return self._src

    def mimeData(self):
        return self._mime


def test_drop_accepts_only_in_app_cid_payloads(fake_mw):
    w = _make_tree(fake_mw)
    w.edit_mode = True
    tree = w._tree
    assert tree._drag_cids(_FakeDragEvent("123")) == "123"
    assert tree._drag_cids(_FakeDragEvent("123,456")) == "123,456"
    assert tree._drag_cids(_FakeDragEvent("hello")) is None
    assert tree._drag_cids(_FakeDragEvent("123,")) is None
    assert tree._drag_cids(_FakeDragEvent(None)) is None
    # An external drag (no in-app source widget) is refused even with a
    # numeric payload — a stray text drop must never move cards.
    assert tree._drag_cids(_FakeDragEvent("123", in_app=False)) is None


def test_drop_refused_in_view_mode(fake_mw):
    w = _make_tree(fake_mw)
    w.edit_mode = False
    assert w._tree._drag_cids(_FakeDragEvent("123")) is None
