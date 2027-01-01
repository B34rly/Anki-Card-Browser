"""Sidebar tree: its sections, deck collapse persistence, the filter over the
whole tree, card drops, and the Tags section.

The deck rows' expansion state is persisted per collection (key
cardBrowser_sidebar_collapsed, separate from the tray's set) and restored on
every populate; what the filter opens is temporary. Tag rows are
created as they are expanded.
"""
from __future__ import annotations

from conftest import (
    add_basic_note,
    addon_module,
    click_sidebar_row,
    deck_node,
    sidebar_labels,
    sidebar_row,
)

_CFG_KEY = "cardBrowser_sidebar_collapsed"


def _make_tree(fake_mw):
    sidebar = addon_module("sidebar.tree")
    w = sidebar.SidebarTree()
    w.populate(deck_node(fake_mw.col, "Parent"), "Parent")
    return w


def _saved(col) -> set[int]:
    return set(col.get_config(_CFG_KEY, []))


def test_collapse_persists_across_populate(qapp, fake_mw):
    col = fake_mw.col
    col.decks.id("Parent::Alpha::Deep")  # give Alpha a child worth collapsing
    alpha_did = col.decks.id_for_name("Parent::Alpha")

    w = _make_tree(fake_mw)
    item = sidebar_row(w, "Decks", "Alpha")
    assert item.isExpanded()  # default: everything open

    item.setExpanded(False)  # user collapse → persisted
    assert alpha_did in _saved(col)

    w2 = _make_tree(fake_mw)  # fresh widget = reopen/restart
    assert not sidebar_row(w2, "Decks", "Alpha").isExpanded()

    sidebar_row(w2, "Decks", "Alpha").setExpanded(True)  # user expand → un-persisted
    assert alpha_did not in _saved(col)


def test_populate_does_not_write_state(qapp, fake_mw):
    """Programmatic expansion during populate must not touch the config."""
    col = fake_mw.col
    col.decks.id("Parent::Alpha::Deep")
    alpha_did = col.decks.id_for_name("Parent::Alpha")
    col.set_config(_CFG_KEY, [alpha_did])

    w = _make_tree(fake_mw)
    assert not sidebar_row(w, "Decks", "Alpha").isExpanded()
    assert _saved(col) == {alpha_did}  # unchanged by the restore pass


def test_filter_expansion_is_temporary(qapp, fake_mw):
    col = fake_mw.col
    col.decks.id("Parent::Alpha::Deep")
    alpha_did = col.decks.id_for_name("Parent::Alpha")

    w = _make_tree(fake_mw)
    sidebar_row(w, "Decks", "Alpha").setExpanded(False)
    assert alpha_did in _saved(col)

    w.filter("deep")  # match inside Alpha → visually expanded
    assert sidebar_row(w, "Decks", "Alpha").isExpanded()
    assert alpha_did in _saved(col)  # ...but not persisted

    w.filter("")  # clearing restores the saved state, not expand-all
    assert not sidebar_row(w, "Decks", "Alpha").isExpanded()
    alpha_item = sidebar_row(w, "Decks", "Alpha")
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
    def __init__(self, text, in_app=True, at=None, source=None):
        self._mime = _FakeMime(text)
        self._src = source or (object() if in_app else None)
        self._at = at
        self.accepted = None

    def position(self):
        from aqt.qt import QPointF

        return QPointF(self._at)

    def setDropAction(self, action):
        self.drop_action = action

    def accept(self):
        self.accepted = True

    def acceptProposedAction(self):
        self.accepted = True

    def ignore(self):
        self.accepted = False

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


def _drag_over(w, item) -> bool:
    w.resize(300, 600)
    w.show()
    evt = _FakeDragEvent("123", at=w._tree.visualItemRect(item).center())
    w._tree.dragMoveEvent(evt)
    return evt.accepted


def test_card_drag_is_offered_a_drop_only_over_deck_rows(qapp, fake_mw):
    w = _make_tree(fake_mw)
    w.edit_mode = True
    assert _drag_over(w, sidebar_row(w, "Decks", "Alpha")) is True
    assert _drag_over(w, sidebar_row(w, "Decks")) is False
    assert _drag_over(w, sidebar_row(w, "Tags")) is False
    sidebar_row(w, "Flags").setExpanded(True)
    assert _drag_over(w, sidebar_row(w, "Flags", "Red")) is False


# ── sections ──


_SECTIONS = [
    "Saved Searches", "Today", "Flags", "Card State", "Decks", "Note Types", "Tags",
]


def test_sections_follow_ankis_order_with_the_decks_under_their_own(qapp, fake_mw):
    w = _make_tree(fake_mw)
    assert sidebar_labels(w._tree.invisibleRootItem()) == _SECTIONS
    assert sidebar_labels(sidebar_row(w, "Decks")) == ["Alpha", "Beta"]
    assert sidebar_row(w, "Decks").isExpanded()


# ── Tags section ──


def _tagged_tree(fake_mw):
    col = fake_mw.col
    add_basic_note(col, "Parent", "lemon", "", tags=["cooking::fruit::citrus"])
    add_basic_note(col, "Parent", "leek", "", tags=["cooking::veg"])
    return _make_tree(fake_mw)


def test_tag_rows_appear_a_level_at_a_time_as_they_are_opened(qapp, fake_mw):
    w = _tagged_tree(fake_mw)
    tags = sidebar_row(w, "Tags")
    assert not tags.isExpanded()
    assert sidebar_labels(tags) == []

    tags.setExpanded(True)  # the user opens the section
    assert sidebar_labels(tags) == ["Untagged", "baking", "cooking"]
    cooking = sidebar_row(w, "Tags", "cooking")
    assert not cooking.isExpanded()
    assert sidebar_labels(cooking) == []

    cooking.setExpanded(True)
    assert sidebar_labels(cooking) == ["fruit", "veg"]
    assert sidebar_labels(sidebar_row(w, "Tags", "cooking", "fruit")) == []


def test_only_tags_with_child_tags_can_be_opened(qapp, fake_mw):
    w = _tagged_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    model = w._tree.model()

    def openable(*labels) -> bool:
        return model.hasChildren(w._tree.indexFromItem(sidebar_row(w, *labels)))

    assert openable("Tags", "cooking")
    assert not openable("Tags", "baking")
    assert not openable("Tags", "Untagged")


def _clicked_search(w, *labels) -> list[str]:
    seen: list[str] = []
    w.search_requested.connect(lambda search, _join, _negate: seen.append(search))
    click_sidebar_row(w, sidebar_row(w, *labels))
    return seen


def test_clicking_a_tag_asks_for_its_search(qapp, fake_mw):
    w = _tagged_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(True)
    assert _clicked_search(w, "Tags", "cooking", "fruit") == ["tag:cooking::fruit"]


def test_clicking_untagged_and_the_section_ask_for_ankis_searches(qapp, fake_mw):
    w = _tagged_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    assert _clicked_search(w, "Tags", "Untagged") == ["-tag:_*"]
    assert _clicked_search(w, "Tags")[-1] == "tag:_*"


def test_clicking_a_deck_row_asks_for_no_search(qapp, fake_mw):
    w = _tagged_tree(fake_mw)
    selected: list[str] = []
    w.deck_selected.connect(lambda _did, name: selected.append(name))
    assert _clicked_search(w, "Decks", "Alpha") == []
    assert selected == ["Parent::Alpha"]


