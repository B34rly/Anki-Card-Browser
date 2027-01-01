"""Level-3 test for Find duplicates: the toolbar button opens Anki's Find
Duplicates dialog for this browser, and a group clicked there is shown in the
page, across all decks.

Anki's dialog needs its main window and profile, so building it is the
boundary; the test plays its part with the collection's real duplicate search
and the link Anki's report puts behind each group.
"""
from __future__ import annotations

import anki.lang
import pytest
from anki.collection import SearchNode
from aqt.browser.find_duplicates import FindDuplicatesDialog

from conftest import add_basic_note
from webview_harness import DomPage


@pytest.fixture
def anki_dialogs(monkeypatch):
    """The Find Duplicates dialogs opened, unbuilt: each holds the browser
    Anki's own constructor would have been given."""
    opened = []
    # The collection's duplicate search strips HTML through the global
    # translator backend, which Anki's startup sets.
    anki.lang.set_lang("en")

    def init(self, browser, mw):
        self.browser = browser
        opened.append(self)

    monkeypatch.setattr(FindDuplicatesDialog, "__init__", init)
    return opened


def _group_link(col, field: str, value: str) -> str:
    """What Anki's report links the duplicate group for *value* to."""
    groups = dict(col.find_dupes(field))
    return col.build_search_string(
        SearchNode(nids=SearchNode.IdList(ids=groups[value]))
    )


def _shown_cards(page) -> set[int]:
    return {
        int(cid) for cid in page.run_js(
            "Array.from(document.querySelectorAll('.card-frame[data-cid]'))"
            ".map(function(el) { return el.getAttribute('data-cid'); })"
        )
    }


def test_a_clicked_duplicate_group_is_shown_across_all_decks(
    widget, fake_mw, anki_dialogs
):
    col = fake_mw.col
    twin = add_basic_note(col, "Elsewhere", "apple pie", "another crust")
    widget._populate_combo()  # pick up the new deck
    widget._combo.setCurrentIndex(widget._combo.findText("Parent"))

    widget._duplicates_btn.click()
    assert [dialog.browser for dialog in anki_dialogs] == [widget]

    anki_dialogs[0]._on_duplicate_clicked(_group_link(col, "Front", "apple pie"))

    assert widget._combo.currentText() == "All decks"
    assert widget._card_search.text().startswith("nid:")
    page = DomPage(widget.tray._web.page_html, connected=True)
    try:
        page.wait_loaded()
        page.pump_bridge(widget.tray)
        assert _shown_cards(page) == {col._test_cids["apple"], twin.card_ids()[0]}
        assert (
            page.run_js("document.getElementById('toast').textContent")
            == "Showing the duplicates in all decks"
        )
    finally:
        page.close()
