"""Viewer widget smoke tests: construction and the auto-refresh plumbing.

These exist chiefly to catch refactor breaks in code paths that only fire on
external collection changes (the operation_did_execute handler), which the
tray-level tests never reach.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from conftest import add_basic_note, addon_module, install_fake_mw


def test_widget_constructs_and_renders(widget, fake_mw):
    assert widget.tray._tree_root is not None
    assert "Parent" in widget.tray.title


def test_opening_sends_no_js_to_the_blank_preload_document(
    qapp, col, fake_webview_cls, monkeypatch
):
    """Regression: opening the browser logged `Uncaught ReferenceError:
    setEditMode is not defined`. A webview runs an eval at once unless a page
    load is pending, so state applied before the first render reached the
    blank initial document, which has none of the tray's script."""
    from webview_harness import DomPage, js_str

    install_fake_mw(col, monkeypatch)
    col.set_config("cardBrowser_density", "compact")
    preload_evals: list[str] = []

    class RecordingWebView(fake_webview_cls):
        def eval(self, js):
            if not self.pages:
                preload_evals.append(js)
            super().eval(js)

    monkeypatch.setattr(addon_module("tray.tray"), "TrayWebView", RecordingWebView)
    w = addon_module("viewer.widget").CardBrowserWidget()
    try:
        w._populate_combo()  # normally deferred via QTimer.singleShot
        first_page = w.tray._web.pages[0]
    finally:
        w.cleanup()

    blank = DomPage("")
    try:
        blank.wait_loaded()
        errors = [
            blank.run_js(
                "(function(){try{(0,eval)(%s);return null}"
                "catch(e){return String(e)}})()" % js_str(js)
            )
            for js in preload_evals
        ]
    finally:
        blank.close()
    assert [e for e in errors if e] == []

    # The pre-render state still reaches the first page, baked in.
    page = DomPage(first_page)
    try:
        page.wait_loaded()
        classes = page.run_js("document.body.className").split()
    finally:
        page.close()
    assert "view-mode" not in classes  # default_edit_mode is on
    assert "density-compact" in classes


def test_filter_change_consumes_pending_search_debounce(widget, fake_mw):
    """Regression: a chip click (or clear-all) landing while the 300ms search
    debounce was pending rendered the identical page twice — a visible flash
    that also dropped in-flight lazy fills."""
    from webview_harness import spin

    widget._card_search.setText("che")  # textChanged starts the debounce
    assert widget._search_timer.isActive()
    pages_before = len(widget.tray._web.pages)
    widget._apply_filters()  # e.g. a chip click
    assert not widget._search_timer.isActive()
    spin(400)  # the debounce window passes without a second render
    assert len(widget.tray._web.pages) == pages_before + 1


def test_tag_pill_request_sets_combo_and_filters(widget, fake_mw):
    """A tag pill click in the page routes to the Qt combo and applies."""
    widget.tray.tag_filter_requested.emit("baking")
    assert widget._tag_combo.currentData() == "baking"
    assert widget.tray._filters.tag_filter == "baking"


# ── Sidebar tags (what the page then shows: test_dom_sidebar.py) ──


def test_clicking_a_sidebar_tag_applies_its_search_without_the_debounce(
    widget, fake_mw
):
    from conftest import click_sidebar_row, sidebar_row

    add_basic_note(fake_mw.col, "Parent", "lemon", "", tags=["cooking::fruit"])
    widget._refresh_current_deck()
    tree = widget._sidebar
    sidebar_row(tree, "Tags").setExpanded(True)
    sidebar_row(tree, "Tags", "cooking").setExpanded(True)
    click_sidebar_row(tree, sidebar_row(tree, "Tags", "cooking", "fruit"))

    assert widget._card_search.text() == "tag:cooking::fruit"
    assert widget.tray._filters.search_text == "tag:cooking::fruit"
    assert not widget._search_timer.isActive()