def test_refresh_shows_new_tags_and_keeps_open_tags_open(qapp, fake_mw):
    w = _tagged_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(True)
    sidebar_row(w, "Tags", "cooking", "fruit").setExpanded(True)

    add_basic_note(fake_mw.col, "Parent", "lime", "", tags=["cooking::fruit::lime"])
    add_basic_note(fake_mw.col, "Parent", "salt", "", tags=["pantry"])
    w.refresh_tags()

    assert sidebar_labels(sidebar_row(w, "Tags")) == [
        "Untagged", "baking", "cooking", "pantry",
    ]
    fruit = sidebar_row(w, "Tags", "cooking", "fruit")
    assert fruit.isExpanded()
    assert sidebar_labels(fruit) == ["citrus", "lime"]


def test_a_tag_closed_by_the_user_stays_closed_after_refresh(qapp, fake_mw):
    w = _tagged_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(False)
    w.refresh_tags()
    cooking = sidebar_row(w, "Tags", "cooking")
    assert not cooking.isExpanded()
    assert sidebar_labels(cooking) == []


def test_repopulating_the_decks_leaves_the_tags_section_as_it_was(qapp, fake_mw):
    w = _tagged_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(True)
    w.populate(deck_node(fake_mw.col, "Parent"), "Parent")
    assert sidebar_labels(w._tree.invisibleRootItem()) == _SECTIONS
    assert sidebar_labels(sidebar_row(w, "Tags", "cooking")) == ["fruit", "veg"]


def test_a_closed_tags_section_reads_nothing_until_it_is_opened(qapp, fake_mw):
    w = _tagged_tree(fake_mw)
    tags = sidebar_row(w, "Tags")
    w.refresh_tags()  # what every deck change triggers
    assert sidebar_labels(tags) == []

    add_basic_note(fake_mw.col, "Parent", "salt", "", tags=["pantry"])
    tags.setExpanded(True)
    assert sidebar_labels(tags) == ["Untagged", "baking", "cooking", "pantry"]


def test_deck_highlight_follows_the_tray_only_until_a_tag_is_clicked(qapp, fake_mw):
    col = fake_mw.col
    alpha = col.decks.id_for_name("Parent::Alpha")
    beta = col.decks.id_for_name("Parent::Beta")
    w = _tagged_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)

    w.highlight_deck(alpha)  # the tray scrolled to Alpha
    assert w._tree.currentItem() is sidebar_row(w, "Decks", "Alpha")

    click_sidebar_row(w, sidebar_row(w, "Tags", "cooking"))
    w.highlight_deck(beta)  # the filtered page reports its first section
    assert [r.text(0) for r in w._tree.selectedItems()] == ["cooking"]

    click_sidebar_row(w, sidebar_row(w, "Decks", "Alpha"))
    w.highlight_deck(beta)
    assert [r.text(0) for r in w._tree.selectedItems()] == ["Beta"]


# ── Sections of search rows ──


def test_only_the_decks_section_starts_open_and_the_rest_read_when_opened(
    qapp, fake_mw
):
    w = _make_tree(fake_mw)
    top = w._tree.invisibleRootItem()
    open_at_start = [
        top.child(i).text(0) for i in range(top.childCount())
        if top.child(i).isExpanded()
    ]
    assert open_at_start == ["Decks"]
    for name in ("Saved Searches", "Today", "Flags", "Card State", "Note Types"):
        assert sidebar_labels(sidebar_row(w, name)) == []

    sidebar_row(w, "Card State").setExpanded(True)
    assert sidebar_labels(sidebar_row(w, "Card State")) == [
        "New", "Learning", "Review", "Suspended", "Buried",
    ]
    assert sidebar_labels(sidebar_row(w, "Flags")) == []  # still unread


def test_today_rows_are_ankis(qapp, fake_mw):
    w = _make_tree(fake_mw)
    sidebar_row(w, "Today").setExpanded(True)
    assert sidebar_labels(sidebar_row(w, "Today")) == [
        "Due", "Added", "Edited", "Studied", "First Review", "Rescheduled",
        "Again", "Overdue",
    ]


def test_flag_rows_use_the_names_the_user_gave_the_flags_in_anki(qapp, fake_mw):
    fake_mw.col.set_config("flagLabels", {"2": "Check source"})
    w = _make_tree(fake_mw)
    sidebar_row(w, "Flags").setExpanded(True)
    assert sidebar_labels(sidebar_row(w, "Flags")) == [
        "No Flag", "Red", "Check source", "Green", "Blue", "Pink",
        "Turquoise", "Purple",
    ]
    assert _clicked_search(w, "Flags", "Check source") == ["flag:2"]


def test_note_type_rows_list_card_types_then_fields(qapp, fake_mw):
    w = _make_tree(fake_mw)
    sidebar_row(w, "Note Types").setExpanded(True)
    names = sidebar_labels(sidebar_row(w, "Note Types"))
    assert names == sorted(names, key=str.lower)
    assert {"Basic", "Cloze"} <= set(names)
    assert sidebar_labels(sidebar_row(w, "Note Types", "Basic")) == [
        "Card 1", "Front", "Back",
    ]
    assert not sidebar_row(w, "Note Types", "Basic").isExpanded()


def test_section_rows_that_stand_for_a_search_and_those_that_do_not(qapp, fake_mw):
    w = _make_tree(fake_mw)
    assert _clicked_search(w, "Flags") == ["-flag:0"]  # Anki's "any flag"
    assert _clicked_search(w, "Note Types")[-1] == "note:_*"
    seen = _clicked_search(w, "Card State")
    click_sidebar_row(w, sidebar_row(w, "Today"))
    click_sidebar_row(w, sidebar_row(w, "Saved Searches"))
    click_sidebar_row(w, sidebar_row(w, "Decks"))
    assert seen == []


def test_saved_searches_are_listed_and_follow_the_store_on_refresh(qapp, fake_mw):
    w = _make_tree(fake_mw)
    w.refresh_searches({"Baking": "tag:baking"})
    assert sidebar_labels(sidebar_row(w, "Saved Searches")) == []  # closed: unread

    sidebar_row(w, "Saved Searches").setExpanded(True)
    assert sidebar_labels(sidebar_row(w, "Saved Searches")) == ["Baking"]
    assert _clicked_search(w, "Saved Searches", "Baking") == ["tag:baking"]

    w.refresh_searches({"Baking": "tag:baking", "Due now": "is:due"})
    assert sidebar_labels(sidebar_row(w, "Saved Searches")) == ["Baking", "Due now"]
    w.refresh_searches({})
    saved = sidebar_row(w, "Saved Searches")
    assert sidebar_labels(saved) == []
    # Read and empty: no arrow that would open onto nothing.
    assert not w._tree.model().hasChildren(w._tree.indexFromItem(saved))


