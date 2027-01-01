"""Sidebar tree: its sections, deck collapse persistence and name filter,
card drops, and the Tags section.

The deck rows' expansion state is persisted per collection (key
cardBrowser_sidebar_collapsed, separate from the tray's set) and restored on
every populate; the name filter's match-expansion is temporary. Tag rows are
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
    def __init__(self, text, in_app=True, at=None):
        self._mime = _FakeMime(text)
        self._src = object() if in_app else None
        self._at = at
        self.accepted = None

    def position(self):
        from aqt.qt import QPointF

        return QPointF(self._at)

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


def test_deck_name_filter_leaves_the_tags_section_alone(qapp, fake_mw):
    w = _tagged_tree(fake_mw)
    sidebar_row(w, "Tags").setExpanded(True)
    w.filter("alpha")
    assert sidebar_row(w, "Decks", "Beta").isHidden()
    assert not sidebar_row(w, "Tags").isHidden()
    assert not sidebar_row(w, "Tags", "cooking").isHidden()
    sidebar_row(w, "Tags", "cooking").setExpanded(True)  # still opens on demand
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