def test_a_modifier_click_with_an_invalid_search_in_the_box_changes_nothing(
    widget, fake_mw
):
    from aqt.qt import Qt
    from conftest import click_sidebar_row, sidebar_row

    tree = widget._sidebar
    sidebar_row(tree, "Card State").setExpanded(True)
    widget.set_search_query("banana")
    widget._card_search.setText("(banana")
    widget._apply_filters()  # rejected: the banana results stay
    page_before = widget.tray._web.page_html
    evals_before = len(widget.tray._web.evals)

    click_sidebar_row(
        tree, sidebar_row(tree, "Card State", "New"),
        Qt.KeyboardModifier.ControlModifier,
    )
    assert widget._card_search.text() == "(banana"
    assert widget.tray._web.page_html == page_before
    assert widget._match_label.text() == "Invalid search"
    assert "bracket" in widget._match_label.toolTip()
    toasts = widget.tray._web.evals[evals_before:]
    assert any("bracket" in js for js in toasts)

    # A plain click does not need the box's query, so it still works.
    click_sidebar_row(tree, sidebar_row(tree, "Card State", "New"))
    assert widget._card_search.text() == "is:new"
    assert widget._match_label.text() == "3 matches"  # a suspended new card is new


def test_a_tag_renamed_in_the_sidebar_shows_everywhere_and_can_be_undone(
    widget, fake_mw, monkeypatch
):
    from aqt.qt import QInputDialog, QMenu
    from conftest import sidebar_labels, sidebar_row

    widget.isVisible = lambda: True  # ops refresh at once, as when shown
    widget.tray.isVisible = lambda: True
    tree = widget._sidebar
    tree.resize(300, 600)
    tree.show()
    tags = sidebar_row(tree, "Tags")
    tags.setExpanded(True)
    monkeypatch.setattr(
        QMenu, "exec",
        lambda menu, *_a: next(a for a in menu.actions() if a.text().startswith("Rename")),
    )
    monkeypatch.setattr(
        QInputDialog, "getText", staticmethod(lambda *a, **k: ("pastry", True))
    )
    widget.tray._web.reset_log()

    row = sidebar_row(tree, "Tags", "baking")
    tree._tree.customContextMenuRequested.emit(tree._tree.visualItemRect(row).center())

    assert sidebar_labels(tags) == ["Untagged", "pastry"]  # the sidebar followed
    banana = fake_mw.col._test_notes["banana"]
    banana.load()
    assert banana.tags == ["pastry"]
    assert any("Renamed the tag on 2 notes" in js for js in widget.tray._web.evals)
    assert widget._undo_btn.isEnabled()

    widget.trigger_undo()
    assert sidebar_labels(tags) == ["Untagged", "baking"]


def test_deleting_a_tag_no_note_carries_still_takes_it_out_of_the_sidebar(
    widget, fake_mw, monkeypatch
):
    """Such a change touches the tag list only, so the tray, which reports
    tag changes when notes change, has nothing to say about it."""
    from aqt.qt import QMenu, QMessageBox
    from conftest import sidebar_labels, sidebar_row

    col = fake_mw.col
    note = add_basic_note(col, "Parent", "leek", "", tags=["leftover"])
    note.tags = []
    col.update_note(note)  # Anki keeps the tag listed until unused tags are cleared
    widget.isVisible = lambda: True
    widget.tray.isVisible = lambda: True
    tree = widget._sidebar
    tree.resize(300, 600)
    tree.show()
    tags = sidebar_row(tree, "Tags")
    tags.setExpanded(True)
    assert sidebar_labels(tags) == ["Untagged", "baking", "leftover"]
    monkeypatch.setattr(
        QMenu, "exec",
        lambda menu, *_a: next(a for a in menu.actions() if a.text().startswith("Delete")),
    )
    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes),
    )

    row = sidebar_row(tree, "Tags", "leftover")
    tree._tree.customContextMenuRequested.emit(tree._tree.visualItemRect(row).center())
    assert sidebar_labels(tags) == ["Untagged", "baking"]