def test_refresh_rereads_an_open_note_types_section(qapp, fake_mw):
    col = fake_mw.col
    w = _make_tree(fake_mw)
    sidebar_row(w, "Note Types").setExpanded(True)
    notetype = col.models.copy(col.models.by_name("Basic"))
    notetype["name"] = "Anatomy"
    col.models.update_dict(notetype)

    sidebar_row(w, "Note Types", "Basic").setExpanded(True)
    sidebar_row(w, "Note Types", "Cloze").setExpanded(True)
    sidebar_row(w, "Note Types", "Cloze").setExpanded(False)

    w.refresh_searches({})
    assert "Anatomy" in sidebar_labels(sidebar_row(w, "Note Types"))
    assert sidebar_row(w, "Note Types").isExpanded()
    # Rows the user had open are open again; the rest stay closed.
    assert sidebar_row(w, "Note Types", "Basic").isExpanded()
    assert not sidebar_row(w, "Note Types", "Cloze").isExpanded()
    assert not sidebar_row(w, "Note Types", "Anatomy").isExpanded()


# ── Modifier-clicks ──


def _clicked_with(w, modifiers, *labels) -> list[tuple]:
    seen: list[tuple] = []
    w.search_requested.connect(lambda *args: seen.append(args))
    click_sidebar_row(w, sidebar_row(w, *labels), modifiers)
    return seen


def test_modifier_keys_ask_for_ankis_joins(qapp, fake_mw):
    from aqt.qt import Qt

    Join = addon_module("core.search").Join
    mod = Qt.KeyboardModifier
    w = _tagged_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)

    def asked(modifiers) -> tuple:
        return _clicked_with(w, modifiers, "Tags", "baking")[-1]

    assert asked(None) == ("tag:baking", Join.REPLACE, False)
    assert asked(mod.ControlModifier) == ("tag:baking", Join.AND, False)
    assert asked(mod.ShiftModifier) == ("tag:baking", Join.OR, False)
    assert asked(mod.ControlModifier | mod.ShiftModifier) == (
        "tag:baking", Join.SAME_KIND, False,
    )
    assert asked(mod.AltModifier) == ("tag:baking", Join.REPLACE, True)
    assert asked(mod.ControlModifier | mod.AltModifier) == (
        "tag:baking", Join.AND, True,
    )


def test_a_modifier_click_on_a_deck_row_searches_the_deck_instead_of_jumping(
    qapp, fake_mw
):
    from aqt.qt import Qt

    Join = addon_module("core.search").Join
    w = _make_tree(fake_mw)
    jumps: list[str] = []
    w.deck_selected.connect(lambda _did, name: jumps.append(name))

    seen = _clicked_with(w, Qt.KeyboardModifier.ControlModifier, "Decks", "Alpha")
    assert seen == [("deck:Parent::Alpha", Join.AND, False)]
    assert jumps == []

    click_sidebar_row(w, sidebar_row(w, "Decks", "Alpha"))  # a plain click jumps
    assert jumps == ["Parent::Alpha"]
    assert len(seen) == 1


# ── Rename, delete and move: tags; move: decks ──


def _edit_tree(fake_mw, *, tagged=True):
    w = _tagged_tree(fake_mw) if tagged else _make_tree(fake_mw)
    w.edit_mode = True
    w.resize(300, 600)
    w.show()
    return w


def _tags_of(col, front: str) -> list[str]:
    (nid,) = col.find_notes(f'"front:{front}"')
    return col.get_note(nid).tags


def _choose_from_menu(monkeypatch, label: str) -> None:
    """Make the next context menu return the action labelled *label*."""
    from aqt.qt import QMenu

    def pick(menu, *_args):
        (action,) = [a for a in menu.actions() if a.text() == label]
        return action

    monkeypatch.setattr(QMenu, "exec", pick)


def _context_menu(w, item) -> None:
    w._tree.customContextMenuRequested.emit(w._tree.visualItemRect(item).center())


def _drag_row(w, source, target, during=None) -> bool:
    """Drag row *source* of the tree onto *target*; True if the drop was taken.

    Qt's own startDrag runs the drag's event loop, which cannot run offscreen.
    It is replaced by what that loop delivers: *during* (something happening
    while the drag is under way), then a move over *target* and a drop on it.
    *target* may be a function giving the row, for one that *during* brings
    into being.
    """
    from unittest import mock

    from aqt.qt import Qt, QTreeWidget

    tree = w._tree
    tree.setCurrentItem(source)  # the press that starts a drag selects the row
    taken: list[bool] = []

    def drag_loop(_tree, _actions):
        if during is not None:
            during()
        onto = target() if callable(target) else target
        at = tree.visualItemRect(onto).center()
        move = _FakeDragEvent(None, source=tree, at=at)
        tree.dragMoveEvent(move)
        drop = _FakeDragEvent(None, source=tree, at=at)
        tree.dropEvent(drop)
        assert drop.accepted == move.accepted
        if drop.accepted:
            # A move would make Qt delete the dragged row itself.
            assert drop.drop_action == Qt.DropAction.CopyAction
        taken.append(move.accepted)

    with mock.patch.object(QTreeWidget, "startDrag", drag_loop):
        tree.startDrag(Qt.DropAction.MoveAction)
    (offered,) = taken
    return offered


def test_renaming_a_tag_from_its_menu_renames_it_and_its_children_on_the_notes(
    qapp, fake_mw, monkeypatch
):
    from aqt.qt import QInputDialog

    col = fake_mw.col
    w = _edit_tree(fake_mw)
    notices: list[str] = []
    w.notice.connect(notices.append)
    sidebar_row(w, "Tags").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(True)
    _choose_from_menu(monkeypatch, "Rename tag\u2026")
    monkeypatch.setattr(
        QInputDialog, "getText", staticmethod(lambda *a, **k: ("kitchen", True))
    )

    _context_menu(w, sidebar_row(w, "Tags", "cooking"))
    assert _tags_of(col, "lemon") == ["kitchen::fruit::citrus"]
    assert _tags_of(col, "leek") == ["kitchen::veg"]
    assert notices == ["Renamed the tag on 2 notes"]

    col.undo()  # it went on Anki's undo stack
    assert _tags_of(col, "lemon") == ["cooking::fruit::citrus"]


def test_renaming_a_child_tag_keeps_its_parent(qapp, fake_mw, monkeypatch):
    from aqt.qt import QInputDialog

    col = fake_mw.col
    w = _edit_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(True)
    _choose_from_menu(monkeypatch, "Rename tag\u2026")
    asked: list[str] = []

    def get_text(*args, **kwargs):
        asked.append(kwargs["text"])
        return ("greens", True)

    monkeypatch.setattr(QInputDialog, "getText", staticmethod(get_text))
    _context_menu(w, sidebar_row(w, "Tags", "cooking", "veg"))
    assert asked == ["veg"]  # the prompt offers the last component only
    assert _tags_of(col, "leek") == ["cooking::greens"]


def test_renaming_a_tag_to_a_name_in_use_merges_the_two_as_in_anki(
    qapp, fake_mw, monkeypatch
):
    from aqt.qt import QInputDialog

    col = fake_mw.col
    w = _edit_tree(fake_mw)
    tags = sidebar_row(w, "Tags")
    tags.setExpanded(True)
    assert sidebar_labels(tags) == ["Untagged", "baking", "cooking"]
    _choose_from_menu(monkeypatch, "Rename tag\u2026")
    monkeypatch.setattr(
        QInputDialog, "getText", staticmethod(lambda *a, **k: ("baking", True))
    )

    _context_menu(w, sidebar_row(w, "Tags", "cooking"))
    assert _tags_of(col, "leek") == ["baking::veg"]
    assert _tags_of(col, "banana bread") == ["baking"]  # the tag it joined
    w.refresh_tags()
    assert sidebar_labels(tags) == ["Untagged", "baking"]

    col.undo()
    assert _tags_of(col, "leek") == ["cooking::veg"]


