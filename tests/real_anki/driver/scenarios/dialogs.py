"""What opens on top of the grid: the detail overlay and its editor, and the
Anki windows the add-on hands over to."""
from __future__ import annotations

import re

from anki.utils import strip_html
from aqt import mw
from aqt.qt import (
    QApplication,
    QDialogButtonBox,
    QLineEdit,
    QMessageBox,
    QTimer,
    Qt,
    sip,
)
from PyQt6.QtTest import QTest

from .. import fixtures
from ..steps import NotDriven
from .common import (
    ORIGIN_JS,
    SETTLED_JS,
    SLOW,
    card,
    menu_action,
    ready,
    rerender,
    scenario,
    select_one,
    settled,
    toast,
    undo,
    unit_count,
)

_CTRL = Qt.KeyboardModifier.ControlModifier
_TYPED = "smoketyped"
_REPLACEMENT = "smokereplaced"
_OVERLAY_OPEN_JS = (
    "(document.getElementById('overlay').classList.contains('open')"
    " && !!document.querySelector('#overlay-card-content .detail-body'))"
)
_OVERLAY_BOX_JS = """
(function() {
    var r = document.getElementById('overlay-card').getBoundingClientRect();
    return r.left >= 0 && r.top >= 0 && r.right <= window.innerWidth
        && r.bottom <= window.innerHeight && r.width > 200 && r.height > 100;
})()
"""


def _open_overlay(ctx, cid: str):
    yield from ctx.click(f"#card-{cid} .card-content")
    yield from ctx.until_js(_OVERLAY_OPEN_JS, 20, "the detail overlay to open")
    yield ctx.wait(0.4)  # its opening animation


def _gone(window) -> bool:
    """Anki deletes some of its windows when they close."""
    return sip.isdeleted(window) or not window.isVisible()


def _close_window(ctx, window, what: str):
    QTimer.singleShot(0, window.close)
    yield ctx.until(lambda: _gone(window), 15, f"{what} to close")


@scenario()
def detail_overlay(ctx):
    """A click opens a card's detail; next moves on; Escape closes."""
    cids = yield from ready(ctx, cards=2)
    yield from _open_overlay(ctx, cids[0])
    ctx.check((yield ctx.js(_OVERLAY_BOX_JS)), "the detail overlay is not inside the window")
    ctx.check((yield ctx.js("String(_overlayId)")) == cids[0],
              "the overlay does not show the clicked card")
    ctx.shot("overlay")
    yield from ctx.click("#overlay-card .detail-nav-next")
    yield from ctx.until_js(f"String(_overlayId) === '{cids[1]}'", 10,
                            "the overlay to move to the next card")
    yield from ctx.key(Qt.Key.Key_Escape)
    yield from ctx.until_js(
        "!document.getElementById('overlay').classList.contains('open')", 10,
        "Escape to close the overlay")


@scenario()
def inline_edit(ctx):
    """Type into a field in the overlay, save with Ctrl+Enter, undo."""
    cid, = yield from ready(ctx, cards=1)
    original = card(ctx, cid).note().fields[:]

    def fields() -> list[str]:
        return card(ctx, cid).note().fields

    yield from _open_overlay(ctx, cid)
    yield from ctx.click("#overlay-card-content .detail-btn[onclick^='focusDetailFields']")
    yield from ctx.until_js(
        "document.activeElement.classList.contains('edit-field')", 10,
        "the Edit button to put the cursor in a field")
    ctx.shot("editing")
    yield from ctx.key(Qt.Key.Key_End, _CTRL)
    for letter in _TYPED:
        yield from ctx.key(getattr(Qt.Key, f"Key_{letter.upper()}"))
    ctx.check((yield ctx.js("_fieldsDirty()")), "typing did not mark the fields as changed")
    yield from ctx.key(Qt.Key.Key_Return, _CTRL)
    yield ctx.until(lambda: fields() != original, 15, "the note to be saved")
    ctx.metric("toast", (yield from toast(ctx)))
    saved = fields()
    ctx.check(_TYPED in saved[0], "the first field does not hold the typed text")
    untouched = [i for i in range(1, len(original)) if saved[i] != original[i]]
    ctx.check(not untouched,
              f"saving changed {len(untouched)} fields nobody typed in "
              f"(field numbers {[i + 1 for i in untouched]})")
    expected = original[0] + _TYPED
    if saved[0] != expected:
        ctx.note("the edited field was rewritten beyond the typed text: "
                 f"{len(original[0])} characters before, {len(saved[0])} after, "
                 f"{len(expected)} expected")
    ctx.shot("saved")
    yield from ctx.key(Qt.Key.Key_Escape)
    yield from ctx.key(Qt.Key.Key_Escape)
    yield from undo(ctx, "undo to restore the note",
                    lambda: fields() == original)