def test_a_deck_moved_in_the_sidebar_is_rebuilt_where_it_now_is(widget, fake_mw):
    from conftest import sidebar_labels, sidebar_row

    col = fake_mw.col
    widget.isVisible = lambda: True  # ops refresh at once, as when shown
    widget.tray.isVisible = lambda: True
    tree = widget._sidebar
    beta = sidebar_row(tree, "Decks", "Beta")
    alpha = sidebar_row(tree, "Decks", "Alpha")
    assert tree.row_drop_section(beta, alpha) is not None
    tree.row_drop_section(beta, alpha).drop(beta, alpha)

    assert col.decks.id_for_name("Parent::Alpha::Beta") is not None
    assert sidebar_labels(sidebar_row(tree, "Decks")) == ["Alpha"]
    assert sidebar_labels(sidebar_row(tree, "Decks", "Alpha")) == ["Beta"]


def test_a_nested_deck_renamed_from_its_menu_is_handled_by_the_decks_section_alone(
    widget, fake_mw, monkeypatch
):
    """The rename rebuilds the deck rows, so the clicked row is gone by the
    time the menu returns: nothing may read it afterwards."""
    import gc
    import sys

    from aqt.qt import QInputDialog, QMenu
    from conftest import sidebar_labels, sidebar_row

    col = fake_mw.col
    deep_did = col.decks.id("Parent::Alpha::Deep")
    widget._refresh_current_deck()
    tree = widget._sidebar
    tree.edit_mode = True
    tree.resize(300, 600)
    tree.show()
    monkeypatch.setattr(
        QMenu, "exec",
        lambda menu, *_a: next(a for a in menu.actions() if a.text().startswith("Rename")),
    )
    monkeypatch.setattr(
        QInputDialog, "getText", staticmethod(lambda *a, **k: ("Deeper", True))
    )
    # Qt frees the replaced rows when Python lets go of them; collect at once
    # so that a later read of the old row fails here as it can in live use.
    tree.subdeck_created.connect(gc.collect)
    errors: list = []  # an exception in a Qt slot goes to the hook, not the caller
    monkeypatch.setattr(sys, "excepthook", lambda *exc: errors.append(exc))

    row = sidebar_row(tree, "Decks", "Alpha", "Deep")
    at = tree._tree.visualItemRect(row).center()
    del row
    tree._tree.customContextMenuRequested.emit(at)

    assert errors == []
    assert col.decks.name(deep_did) == "Parent::Alpha::Deeper"
    assert sidebar_labels(sidebar_row(tree, "Decks", "Alpha")) == ["Deeper"]


def _sidebar_rows_on_show(widget) -> list[str]:
    tree = widget._sidebar._tree
    top = tree.invisibleRootItem()
    shown = []
    for i in range(top.childCount()):
        section = top.child(i)
        if section.isHidden():
            continue
        shown.append(section.text(0))
        shown += [
            "  " + section.child(j).text(0) for j in range(section.childCount())
            if section.isExpanded() and not section.child(j).isHidden()
        ]
    return shown


def test_the_sidebar_box_says_what_it_is_for_in_the_room_it_has(widget):
    """At the panel's default width the box is narrow: its placeholder must
    fit, and the full wording is in the tooltip and the accessible name."""
    from aqt.qt import QApplication, QStyle, QStyleOptionFrame, QToolButton

    widget.resize(1100, 640)  # the window's default split: 260 for the panel
    widget.show()
    QApplication.processEvents()
    box = widget._search
    assert widget._splitter.sizes()[0] == 260

    option = QStyleOptionFrame()
    box.initStyleOption(option)
    contents = box.style().subElementRect(
        QStyle.SubElement.SE_LineEditContents, option, box
    )
    # The text starts Qt's 2 px inside the contents and ends where the clear
    # button begins (room is kept for it also while it is hidden).
    clear_button = box.findChild(QToolButton)
    room = clear_button.geometry().left() - (contents.left() + 2)
    placeholder = box.placeholderText()
    assert placeholder.startswith("Filter")
    assert box.fontMetrics().horizontalAdvance(placeholder) <= room
    assert box.accessibleName() == "Filter the sidebar"
    assert "sidebar rows whose name contains" in box.toolTip()