def test_a_tag_name_with_a_space_is_refused(qapp, fake_mw, monkeypatch):
    from aqt.qt import QInputDialog, QMessageBox

    col = fake_mw.col
    w = _edit_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    _choose_from_menu(monkeypatch, "Rename tag\u2026")
    monkeypatch.setattr(
        QInputDialog, "getText", staticmethod(lambda *a, **k: ("two words", True))
    )
    warned: list[str] = []
    monkeypatch.setattr(
        QMessageBox, "warning", staticmethod(lambda _p, _t, text: warned.append(text))
    )
    _context_menu(w, sidebar_row(w, "Tags", "baking"))
    assert warned == ["A tag can't contain spaces."]
    assert _tags_of(col, "banana bread") == ["baking"]


def test_deleting_a_tag_from_its_menu_removes_it_and_its_children_after_confirmation(
    qapp, fake_mw, monkeypatch
):
    from aqt.qt import QMessageBox

    col = fake_mw.col
    w = _edit_tree(fake_mw)
    notices: list[str] = []
    w.notice.connect(notices.append)
    sidebar_row(w, "Tags").setExpanded(True)
    _choose_from_menu(monkeypatch, "Delete tag\u2026")
    answer = [QMessageBox.StandardButton.No]
    monkeypatch.setattr(
        QMessageBox, "question", staticmethod(lambda *a, **k: answer[0])
    )

    _context_menu(w, sidebar_row(w, "Tags", "cooking"))
    assert _tags_of(col, "lemon") == ["cooking::fruit::citrus"]  # declined

    answer[0] = QMessageBox.StandardButton.Yes
    _context_menu(w, sidebar_row(w, "Tags", "cooking"))
    assert _tags_of(col, "lemon") == []
    assert _tags_of(col, "leek") == []
    assert _tags_of(col, "banana bread") == ["baking"]
    assert notices == ["Removed the tag from 2 notes"]
    assert len(col.find_notes("")) == 7  # the notes are kept

    col.undo()
    assert _tags_of(col, "leek") == ["cooking::veg"]


def test_only_tag_and_deck_rows_have_a_menu_and_only_in_edit_mode(
    qapp, fake_mw, monkeypatch
):
    from aqt.qt import QMenu

    w = _edit_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    sidebar_row(w, "Flags").setExpanded(True)
    shown: list[list[str]] = []
    monkeypatch.setattr(
        QMenu, "exec",
        lambda menu, *_a: shown.append([a.text() for a in menu.actions() if a.text()]),
    )
    for path in (("Tags",), ("Tags", "Untagged"), ("Flags", "Red"), ("Decks",)):
        _context_menu(w, sidebar_row(w, *path))
    assert shown == []

    _context_menu(w, sidebar_row(w, "Tags", "baking"))
    assert shown == [["Rename tag\u2026", "Delete tag\u2026"]]

    w.edit_mode = False
    _context_menu(w, sidebar_row(w, "Tags", "baking"))
    _context_menu(w, sidebar_row(w, "Decks", "Alpha"))
    assert len(shown) == 1


def test_the_deck_menu_reports_a_new_subdeck(qapp, fake_mw, monkeypatch):
    """The path from the deck row's menu to the viewer's refresh signal."""
    w = _edit_tree(fake_mw, tagged=False)
    created: list[bool] = []
    w.subdeck_created.connect(lambda: created.append(True))
    asked: list[str] = []

    def prompt(_parent, parent_name, **_kw):
        asked.append(parent_name)
        return True

    monkeypatch.setattr(addon_module("sidebar.decks"), "prompt_new_subdeck", prompt)
    _choose_from_menu(monkeypatch, "Add child subdeck\u2026")
    _context_menu(w, sidebar_row(w, "Decks", "Alpha"))
    assert asked == ["Parent::Alpha"]
    assert created == [True]


def test_the_deck_menu_exports_the_deck_through_ankis_dialog(
    qapp, fake_mw, monkeypatch
):
    w = _edit_tree(fake_mw, tagged=False)
    created: list[bool] = []
    w.subdeck_created.connect(lambda: created.append(True))
    exported: list[int] = []
    # Anki's Export dialog is the boundary; it needs the real main window.
    monkeypatch.setattr(
        addon_module("sidebar.decks"), "open_export_deck", exported.append
    )
    _choose_from_menu(monkeypatch, "Export deck\u2026")
    _context_menu(w, sidebar_row(w, "Decks", "Alpha"))
    assert exported == [fake_mw.col.decks.id_for_name("Parent::Alpha")]
    assert created == []  # nothing changed, so nothing is rebuilt


def test_dropping_cards_on_a_deck_row_reports_the_deck_and_the_cards(qapp, fake_mw):
    w = _edit_tree(fake_mw, tagged=False)
    dropped: list[tuple] = []
    w.cards_dropped.connect(lambda did, cids: dropped.append((did, cids)))
    beta = sidebar_row(w, "Decks", "Beta")
    evt = _FakeDragEvent("11,22", at=w._tree.visualItemRect(beta).center())
    w._tree.dropEvent(evt)
    assert evt.accepted is True
    assert dropped == [(fake_mw.col.decks.id_for_name("Parent::Beta"), "11,22")]


def test_dragging_a_tag_onto_another_moves_it_and_its_children_there(qapp, fake_mw):
    col = fake_mw.col
    w = _edit_tree(fake_mw)
    notices: list[str] = []
    w.notice.connect(notices.append)
    sidebar_row(w, "Tags").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(True)

    assert _drag_row(
        w, sidebar_row(w, "Tags", "cooking", "fruit"), sidebar_row(w, "Tags", "baking")
    )
    assert _tags_of(col, "lemon") == ["baking::fruit::citrus"]
    assert notices == ["Moved the tag on 1 note"]

    col.undo()
    assert _tags_of(col, "lemon") == ["cooking::fruit::citrus"]


def test_dragging_a_tag_onto_the_tags_row_moves_it_to_the_top_level(qapp, fake_mw):
    col = fake_mw.col
    w = _edit_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(True)
    assert _drag_row(
        w, sidebar_row(w, "Tags", "cooking", "veg"), sidebar_row(w, "Tags")
    )
    assert _tags_of(col, "leek") == ["veg"]


def test_a_dragged_row_held_at_the_edge_scrolls_the_tree_to_rows_out_of_view(
    qapp, fake_mw
):
    from aqt.qt import QPoint
    from PyQt6.QtTest import QTest

    col = fake_mw.col
    for i in range(40):
        add_basic_note(col, "Parent", f"n{i}", "", tags=[f"t{i:02d}"])
    w = _edit_tree(fake_mw)
    w.resize(300, 200)
    tree = w._tree
    sidebar_row(w, "Tags").setExpanded(True)
    last = sidebar_row(w, "Tags", "t39")
    assert not tree.visualItemRect(last).intersects(tree.viewport().rect())
    bar = tree.verticalScrollBar()

    def hold_at_the_bottom_edge():
        edge = QPoint(40, tree.viewport().height() - 3)
        for _ in range(100):
            tree.dragMoveEvent(_FakeDragEvent(None, source=tree, at=edge))
            QTest.qWait(30)
            if bar.value() == bar.maximum():
                break
        assert tree.visualItemRect(last).intersects(tree.viewport().rect())

    assert _drag_row(w, sidebar_row(w, "Tags", "baking"), last, hold_at_the_bottom_edge)
    assert _tags_of(col, "banana bread") == ["t39::baking"]


