"""Level-3 DOM tests: a click in the sidebar tree, seen in the real page.

The click goes to the real CardBrowserWidget; the page its tray rendered is
loaded in an offscreen web engine and its bridge messages are routed back
through the tray, so what is asserted is what the user ends up looking at.
"""
from __future__ import annotations

from conftest import add_basic_note, click_sidebar_row, sidebar_row
from webview_harness import DomPage

_CARD_CIDS_JS = (
    "Array.from(document.querySelectorAll('.card-frame[data-cid]'))"
    ".map(function(e){return e.getAttribute('data-cid');})"
)


def _page_after_click(widget, *row_path):
    """Click the sidebar row at *row_path*; return (page, handled pycmds)."""
    tree = widget._deck_tree
    click_sidebar_row(tree, sidebar_row(tree, *row_path))
    page = DomPage(widget.tray._web.page_html)
    page.wait_loaded()
    return page, page.pump_bridge(widget.tray)


def _shown_cids(page) -> set[int]:
    return {int(c) for c in page.run_js(_CARD_CIDS_JS)}


def test_dom_clicking_a_tag_shows_its_cards_and_its_child_tags_cards(widget, fake_mw):
    col = fake_mw.col
    lemon = add_basic_note(col, "Parent", "lemon", "", tags=["cooking::fruit::citrus"])
    plum = add_basic_note(col, "Parent::Alpha", "plum", "", tags=["cooking::fruit"])
    add_basic_note(col, "Parent", "leek", "", tags=["cooking::veg"])
    widget._refresh_current_deck()
    tree = widget._deck_tree
    sidebar_row(tree, "Tags").setExpanded(True)
    sidebar_row(tree, "Tags", "cooking").setExpanded(True)

    page, handled = _page_after_click(widget, "Tags", "cooking", "fruit")
    try:
        assert _shown_cids(page) == {lemon.card_ids()[0], plum.card_ids()[0]}
        # Every card of the deck without the tag is gone, not merely hidden.
        for cid in col._test_cids.values():
            assert page.run_js(
                f"document.querySelector('[data-cid=\"{cid}\"]') === null"
            )
    finally:
        page.close()

    # The page reported the section it shows; the clicked tag keeps the
    # selection instead of the tree jumping to that deck's row.
    assert any(cmd.startswith("visible_section:") for cmd in handled)
    assert [r.text(0) for r in tree._tree.selectedItems()] == ["fruit"]


def test_dom_clicking_untagged_shows_the_cards_without_tags(widget, fake_mw):
    cids = fake_mw.col._test_cids
    sidebar_row(widget._deck_tree, "Tags").setExpanded(True)

    page, _handled = _page_after_click(widget, "Tags", "Untagged")
    try:
        assert _shown_cids(page) == {cids["apple"], cids["cherry"], cids["elder"]}
    finally:
        page.close()