@scenario()
def open_anki_editor(ctx):
    """The pencil on a card opens Anki's Browser on that card."""
    cid, = yield from ready(ctx, cards=1)
    yield from ctx.click(f"#card-{cid} .edit-card-btn")
    window = yield ctx.new_window(30, "Anki's Browser")
    ctx.check(type(window).__name__ == "Browser",
              f"a {type(window).__name__} opened, not Anki's Browser")
    yield ctx.until(lambda: window.table.len() == 1, 20, "the Browser to list one card")
    ctx.check(window.table.get_current_card().id == int(cid)
              if window.table.get_current_card() else False,
              "Anki's Browser does not have the card current")
    ctx.shot("anki-browser")
    yield from _close_window(ctx, window, "Anki's Browser")


@scenario()
def create_copy(ctx):
    """Create copy opens Anki's Add window holding the note; it is closed
    without adding."""
    cid, = yield from ready(ctx, cards=1)
    source = card(ctx, cid).note().fields[:]
    notes = ctx.col.note_count()
    yield from menu_action(ctx, cid, "create_copy")
    window = yield ctx.new_window(30, "Anki's Add window")
    assert type(window).__name__ == "AddCards", (
        f"a {type(window).__name__} opened, not Anki's Add window")
    yield ctx.until(
        lambda: window.editor.note is not None and window.editor.note.fields == source,
        15, "the Add window to hold the copied note's fields")
    yield ctx.wait(1)
    ctx.shot("add-window")
    QTimer.singleShot(0, window.close)
    question = yield ctx.until(
        lambda: next((w for w in QApplication.topLevelWidgets()
                      if isinstance(w, QMessageBox) and w.isVisible()), None),
        15, "Anki's question about discarding the input")
    yield from ctx.press(question.button(QMessageBox.StandardButton.Discard))
    yield ctx.until(lambda: _gone(window), 15, "the Add window to close")
    ctx.check(ctx.col.note_count() == notes, "the number of notes changed")


@scenario()
def find_and_replace(ctx):
    """Find & replace from the selection bar on one selected card."""
    cid, = yield from ready(ctx, cards=1)
    original = card(ctx, cid).note().fields[:]
    word = re.search(r"[A-Za-z]{5,}", strip_html(original[0]))
    if not word or original[0].count(word.group()) != 1:
        raise NotDriven("the first card's first field has no word that occurs once")
    yield from select_one(ctx, cid)
    yield from ctx.click("#selection-bar button[onclick*=\"'find_replace'\"]")
    dialog = yield ctx.new_window(10, "the Find & Replace dialog")
    find, replace = dialog.findChildren(QLineEdit)[:2]
    yield from ctx.type_into(find, word.group())
    yield from ctx.type_into(replace, _REPLACEMENT)
    ctx.shot("dialog")
    ok = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
    yield from ctx.press(ok)
    yield ctx.until(lambda: _REPLACEMENT in card(ctx, cid).note().fields[0], 15,
                    "the note to hold the replacement")
    ctx.metric("toast", (yield from toast(ctx)))
    ctx.check(card(ctx, cid).note().fields[0]
              == original[0].replace(word.group(), _REPLACEMENT),
              "the field is not the original with the one word replaced")
    yield from settled(ctx)
    ctx.check((yield ctx.js("_selected.size")) == 0,
              "the selection was kept after the replace")
    yield from undo(ctx, "undo to restore the note",
                    lambda: card(ctx, cid).note().fields == original)


@scenario()
def change_notetype_opens(ctx):
    """Change notetype from the selection bar opens Anki's dialog."""
    cid, = yield from ready(ctx, cards=1)
    yield from select_one(ctx, cid)
    yield from ctx.click("#selection-bar button[onclick*=\"'change_notetype'\"]")
    window = yield ctx.new_window(30, "Anki's Change Notetype dialog")
    ctx.check(type(window).__name__ == "ChangeNotetypeDialog",
              f"a {type(window).__name__} opened, not Anki's Change Notetype dialog")
    yield ctx.wait(1.5)
    ctx.shot("change-notetype")
    yield from _close_window(ctx, window, "the Change Notetype dialog")


def _expect_window(ctx, class_name: str, what: str):
    """(yield from) A new window of this class, once it has had time to draw."""
    window = yield ctx.new_window(30, what, class_name)
    yield ctx.wait(1)
    return window


@scenario()
def export_dialogs(ctx):
    """Export notes from a card's menu and with Ctrl+Shift+E, Export deck
    from the deck's + menu: each opens Anki's Export dialog."""
    cid, = yield from ready(ctx, cards=1)
    yield from menu_action(ctx, cid, "export_notes")
    window = yield from _expect_window(ctx, "ExportDialog", "Anki's Export dialog")
    ctx.shot("from-card-menu")
    yield from _close_window(ctx, window, "the Export dialog")

    yield from select_one(ctx, cid)
    yield from ctx.key(Qt.Key.Key_E, _CTRL | Qt.KeyboardModifier.ShiftModifier)
    window = yield from _expect_window(
        ctx, "ExportDialog", "Anki's Export dialog after Ctrl+Shift+E")
    yield from _close_window(ctx, window, "the Export dialog")
    yield from ctx.key(Qt.Key.Key_Escape)

    yield ctx.js("window.scrollTo(0, 0), true")
    yield from ctx.click(".root-header .header-plus-btn")
    yield from ctx.click(".plus-menu button[onclick*=\"'export_deck'\"]")
    window = yield from _expect_window(
        ctx, "ExportDialog", "Anki's Export dialog for the deck")
    ctx.shot("from-deck-menu")
    yield from _close_window(ctx, window, "the Export dialog")