def test_the_tree_stops_scrolling_when_a_drag_ends_at_its_edge(qapp, fake_mw):
    from unittest import mock

    from aqt.qt import QPoint, Qt, QTreeWidget
    from PyQt6.QtTest import QTest

    col = fake_mw.col
    for i in range(40):
        add_basic_note(col, "Parent", f"n{i}", "", tags=[f"t{i:02d}"])
    w = _edit_tree(fake_mw)
    w.resize(300, 200)
    tree = w._tree
    sidebar_row(w, "Tags").setExpanded(True)
    tree.setCurrentItem(sidebar_row(w, "Tags", "baking"))
    edge = QPoint(40, tree.viewport().height() - 3)

    def given_up_at_the_edge(_tree, _actions):
        tree.dragMoveEvent(_FakeDragEvent(None, source=tree, at=edge))

    with mock.patch.object(QTreeWidget, "startDrag", given_up_at_the_edge):
        tree.startDrag(Qt.DropAction.MoveAction)
    bar = tree.verticalScrollBar()
    assert bar.value() < bar.maximum()  # there is room left to scroll into
    at_the_end = bar.value()
    QTest.qWait(150)
    assert bar.value() == at_the_end


def _wait_until(condition, timeout_s: float = 10.0) -> bool:
    """Run the event loop until *condition* holds; False if it never does."""
    import time

    from PyQt6.QtTest import QTest

    deadline = time.monotonic() + timeout_s
    while not condition():
        if time.monotonic() > deadline:
            return False
        QTest.qWait(5)
    return True


def _rest_tree(fake_mw, monkeypatch, delay_ms: int):
    """An edit-mode tree whose rows open after a drag rests *delay_ms* on them."""
    monkeypatch.setattr(addon_module("sidebar.drag_assist"), "_OPEN_DELAY_MS", delay_ms)
    w = _edit_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    return w


def _drag_to(w, item) -> None:
    tree = w._tree
    at = tree.visualItemRect(item).center()
    tree.dragMoveEvent(_FakeDragEvent(None, source=tree, at=at))


def test_a_dragged_row_resting_on_a_closed_row_opens_it(qapp, fake_mw, monkeypatch):
    col = fake_mw.col
    w = _rest_tree(fake_mw, monkeypatch, delay_ms=1)
    cooking = sidebar_row(w, "Tags", "cooking")
    assert not cooking.isExpanded()

    def rest_on_cooking():
        _drag_to(w, cooking)
        assert _wait_until(cooking.isExpanded)

    assert _drag_row(
        w, sidebar_row(w, "Tags", "baking"),
        lambda: sidebar_row(w, "Tags", "cooking", "veg"), rest_on_cooking,
    )
    assert _tags_of(col, "banana bread") == ["cooking::veg::baking"]


def test_a_dragged_row_passing_over_a_closed_row_does_not_open_it(
    qapp, fake_mw, monkeypatch
):
    from PyQt6.QtTest import QTest

    w = _rest_tree(fake_mw, monkeypatch, delay_ms=60_000)
    cooking = sidebar_row(w, "Tags", "cooking")

    def pass_over_cooking():
        _drag_to(w, cooking)
        QTest.qWait(50)  # the events of a drag that moves on

    _drag_row(w, sidebar_row(w, "Tags", "baking"), sidebar_row(w, "Tags"), pass_over_cooking)
    assert not cooking.isExpanded()


def test_a_dragged_row_opens_only_rows_it_could_be_dropped_on(
    qapp, fake_mw, monkeypatch
):
    """Resting a tag on "Flags" would read that section for nothing."""
    from PyQt6.QtTest import QTest

    w = _rest_tree(fake_mw, monkeypatch, delay_ms=1)
    flags = sidebar_row(w, "Flags")
    cooking = sidebar_row(w, "Tags", "cooking")

    def rest_on_flags_then_cooking():
        _drag_to(w, flags)
        QTest.qWait(50)
        _drag_to(w, cooking)
        assert _wait_until(cooking.isExpanded)  # the timer does run

    _drag_row(w, sidebar_row(w, "Tags", "baking"), cooking, rest_on_flags_then_cooking)
    assert not flags.isExpanded()


def test_rows_scrolling_past_a_drag_held_at_the_edge_are_not_opened(
    qapp, fake_mw
):
    """Held still at the edge the drag sends no more move events, while the
    row under it keeps changing: the row it was first over must not open."""
    from aqt.qt import QPoint

    col = fake_mw.col
    for i in range(40):
        add_basic_note(col, "Parent", f"n{i}", "", tags=[f"t{i:02d}::sub"])
    w = _edit_tree(fake_mw)
    w.resize(300, 200)
    tree = w._tree
    sidebar_row(w, "Tags").setExpanded(True)
    bar = tree.verticalScrollBar()
    edge = QPoint(40, tree.viewport().height() - 3)
    first: list = []

    def hold_still_at_the_bottom_edge():
        first.append(tree.itemAt(edge))
        tree.dragMoveEvent(_FakeDragEvent(None, source=tree, at=edge))
        # Scrolling to the end takes several times the delay to open a row.
        assert _wait_until(lambda: bar.value() == bar.maximum())

    _drag_row(
        w, sidebar_row(w, "Tags", "baking"), sidebar_row(w, "Tags"),
        hold_still_at_the_bottom_edge,
    )
    assert tree.itemAt(edge) is not first[0]
    assert not first[0].isExpanded()


def test_a_dragged_row_whose_tree_was_rebuilt_under_it_is_dropped_nowhere(
    qapp, fake_mw
):
    """An operation finishing while a drag is under way rebuilds the rows;
    the row being dragged is then gone."""
    import gc

    col = fake_mw.col
    w = _edit_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(True)

    def rebuild():
        w.refresh_tags()
        gc.collect()

    assert not _drag_row(
        w, sidebar_row(w, "Tags", "cooking", "veg"),
        lambda: sidebar_row(w, "Tags", "baking"), rebuild,
    )
    assert _tags_of(col, "leek") == ["cooking::veg"]


