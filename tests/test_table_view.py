"""Table view: flat metadata-only rows, header sorting via the bridge, and
selection/keyboard behaviour shared with the grid (rows are units)."""
from __future__ import annotations

import json

from conftest import addon_module
from webview_harness import DomPage

overlay_mod = addon_module("tray.detail_overlay")


def test_table_view_renders_rows_from_metadata(tray, fake_mw):
    tray.set_table_view(True, persist=False)
    html = tray._web.page_html
    cids = fake_mw.col._test_cids
    assert 'class="card-table"' in html
    for cid in cids.values():
        assert f'data-cid="{cid}"' in html
    assert "banana bread" in html          # sort-field column
    assert "Parent::Alpha" in html         # deck column
    assert 'class="deck-section"' not in html  # no grid sections


def test_table_rows_follow_filters(tray, fake_mw):
    cids = fake_mw.col._test_cids
    tray.set_table_view(True, persist=False)
    tray.set_filters(search_text="banana")
    html = tray._web.page_html
    assert f'data-cid="{cids["banana"]}"' in html
    assert f'data-cid="{cids["apple"]}"' not in html


def test_table_sort_is_global_not_per_section(tray, fake_mw):
    """banana (2 lapses, root area) must sort above cherry/date (Alpha
    section) — the table ignores the deck hierarchy."""
    cids = fake_mw.col._test_cids
    tray.set_table_view(True, persist=False)
    tray.set_filters(sort_key="lapses")  # "most failed first"
    html = tray._web.page_html
    assert (
        html.index(f'data-cid="{cids["banana"]}"')
        < html.index(f'data-cid="{cids["cherry"]}"')
    )
    # The active column carries the direction marker.
    assert "Lapses ▲" in html


def test_table_header_click_routes_to_toolbar(tray, fake_mw):
    seen = []
    tray.sort_requested.connect(seen.append)
    tray._on_bridge_cmd("sort:lapses")
    assert seen == ["lapses"]


def test_table_view_persists(tray, fake_mw):
    tray.set_table_view(True)
    assert fake_mw.col.get_config("cardBrowser_view") == "table"
    assert tray.load_table_view(fake_mw.col) is True
    tray.set_table_view(False)
    assert tray.load_table_view(fake_mw.col) is False


def test_table_ops_converge_with_full_render(tray, fake_mw):
    cids = fake_mw.col._test_cids
    tray.set_table_view(True, persist=False)
    pages_before = len(tray._web.pages)
    tray._on_bridge_cmd(f"suspend:{cids['apple']}")
    assert len(tray._web.pages) == pages_before + 1
    assert "suspended" in tray._web.page_html  # the state cell reflects it


def _press(page, key, **mods):
    opts = {"key": key, "bubbles": True, "cancelable": True}
    opts.update(mods)
    page.run_js(
        f"document.dispatchEvent(new KeyboardEvent('keydown', {json.dumps(opts)})); true"
    )


def test_dom_table_rows_are_selectable_units(qapp, tray, fake_mw):
    tray.set_table_view(True, persist=False)
    page = DomPage(tray._web.page_html, connected=True)
    try:
        page.wait_loaded()
        page.run_js("setEditMode(true); true")

        # Rows count as units: Ctrl+A selects them all.
        _press(page, "a", ctrlKey=True)
        rows = page.run_js("document.querySelectorAll('.card-row').length")
        assert rows > 0
        assert page.run_js("_selected.size") == rows
        assert page.run_js(
            "document.getElementById('selection-bar').classList.contains('open')"
        )
        _press(page, "Escape")
        assert page.run_js("_selected.size") == 0

        # A plain row click asks for the detail overlay.
        page.drain_pycmds()
        cid = page.run_js("document.querySelector('.card-row').getAttribute('data-cid')")
        page.run_js("document.querySelector('.card-row').click(); true")
        assert f"card_detail:{cid}" in page.drain_pycmds()

        # Keyboard focus ring lands on rows too.
        _press(page, "ArrowDown")
        assert page.run_js(
            "document.querySelector('.card-row.kb-focus') !== null"
        )
    finally:
        page.close()


def test_io_card_routed_to_readonly_detail_in_table(tray, fake_mw, monkeypatch):
    col = fake_mw.col
    cid = col._test_cids["apple"]
    # Pretend apple's notetype is Image Occlusion.
    monkeypatch.setattr(overlay_mod, "is_io_mid", lambda c, mid: True)
    tray.set_table_view(True, persist=False)

    assert tray._card_is_io(col, cid) is True
    tray._web.reset_log()
    tray._on_bridge_cmd(f"card_detail:{cid}")
    detail = "".join(tray._web.evals_matching("showCardDetail("))
    # IO detail has no editable field section / save wiring.
    assert "detail-fields" not in detail
    assert "occlusion" in detail.lower()