def test_text_typed_in_the_sidebar_box_filters_the_whole_tree_once_typing_pauses(
    widget, fake_mw
):
    from aqt.qt import Qt
    from PyQt6.QtTest import QTest

    box = widget._search
    unfiltered = _sidebar_rows_on_show(widget)

    QTest.keyClicks(box, "bak")
    assert _sidebar_rows_on_show(widget) == unfiltered  # not on every key
    QTest.keyClick(box, Qt.Key.Key_Return)  # Enter does not wait for the pause
    assert _sidebar_rows_on_show(widget) == ["Tags", "  baking"]

    box.clear()
    QTest.keyClicks(box, "bet")
    for _ in range(50):  # the pause after the last key
        if _sidebar_rows_on_show(widget) == ["Decks", "  Beta"]:
            break
        QTest.qWait(100)
    assert _sidebar_rows_on_show(widget) == ["Decks", "  Beta"]

    # Choosing the deck again rebuilds the deck rows; the filter stays on.
    widget._refresh_current_deck()
    assert _sidebar_rows_on_show(widget) == ["Decks", "  Beta"]

    box.clear()
    QTest.keyClick(box, Qt.Key.Key_Return)
    assert _sidebar_rows_on_show(widget) == unfiltered


def test_a_search_saved_from_the_star_menu_appears_in_the_sidebar(
    widget, fake_mw, monkeypatch
):
    from conftest import sidebar_labels, sidebar_row

    def menu_in_which_the_user_saves(_widget, _anchor):  # the menu is modal
        fake_mw.col.set_config("cardBrowser_saved_searches", {"Baking": "tag:baking"})

    monkeypatch.setattr(
        addon_module("viewer.filtering"), "open_saved_search_menu",
        menu_in_which_the_user_saves,
    )
    saved = sidebar_row(widget._sidebar, "Saved Searches")
    saved.setExpanded(True)
    assert sidebar_labels(saved) == []

    widget._saved_search_btn.click()
    assert sidebar_labels(saved) == ["Baking"]


def test_a_tag_added_in_the_tray_appears_in_the_open_tags_section(widget, fake_mw):
    from conftest import sidebar_labels, sidebar_row

    tree = widget._sidebar
    sidebar_row(tree, "Tags").setExpanded(True)
    assert sidebar_labels(sidebar_row(tree, "Tags")) == ["Untagged", "baking"]

    add_basic_note(fake_mw.col, "Parent", "leek", "", tags=["veg"])
    widget._refresh_current_deck()  # what an external change triggers
    assert sidebar_labels(sidebar_row(tree, "Tags")) == ["Untagged", "baking", "veg"]


def test_filter_chips_show_and_clear(widget, fake_mw):
    _open_tag_filter(widget)
    idx = widget._tag_combo.findData("baking")
    assert idx > 0, "sample tag should be in the dropdown"
    widget._tag_combo.setCurrentIndex(idx)  # → _apply_filters → chips

    layout = widget._active_chips_layout
    labels = [layout.itemAt(i).widget().text() for i in range(layout.count())]
    assert any(text.startswith("Tag: baking") for text in labels)

    layout.itemAt(0).widget().click()  # ✕ chip clears exactly that filter
    assert widget._tag_combo.currentData() == ""
    assert layout.count() == 0
    assert widget.tray._filters.tag_filter == ""


# ── Tag filter: rows are read when the control is used ──


def _tag_rows(widget) -> list[str]:
    combo = widget._tag_combo
    return [combo.itemText(i) for i in range(combo.count())]


def _open_tag_filter(widget) -> list[str]:
    """Open the tag dropdown as a click does; returns the rows it shows."""
    widget._tag_combo.showPopup()
    widget._tag_combo.hidePopup()
    return _tag_rows(widget)


def _add_tag_from_card_menu(widget, monkeypatch, cid: int, tag: str) -> None:
    monkeypatch.setattr(
        addon_module("tray.actions").QInputDialog, "getText",
        staticmethod(lambda *a, **k: (tag, True)),
    )
    widget.tray._on_bridge_cmd(f"add_tag:{cid}")


