"""In-page toast feedback (replaced Anki's native tooltip window, which
looked foreign floating over the styled grid)."""
from __future__ import annotations

from webview_harness import DomPage, spin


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