def test_a_tag_is_not_offered_a_drop_where_moving_it_makes_no_sense(qapp, fake_mw):
    col = fake_mw.col
    w = _edit_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(True)
    sidebar_row(w, "Tags", "cooking", "fruit").setExpanded(True)
    sidebar_row(w, "Flags").setExpanded(True)
    cooking = sidebar_row(w, "Tags", "cooking")
    fruit = sidebar_row(w, "Tags", "cooking", "fruit")

    assert not _drag_row(w, cooking, cooking)  # itself
    assert not _drag_row(w, cooking, sidebar_row(w, "Tags", "cooking", "fruit", "citrus"))
    assert not _drag_row(w, fruit, cooking)  # where it already is
    assert not _drag_row(w, cooking, sidebar_row(w, "Tags"))  # already top level
    assert not _drag_row(w, cooking, sidebar_row(w, "Tags", "Untagged"))
    assert not _drag_row(w, cooking, sidebar_row(w, "Decks", "Alpha"))
    assert not _drag_row(w, cooking, sidebar_row(w, "Flags", "Red"))
    assert _tags_of(col, "lemon") == ["cooking::fruit::citrus"]

    w.edit_mode = False
    assert not _drag_row(w, fruit, sidebar_row(w, "Tags", "baking"))
    assert _tags_of(col, "lemon") == ["cooking::fruit::citrus"]


def test_dragging_a_deck_onto_another_makes_it_a_subdeck_of_it(qapp, fake_mw):
    col = fake_mw.col
    beta_did = col.decks.id_for_name("Parent::Beta")
    w = _edit_tree(fake_mw, tagged=False)
    notices: list[str] = []
    w.notice.connect(notices.append)

    assert _drag_row(w, sidebar_row(w, "Decks", "Beta"), sidebar_row(w, "Decks", "Alpha"))
    assert col.decks.name(beta_did) == "Parent::Alpha::Beta"
    assert notices == ['Moved the deck: it is now "Parent::Alpha::Beta"']

    col.undo()
    assert col.decks.name(beta_did) == "Parent::Beta"


def test_a_deck_moved_next_to_one_of_its_name_says_what_it_is_now_called(
    qapp, fake_mw
):
    col = fake_mw.col
    col.decks.id("Parent::Alpha::Beta")
    beta_did = col.decks.id_for_name("Parent::Beta")
    w = _edit_tree(fake_mw, tagged=False)
    notices: list[str] = []
    w.notice.connect(notices.append)

    assert _drag_row(w, sidebar_row(w, "Decks", "Beta"), sidebar_row(w, "Decks", "Alpha"))
    assert col.decks.name(beta_did) == "Parent::Alpha::Beta+"  # Anki's renaming
    assert notices == ['Moved the deck: it is now "Parent::Alpha::Beta+"']


def test_the_deck_moved_is_the_one_the_drag_started_on(qapp, fake_mw):
    """The highlight follows the tray's scrolling, which can still be settling
    while a drag is under way; it must not change which deck is moved."""
    col = fake_mw.col
    beta_did = col.decks.id_for_name("Parent::Beta")
    deep_did = col.decks.id("Parent::Alpha::Deep")
    w = _edit_tree(fake_mw, tagged=False)

    assert _drag_row(
        w, sidebar_row(w, "Decks", "Beta"), sidebar_row(w, "Decks", "Alpha"),
        during=lambda: w.highlight_deck(deep_did),
    )
    assert col.decks.name(beta_did) == "Parent::Alpha::Beta"
    assert col.decks.name(deep_did) == "Parent::Alpha::Deep"


def test_dragging_a_deck_onto_the_decks_row_puts_it_under_the_deck_on_show(
    qapp, fake_mw
):
    col = fake_mw.col
    deep_did = col.decks.id("Parent::Alpha::Deep")
    w = _edit_tree(fake_mw, tagged=False)
    deep = sidebar_row(w, "Decks", "Alpha", "Deep")
    assert _drag_row(w, deep, sidebar_row(w, "Decks"))
    assert col.decks.name(deep_did) == "Parent::Deep"


def test_a_deck_is_not_offered_a_drop_where_moving_it_makes_no_sense(qapp, fake_mw):
    col = fake_mw.col
    deep_did = col.decks.id("Parent::Alpha::Deep")
    col.decks.new_filtered("Parent::Cram")
    w = _edit_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    alpha = sidebar_row(w, "Decks", "Alpha")
    deep = sidebar_row(w, "Decks", "Alpha", "Deep")

    assert not _drag_row(w, alpha, alpha)
    assert not _drag_row(w, alpha, deep)  # into its own subtree
    assert not _drag_row(w, deep, alpha)  # where it already is
    assert not _drag_row(w, alpha, sidebar_row(w, "Decks"))  # already there
    assert not _drag_row(w, alpha, sidebar_row(w, "Tags", "baking"))
    assert not _drag_row(w, sidebar_row(w, "Tags", "baking"), alpha)
    # Anki refuses to put a deck under a filtered deck.
    assert not _drag_row(w, alpha, sidebar_row(w, "Decks", "Cram"))
    assert col.decks.name(deep_did) == "Parent::Alpha::Deep"
    assert _tags_of(col, "banana bread") == ["baking"]


def test_only_deck_and_tag_rows_can_be_dragged_and_only_in_edit_mode(qapp, fake_mw):
    from aqt.qt import Qt

    w = _edit_tree(fake_mw)
    for name in ("Tags", "Flags", "Note Types"):
        sidebar_row(w, name).setExpanded(True)

    def draggable(*path) -> bool:
        return bool(sidebar_row(w, *path).flags() & Qt.ItemFlag.ItemIsDragEnabled)

    assert draggable("Decks", "Alpha") and draggable("Tags", "baking")
    for path in (("Decks",), ("Tags",), ("Tags", "Untagged"), ("Flags",),
                 ("Flags", "Red"), ("Note Types", "Basic")):
        assert not draggable(*path), path
    assert w._tree.dragEnabled()
    w.edit_mode = False
    assert not w._tree.dragEnabled()


# ── The filter over the whole tree ──


def _on_show(w) -> list[str]:
    """The rows on show, each indented by its depth: hidden rows and the rows
    under a closed row are left out."""
    lines: list[str] = []

    def walk(item, depth: int) -> None:
        for i in range(item.childCount()):
            row = item.child(i)
            if row.isHidden():
                continue
            lines.append("  " * depth + row.text(0))
            if row.isExpanded():
                walk(row, depth + 1)

    walk(w._tree.invisibleRootItem(), 0)
    return lines


def _filter_tree(fake_mw):
    col = fake_mw.col
    col.decks.id("Parent::Alpha::Seeded")
    add_basic_note(col, "Parent", "raisin", "", tags=["cooking::fruit::dried"])
    return _tagged_tree(fake_mw)


def test_the_filter_shows_the_matching_rows_of_every_section_under_the_rows_above_them(
    qapp, fake_mw
):
    w = _filter_tree(fake_mw)
    w.filter("ED")  # case is ignored
    assert _on_show(w) == [
        "Saved Searches",  # named by the filter itself, and empty
        "Today",
        "  Added",
        "  Edited",
        "  Studied",
        "  Rescheduled",
        "Flags",
        "  Red",
        "Card State",
        "  Suspended",
        "  Buried",
        "Decks",
        "  Alpha",
        "    Seeded",
        "Note Types",
        "  Basic (and reversed card)",
        "  Basic (optional reversed card)",
        "Tags",
        "  Untagged",
        "  cooking",
        "    fruit",
        "      dried",
    ]