@pytest.fixture
def tag_sql(fake_mw, monkeypatch):
    """Every statement reading ``notes.tags``, recorded as the real db runs it."""
    seen: list[str] = []
    db = fake_mw.col.db

    def recording(method):
        def run(sql, *args, **kwargs):
            if "tags" in sql:
                seen.append(sql)
            return method(sql, *args, **kwargs)
        return run

    for name in ("all", "list", "first", "scalar"):
        monkeypatch.setattr(db, name, recording(getattr(db, name)))
    return seen


def test_tag_filter_lists_the_decks_tags_when_opened(widget, fake_mw, monkeypatch):
    col = fake_mw.col
    add_basic_note(col, "Other", "fig tart", "glazed", tags=["pastry", "Autumn"])
    widget._populate_combo()  # the new deck joins the dropdown
    widget.tray.isVisible = lambda: True  # ops refresh at once, as when shown

    assert _open_tag_filter(widget) == ["All tags", "baking"]

    _add_tag_from_card_menu(widget, monkeypatch, col._test_cids["apple"], "freshtag")
    assert _open_tag_filter(widget) == ["All tags", "baking", "freshtag"]

    widget._combo.setCurrentIndex(widget._combo.findText("Other"))
    assert _open_tag_filter(widget) == ["All tags", "Autumn", "pastry"]


def test_tag_filter_lists_tags_when_reached_by_keyboard(widget, fake_mw):
    """Arrow keys step through the rows without a popup ever opening."""
    from aqt.qt import QApplication, QEvent, QFocusEvent, Qt

    QApplication.sendEvent(
        widget._tag_combo,
        QFocusEvent(QEvent.Type.FocusIn, Qt.FocusReason.TabFocusReason),
    )
    assert _tag_rows(widget) == ["All tags", "baking"]


def test_opening_a_deck_does_not_read_tags(widget, fake_mw, tag_sql, monkeypatch):
    """Reading a big deck's tags takes as long as the rest of opening it, and
    only the tag dropdown shows them: the read waits until that is used."""
    col = fake_mw.col
    add_basic_note(col, "Other", "fig tart", "glazed", tags=["pastry"])
    widget._populate_combo()
    widget.tray.isVisible = lambda: True

    widget._combo.setCurrentIndex(widget._combo.findText("Other"))
    widget._combo.setCurrentIndex(widget._combo.findText("Parent"))
    _add_tag_from_card_menu(widget, monkeypatch, col._test_cids["apple"], "freshtag")
    assert "Parent" in widget.tray.title  # the deck did open
    assert tag_sql == []

    assert _open_tag_filter(widget) == ["All tags", "baking", "freshtag"]
    assert len(tag_sql) == 1
    _open_tag_filter(widget)  # nothing changed since: no second read
    assert len(tag_sql) == 1


def test_saved_searches_roundtrip(widget, fake_mw, monkeypatch):
    searches = addon_module("viewer.searches")
    col = fake_mw.col
    monkeypatch.setattr(
        searches.QInputDialog, "getText",
        staticmethod(lambda *a, **k: ("Baking cards", True)),
    )
    widget._card_search.setText("tag:baking")
    searches._save_current(widget, col)
    assert searches.load_saved_searches(col) == {"Baking cards": "tag:baking"}

    searches._remove(col, "Baking cards")
    assert searches.load_saved_searches(col) == {}


def test_external_change_handler_survives_filters(widget, fake_mw):
    """The op pipeline's bulk-change branch (filters active, >1 note) must
    converge without touching removed attributes (regression)."""
    from aqt import gui_hooks

    col = fake_mw.col
    widget._card_search.setText("qqq")  # matches nothing → filter stays active
    widget._apply_filters()

    # Touch two notes so the watermark sweep reports them both.
    notes = col._test_notes
    for key in ("apple", "banana"):
        note = col.get_note(notes[key].id)
        note["Back"] += " edited"
        col.update_note(note)

    changes = SimpleNamespace(
        card=True, note=True, deck=False, notetype=False, study_queues=False,
        tag=False,
    )
    # isVisible() is False for unshown widgets; force the visible path so
    # both hook handlers (widget structural + tray card/note) actually run.
    widget.isVisible = lambda: True
    widget.tray.isVisible = lambda: True
    gui_hooks.operation_did_execute(changes, None)
    # convergence: the handlers must not blow up, and the tray still
    # reflects the filtered view (title shows filtered counts)
    assert "/" in widget.tray.title