@scenario()
def filtered_deck_dialog(ctx):
    """Ctrl+G in the page, Ctrl+G and Ctrl+Alt+G with the search box focused,
    and the saved-searches menu each open Anki's Filtered Deck dialog on the
    search being shown."""
    yield from ready(ctx, cards=1)
    browser = ctx.browser
    box = browser._card_search
    yield from rerender(ctx, lambda: browser.set_search_query("is:new"))
    decks = ctx.col.decks.count()

    def opened(trigger, how: str, field: str = "search"):
        trigger()
        window = yield from _expect_window(
            ctx, "FilteredDeckConfigDialog", f"Anki's Filtered Deck dialog ({how})")
        text = getattr(window.form, field).text()
        ctx.check("is:new" in text,
                  f"{how}: the dialog's {field} holds {text!r}, not the search shown")
        ctx.shot(how.replace(" ", "-").replace("+", "-"))
        QTimer.singleShot(0, window.reject)
        yield ctx.until(lambda: _gone(window), 15, "the Filtered Deck dialog to close")

    def page_key() -> None:
        ctx.web.setFocus()
        QTest.keyClick(ctx.web.focusProxy(), Qt.Key.Key_G, _CTRL)

    def box_key(keys: str) -> None:
        mw.activateWindow()
        box.setFocus()
        ctx.x_key(keys)

    yield from opened(page_key, "Ctrl+G in the page")
    yield from opened(lambda: box_key("ctrl+g"), "Ctrl+G in the search box")
    yield from opened(lambda: box_key("ctrl+alt+g"),
                      "Ctrl+Alt+G in the search box", field="search_2")

    def menu_entry() -> None:
        QTimer.singleShot(0, lambda: QTest.mouseClick(
            browser._saved_search_btn, Qt.MouseButton.LeftButton))
        QTimer.singleShot(600, click_entry)

    def click_entry() -> None:
        menu = QApplication.activePopupWidget()
        entry = next((a for a in menu.actions() if "filtered deck" in a.text().lower()),
                     None) if menu else None
        if entry is None:
            if menu:
                menu.close()
            return
        QTest.mouseClick(menu, Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier,
                         menu.actionGeometry(entry).center())

    yield from opened(menu_entry, "the saved-searches menu")
    ctx.check(ctx.col.decks.count() == decks, "a deck was created by cancelled dialogs")
    yield from rerender(ctx, browser._clear_all_filters)


@scenario()
def find_duplicates(ctx):
    """The duplicates button opens Anki's Find Duplicates; after a search, a
    click on a group shows its notes here, across all decks."""
    yield from ready(ctx)
    browser = ctx.browser
    deck = browser._combo.currentIndex()
    yield from ctx.press(browser._duplicates_btn)
    window = yield from _expect_window(
        ctx, "DuplicatesDialog", "Anki's Find Duplicates dialog")
    fields = window.form.fields
    wanted = fields.findText("Front")
    if wanted >= 0:
        fields.setCurrentIndex(wanted)
    search = next(b for b in window.form.buttonBox.buttons() if b.text() == "Search")
    yield from ctx.press(search)
    web = window.form.webView
    try:
        yield from ctx.until_js("document.querySelectorAll('a').length > 0", 60,
                                "a group of duplicates in the dialog", web=web)
    except AssertionError:
        field = fields.currentText()
        ctx.shot("no-duplicates")
        yield from _close_window(ctx, window, "the Find Duplicates dialog")
        raise NotDriven(f"Find Duplicates lists no group for field {field!r}")
    ctx.shot("groups")
    origin = yield ctx.js(ORIGIN_JS)
    yield from ctx.click("a", web=web)
    yield from ctx.until_js(
        f"(performance.timeOrigin !== {origin!r} && {SETTLED_JS})", SLOW,
        "the page to show the clicked group")
    ctx.check(browser._combo.currentData() == 0,
              "the deck dropdown did not move to all decks")
    shown = yield unit_count(ctx)
    ctx.metric("search", browser._card_search.text())
    ctx.metric("units_shown", shown)
    ctx.check(shown >= 2, f"a group of duplicates shows {shown} units")
    if fixtures.DUPLICATE_FRONT in "".join(
            f for n in ctx.col.find_notes(browser._card_search.text())
            for f in ctx.col.get_note(n).fields):
        ctx.check(shown == 2, f"the fixture's two duplicates show as {shown} units")
    ctx.shot("duplicates-shown")
    yield from _close_window(ctx, window, "the Find Duplicates dialog")
    yield from rerender(ctx, browser._clear_all_filters)
    yield from rerender(ctx, lambda: browser._combo.setCurrentIndex(deck))