def test_a_row_that_matches_keeps_the_rows_below_it_within_reach(qapp, fake_mw):
    w = _filter_tree(fake_mw)
    w.filter("fruit")
    assert _on_show(w) == ["Tags", "  cooking", "    fruit"]
    fruit = sidebar_row(w, "Tags", "cooking", "fruit")
    assert w._tree.model().hasChildren(w._tree.indexFromItem(fruit))  # it has its arrow
    fruit.setExpanded(True)
    assert _on_show(w) == ["Tags", "  cooking", "    fruit", "      citrus", "      dried"]

    w.filter("basic (and")
    assert _on_show(w) == ["Note Types", "  Basic (and reversed card)"]
    sidebar_row(w, "Note Types", "Basic (and reversed card)").setExpanded(True)
    assert _on_show(w)[2:] == ["    Card 1", "    Card 2", "    Front", "    Back"]

    w.filter("alpha")
    assert _on_show(w) == ["Decks", "  Alpha"]
    sidebar_row(w, "Decks", "Alpha").setExpanded(True)
    assert _on_show(w) == ["Decks", "  Alpha", "    Seeded"]


def test_a_section_named_by_the_filter_is_shown_whole(qapp, fake_mw):
    w = _filter_tree(fake_mw)
    w.filter("tags")
    assert _on_show(w) == ["Tags"]
    sidebar_row(w, "Tags").setExpanded(True)
    assert _on_show(w) == ["Tags", "  Untagged", "  baking", "  cooking"]


def test_clearing_the_filter_puts_the_tree_back_as_the_user_had_it(qapp, fake_mw):
    col = fake_mw.col
    w = _filter_tree(fake_mw)
    sidebar_row(w, "Flags").setExpanded(True)
    sidebar_row(w, "Note Types").setExpanded(True)
    sidebar_row(w, "Note Types", "Cloze").setExpanded(True)
    sidebar_row(w, "Tags").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(True)
    sidebar_row(w, "Decks", "Alpha").setExpanded(False)
    before = _on_show(w)
    saved = _saved(col)
    assert "    Text" in before and "    veg" in before and "    Seeded" not in before

    w.filter("ed")
    assert _on_show(w) != before
    w.filter("due")  # a filter that follows another, and hides most sections
    w.filter("")
    assert _on_show(w) == before
    assert _saved(col) == saved


def test_rows_opened_and_closed_while_filtering_are_not_remembered(qapp, fake_mw):
    col = fake_mw.col
    w = _filter_tree(fake_mw)
    sidebar_row(w, "Note Types").setExpanded(True)
    before = _on_show(w)
    saved = _saved(col)

    w.filter("see")
    alpha = sidebar_row(w, "Decks", "Alpha")
    assert alpha.isExpanded()  # by the filter, for "Seeded"
    alpha.setExpanded(False)

    w.filter("(type")
    basic = sidebar_row(w, "Note Types", "Basic (type in the answer)")
    assert not basic.isExpanded()
    basic.setExpanded(True)

    w.filter("due")
    assert sidebar_row(w, "Today").isExpanded()
    sidebar_row(w, "Today").setExpanded(False)

    w.filter("cook")
    cooking = sidebar_row(w, "Tags", "cooking")
    assert not cooking.isExpanded()
    cooking.setExpanded(True)

    w.filter("")
    assert _on_show(w) == before  # Tags and Today closed, as they were
    assert _saved(col) == saved
    sidebar_row(w, "Tags").setExpanded(True)
    assert not sidebar_row(w, "Tags", "cooking").isExpanded()


def test_the_filter_stays_on_when_a_section_is_rebuilt(qapp, fake_mw):
    col = fake_mw.col
    w = _filter_tree(fake_mw)
    w.filter("bak")
    assert _on_show(w) == ["Tags", "  baking"]

    add_basic_note(col, "Parent", "rye", "", tags=["bakery"])
    col.decks.id("Parent::Bakes")
    w.refresh_tags()
    w.refresh_searches({"Baked goods": "tag:baking"})
    w.populate(deck_node(col, "Parent"), "Parent")
    assert _on_show(w) == [
        "Saved Searches", "  Baked goods",
        "Decks", "  Bakes",
        "Tags", "  bakery", "  baking",
    ]


def test_a_filter_with_many_matches_opens_only_so_many_tag_rows_itself(
    qapp, fake_mw, monkeypatch
):
    """One letter matches most of a big collection's tags: every level with a match
    is there to be opened, but only the first of them are opened unasked."""
    col = fake_mw.col
    for top in ("p", "q", "r"):
        for leaf in ("zqa", "zqb"):
            add_basic_note(col, "Parent", top + leaf, "", tags=[f"{top}::{leaf}"])
    monkeypatch.setattr(addon_module("sidebar.tag_filter"), "_AUTO_OPEN_ROWS", 3)
    w = _make_tree(fake_mw)
    w.filter("zq")
    assert _on_show(w) == ["Tags", "  p", "    zqa", "    zqb", "  q", "    zqa", "    zqb", "  r"]
    sidebar_row(w, "Tags", "r").setExpanded(True)
    assert _on_show(w)[-3:] == ["  r", "    zqa", "    zqb"]


def test_the_tags_a_filter_hides_do_not_count_toward_what_it_opens(
    qapp, fake_mw, monkeypatch
):
    """One match deep under a tag with many children is opened all the way."""
    col = fake_mw.col
    for i in range(6):
        add_basic_note(col, "Parent", f"n{i}", "", tags=[f"big::n{i}"])
    add_basic_note(col, "Parent", "t", "", tags=["big::deep::zqtarget"])
    monkeypatch.setattr(addon_module("sidebar.tag_filter"), "_AUTO_OPEN_ROWS", 3)
    w = _make_tree(fake_mw)
    w.filter("zqt")
    assert _on_show(w) == ["Tags", "  big", "    deep", "      zqtarget"]


def test_a_filter_that_matches_nothing_shows_nothing(qapp, fake_mw):
    w = _filter_tree(fake_mw)
    w.filter("zzz")
    assert _on_show(w) == []
    w.filter("a::b")  # a row's name is one part of a path
    assert _on_show(w) == []


# ── Icons ──


def _ankis_icon(name: str, color: str | None = None):
    """What Anki draws for the icon *name*, tinted with its colour *color*."""
    from aqt import colors
    from aqt.theme import ColoredIcon, theme_manager

    path = f"icons:{name}.svg"
    icon = theme_manager.icon_from_resources(
        path if color is None else ColoredIcon(path=path, color=getattr(colors, color))
    )
    return icon.pixmap(16).toImage()