def test_undo_buttons_track_undo_status(widget, fake_mw):
    """The toolbar undo/redo buttons follow col.undo_status() through the
    op pipeline: an op arms undo, undoing it arms redo."""
    cid = fake_mw.col._test_cids["apple"]
    widget.tray._on_bridge_cmd(f"suspend:{cid}")
    assert widget._undo_btn.isEnabled()
    assert "Undo" in widget._undo_btn.toolTip()

    widget.trigger_undo()
    assert widget._redo_btn.isEnabled()
    assert "Redo" in widget._redo_btn.toolTip()


def test_sidebar_drop_moves_cards(widget, fake_mw):
    """A drop on a sidebar deck row routes through the tray's move path
    (same one as in-page drops, so dyn-deck refusal etc. apply)."""
    from anki.cards import CardId

    col = fake_mw.col
    cid = col._test_cids["apple"]
    beta_did = col.decks.id_for_name("Parent::Beta")
    widget._sidebar.cards_dropped.emit(beta_did, str(cid))
    assert col.get_card(CardId(cid)).did == beta_did


def test_density_combo_applies_and_survives_repopulate(widget, fake_mw):
    idx = widget._density_combo.findData("compact")
    widget._density_combo.setCurrentIndex(idx)
    assert widget.tray._density == "compact"
    assert fake_mw.col.get_config("cardBrowser_density") == "compact"

    widget._populate_combo()  # e.g. a deck change — must keep the setting
    assert widget._density_combo.currentData() == "compact"
    assert widget.tray._density == "compact"


def test_view_toggle_and_table_header_sort(widget, fake_mw):
    widget._on_view_toggled()
    assert widget.tray.table_view
    assert 'class="card-table"' in widget.tray._web.page_html

    # A header click on a new column selects it (ascending)…
    widget.tray._on_bridge_cmd("sort:lapses")
    assert widget._sort_combo.currentData() == "lapses"
    assert widget._sort_ascending is True
    # …and clicking the same column again flips the direction.
    widget.tray._on_bridge_cmd("sort:lapses")
    assert widget._sort_ascending is False

    widget._on_view_toggled()
    assert not widget.tray.table_view


def test_find_duplicates_button_costs_no_window_width(widget):
    """The narrowest window the browser fits in is what it is without the
    button. Compared on the spot, not against a pixel count, which would
    change with the machine's fonts."""
    from webview_harness import spin

    def narrowest() -> int:
        spin(50)  # a shown widget's layouts follow a change on the event loop
        return widget.minimumSizeHint().width()

    widget.show()
    with_button = narrowest()
    widget._duplicates_btn.hide()
    assert narrowest() == with_button


def test_search_box_fills_the_toolbar_row_and_the_chips_end_at_its_right_edge(widget):
    """The card search box takes the row's spare width: a wider window gives a
    wider box, and the state chips stay against the right edge."""
    from webview_harness import spin

    def measure(width: int) -> tuple[int, int, int]:
        widget.resize(width, 700)
        spin(50)  # a shown widget's layouts follow a resize on the event loop
        box = widget._card_search
        row = box.parentWidget()
        last_chip = list(widget._chip_buttons.values())[-1]
        right_gap = row.width() - last_chip.geometry().right() - 1
        return box.width(), right_gap, row.layout().contentsMargins().right()

    widget.show()
    narrow_box, narrow_gap, margin = measure(1100)
    wide_box, wide_gap, _ = measure(1600)
    assert wide_box >= narrow_box + 400
    assert narrow_gap == margin
    assert wide_gap == margin
