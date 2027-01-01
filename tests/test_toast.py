"""In-page toast feedback (replaced Anki's native tooltip window, which
looked foreign floating over the styled grid)."""
from __future__ import annotations

import pytest

from conftest import add_basic_note, addon_module
from webview_harness import DomPage, spin, visible_toast

actions = addon_module("tray.actions")
deck_ops = addon_module("decks.ops")


def test_action_success_shows_toast(tray, fake_mw):
    cids = fake_mw.col._test_cids
    tray._web.reset_log()
    tray._on_bridge_cmd(f"suspend:{cids['apple']}")
    assert 'showToast("Suspended 1 card")' in tray._web.evals


def test_move_toast_names_the_target_deck(tray, fake_mw):
    col = fake_mw.col
    cids = col._test_cids
    beta_did = col.decks.id_for_name("Parent::Beta")
    tray._web.reset_log()
    tray._on_bridge_cmd(f"move_cards:{beta_did}:{cids['cherry']}")
    assert 'showToast("Moved 1 card to Parent::Beta")' in tray._web.evals


def test_dom_toast_appears_with_message(qapp, tray, fake_mw):
    page = DomPage(tray._web.page_html, connected=True)
    try:
        page.wait_loaded()
        page.run_js('showToast("2 cards suspended"); true')
        assert page.run_js(
            "document.getElementById('toast').classList.contains('visible')"
        )
        assert page.run_js(
            "document.getElementById('toast').textContent"
        ) == "2 cards suspended"
    finally:
        page.close()


def test_dom_toast_sits_above_an_open_selection_bar(qapp, tray, fake_mw):
    """Regression: the toast had a fixed place, so a selection bar wrapped
    onto several rows was partly covered by it."""
    page = DomPage(tray._web.page_html, connected=True, width=640, height=600)
    try:
        page.wait_loaded()
        page.run_js("setEditMode(true); true")
        page.run_js("toggleSelect(_detailUnits()[0]); true")
        page.run_js('showToast("Marked 1 note"); true')
        spin(400)  # both slide in
        toast_bottom, bar_top = page.run_js(
            "[document.getElementById('toast').getBoundingClientRect().bottom,"
            " document.getElementById('selection-bar').getBoundingClientRect().top]"
        )
        assert toast_bottom <= bar_top
    finally:
        page.close()


# ── A toast for an op is seen on the page the op leaves the user on ──


def _toast_on_the_page_now(tray) -> str | None:
    """The toast showing on the tray's current page, as it loads."""
    page = DomPage(tray._web.page_html)
    try:
        page.wait_loaded()
        return visible_toast(page)
    finally:
        page.close()


def test_dom_undo_toast_is_on_the_page_the_undo_renders(qapp, tray, fake_mw):
    col = fake_mw.col
    apple = col._test_cids["apple"]
    # An undo puts a card's old mod time back: one older than the page, as
    # it is outside the second the fixture made the cards in.
    col.db.execute("UPDATE cards SET mod = mod - 60")
    tray.refresh_tree()
    tray._on_bridge_cmd(f"suspend:{apple}")
    pages = len(tray._web.pages)

    actions.undo_redo(tray)
    assert len(tray._web.pages) == pages + 1
    assert _toast_on_the_page_now(tray) == "Undid Suspend"


def test_dom_toast_for_a_bulk_op_is_on_the_page_rendered_for_it(qapp, tray, fake_mw):
    """Above 25 changed notes the tray renders the page instead of
    replacing each card."""
    col = fake_mw.col
    cids = [
        add_basic_note(col, "Parent", f"filler {i}", "x").card_ids()[0]
        for i in range(26)
    ]
    tray.refresh_tree()
    pages = len(tray._web.pages)

    tray._on_bridge_cmd("suspend:" + ",".join(str(c) for c in cids))
    assert len(tray._web.pages) == pages + 1
    assert _toast_on_the_page_now(tray) == "Suspended 26 cards"


@pytest.fixture
def browser(widget, monkeypatch):
    """The whole browser widget, shown: a deck change is the viewer's to
    render, which it does only while visible."""
    monkeypatch.setattr(widget, "isVisible", lambda: True)
    monkeypatch.setattr(widget.tray, "isVisible", lambda: True)
    return widget


def test_dom_toast_for_a_sidebar_deck_move_is_on_the_rebuilt_page(browser, fake_mw):
    col = fake_mw.col
    tray = browser.tray
    sidebar = browser._sidebar
    pages = len(tray._web.pages)

    deck_ops.reparent_deck(
        sidebar, col.decks.id_for_name("Parent::Beta"),
        col.decks.id_for_name("Parent::Alpha"), sidebar.notice.emit,
    )
    assert len(tray._web.pages) > pages
    assert _toast_on_the_page_now(tray) == (
        'Moved the deck: it is now "Parent::Alpha::Beta"'
    )


def test_dom_toast_for_an_op_answered_in_place_is_not_repeated_by_a_later_render(
    qapp, tray, fake_mw
):
    apple = fake_mw.col._test_cids["apple"]
    fake_mw.col.db.execute("UPDATE cards SET mod = mod - 60")
    fake_mw.col.db.execute("UPDATE notes SET mod = mod - 60")
    tray.refresh_tree()
    tray._web.reset_log()

    tray._on_bridge_cmd(f"suspend:{apple}")
    assert tray._web.pages == []  # answered on the page that has the toast
    assert tray._web.evals_matching("showToast(") == ['showToast("Suspended 1 card")']

    tray.refresh_tree()
    assert _toast_on_the_page_now(tray) is None


def test_dom_carried_toast_shows_markup_in_its_message_as_text(qapp, tray, fake_mw):
    """A deck may be named anything, and its name is in the move's toast."""
    tray.show_op_toast('Moved the deck: it is now "</script><b>x"')
    tray.refresh_tree()
    assert _toast_on_the_page_now(tray) == 'Moved the deck: it is now "</script><b>x"'