def test_every_row_has_the_icon_and_colour_it_has_in_ankis_sidebar(qapp, fake_mw):
    col = fake_mw.col
    col.decks.new_filtered("Parent::Cram")
    w = _tagged_tree(fake_mw)
    w.refresh_searches({"Baking": "tag:baking"})
    for section in ("Saved Searches", "Today", "Flags", "Card State", "Note Types", "Tags"):
        sidebar_row(w, section).setExpanded(True)
    sidebar_row(w, "Note Types", "Basic").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(True)

    expected = {
        ("Saved Searches",): ("heart-outline", None),
        ("Saved Searches", "Baking"): ("heart-outline", None),
        ("Today",): ("clock-outline", None),
        ("Today", "Due"): ("clock-outline", None),
        ("Today", "Overdue"): ("clock-outline", None),
        ("Flags",): ("flag-variant-outline", None),
        ("Flags", "No Flag"): ("flag-variant-off-outline", None),
        ("Flags", "Red"): ("flag-variant", "FLAG_1"),
        ("Flags", "Orange"): ("flag-variant", "FLAG_2"),
        ("Flags", "Green"): ("flag-variant", "FLAG_3"),
        ("Flags", "Blue"): ("flag-variant", "FLAG_4"),
        ("Flags", "Pink"): ("flag-variant", "FLAG_5"),
        ("Flags", "Turquoise"): ("flag-variant", "FLAG_6"),
        ("Flags", "Purple"): ("flag-variant", "FLAG_7"),
        ("Card State",): ("circle-outline", None),
        ("Card State", "New"): ("circle", "STATE_NEW"),
        ("Card State", "Learning"): ("circle", "STATE_LEARN"),
        ("Card State", "Review"): ("circle", "STATE_REVIEW"),
        ("Card State", "Suspended"): ("circle", "STATE_SUSPENDED"),
        ("Card State", "Buried"): ("circle", "STATE_BURIED"),
        ("Decks",): ("book-outline", None),
        ("Decks", "Alpha"): ("book-outline", None),
        ("Decks", "Cram"): ("book-cog-outline", None),
        ("Note Types",): ("newspaper", None),
        ("Note Types", "Basic"): ("newspaper", None),
        ("Note Types", "Basic", "Card 1"): ("application-braces-outline", None),
        ("Note Types", "Basic", "Front"): ("form-textbox", None),
        ("Tags",): ("tag-outline", None),
        ("Tags", "Untagged"): ("tag-off-outline", None),
        ("Tags", "baking"): ("tag-outline", None),
        ("Tags", "cooking", "veg"): ("tag-outline", None),
    }
    # Anki's icons were found, and tell the kinds and the colours apart.
    assert _ankis_icon("tag-outline") != _ankis_icon("tag-off-outline")
    assert _ankis_icon("flag-variant", "FLAG_1") != _ankis_icon("flag-variant", "FLAG_2")
    wrong = [
        path for path, (name, color) in expected.items()
        if sidebar_row(w, *path).icon(0).pixmap(16).toImage() != _ankis_icon(name, color)
    ]
    assert wrong == []


def test_tag_rows_found_by_the_filter_have_their_icons_too(qapp, fake_mw):
    w = _tagged_tree(fake_mw)
    w.filter("veg")
    shown = sidebar_row(w, "Tags", "cooking", "veg").icon(0).pixmap(16).toImage()
    assert shown == _ankis_icon("tag-outline")


# ── What was open is remembered across restarts ──


def _reopened(fake_mw):
    """The tree as it comes up the next time the browser is opened."""
    return _make_tree(fake_mw)


def test_a_new_profile_starts_with_only_the_decks_section_open(qapp, fake_mw):
    w = _tagged_tree(fake_mw)
    assert _on_show(w) == [
        "Saved Searches", "Today", "Flags", "Card State",
        "Decks", "  Alpha", "  Beta",
        "Note Types", "Tags",
    ]


def test_the_sections_and_rows_left_open_are_open_the_next_time(qapp, fake_mw):
    w = _tagged_tree(fake_mw)
    sidebar_row(w, "Flags").setExpanded(True)
    sidebar_row(w, "Decks").setExpanded(False)
    sidebar_row(w, "Note Types").setExpanded(True)
    sidebar_row(w, "Note Types", "Cloze").setExpanded(True)
    sidebar_row(w, "Tags").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(True)
    sidebar_row(w, "Tags", "cooking", "fruit").setExpanded(True)
    sidebar_row(w, "Today").setExpanded(True)
    sidebar_row(w, "Today").setExpanded(False)  # opened, then closed again
    left = _on_show(w)
    assert "      citrus" in left and "    Back Extra" in left and "  Red" in left
    assert "  Alpha" not in left and "  Due" not in left

    assert _on_show(_reopened(fake_mw)) == left


def test_a_tag_closed_with_tags_open_below_it_finds_them_open_when_reopened(
    qapp, fake_mw
):
    w = _tagged_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(True)
    sidebar_row(w, "Tags", "cooking", "fruit").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(False)

    w = _reopened(fake_mw)
    assert _on_show(w)[-4:] == ["Tags", "  Untagged", "  baking", "  cooking"]
    sidebar_row(w, "Tags", "cooking").setExpanded(True)
    assert _on_show(w)[-3:] == ["    fruit", "      citrus", "    veg"]


def test_what_a_filter_opens_and_what_is_toggled_under_it_is_not_remembered(
    qapp, fake_mw
):
    w = _tagged_tree(fake_mw)
    sidebar_row(w, "Flags").setExpanded(True)
    left = _on_show(w)

    w.filter("citrus")  # opens Tags, cooking and fruit; hides the rest
    sidebar_row(w, "Tags", "cooking", "fruit").setExpanded(False)
    sidebar_row(w, "Tags").setExpanded(False)
    assert _on_show(_reopened(fake_mw)) == left  # reopened with the filter still on
    w.filter("red")
    sidebar_row(w, "Flags").setExpanded(False)  # open before the filter
    w.filter("tags")
    sidebar_row(w, "Tags").setExpanded(True)  # closed before the filter
    w.filter("")
    assert _on_show(_reopened(fake_mw)) == left


def test_an_open_tag_that_is_gone_is_forgotten(qapp, fake_mw):
    col = fake_mw.col
    w = _tagged_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    sidebar_row(w, "Tags", "cooking").setExpanded(True)
    sidebar_row(w, "Tags", "cooking", "fruit").setExpanded(True)

    col.tags.remove("cooking::fruit")
    _reopened(fake_mw)  # the level it was on is built without it
    add_basic_note(col, "Parent", "lime", "", tags=["cooking::fruit::citrus"])
    w = _reopened(fake_mw)
    assert sidebar_row(w, "Tags", "cooking").isExpanded()
    assert not sidebar_row(w, "Tags", "cooking", "fruit").isExpanded()


def test_only_so_many_open_tags_are_remembered_the_latest_ones(
    qapp, fake_mw, monkeypatch
):
    col = fake_mw.col
    for top in ("p", "q", "r"):
        add_basic_note(col, "Parent", top, "", tags=[f"{top}::leaf"])
    monkeypatch.setattr(addon_module("sidebar.tags"), "_OPEN_TAGS_REMEMBERED", 2)
    w = _make_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    for top in ("p", "q", "r"):
        sidebar_row(w, "Tags", top).setExpanded(True)

    w = _reopened(fake_mw)
    assert [sidebar_row(w, "Tags", top).isExpanded() for top in ("p", "q", "r")] == [
        False, True, True,
    ]


def test_an_open_note_type_that_is_gone_is_forgotten(qapp, fake_mw):
    col = fake_mw.col

    def rename(old: str, new: str) -> None:
        notetype = col.models.by_name(old)
        notetype["name"] = new
        col.models.update_dict(notetype)

    w = _make_tree(fake_mw)
    sidebar_row(w, "Note Types").setExpanded(True)
    sidebar_row(w, "Note Types", "Cloze").setExpanded(True)

    rename("Cloze", "Gaps")
    _reopened(fake_mw)  # the section is built without a "Cloze"
    rename("Gaps", "Cloze")
    w = _reopened(fake_mw)
    assert not sidebar_row(w, "Note Types", "Cloze").isExpanded()
