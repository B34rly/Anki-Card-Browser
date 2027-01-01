"""The "All decks" scope (deck id 0) and deferred section mounting.

Deck 0 is the synthetic whole-collection root: every top-level deck renders
as a section, and search spans the collection. Above SECTION_DEFER_LIMIT
visible cards, section bodies ship empty and are filled on approach via the
mount_section bridge command — the mechanism that makes whole-collection
browsing affordable on big collections.
"""
from __future__ import annotations

import pytest

from conftest import addon_module, add_basic_note
from webview_harness import DomPage

builder_mod = addon_module("tray.builder")


@pytest.fixture
def widget(qapp, fake_mw, fake_webview_cls, monkeypatch):
    tray_mod = addon_module("tray.tray")
    monkeypatch.setattr(tray_mod, "TrayWebView", fake_webview_cls)
    widget_mod = addon_module("viewer.widget")
    w = widget_mod.CardBrowserWidget()
    w._populate_combo()
    yield w
    w.cleanup()


# ── All decks scope ──


def test_fresh_open_defaults_to_first_real_deck(widget, fake_mw):
    assert widget._combo.itemData(0) == 0
    assert widget._combo.itemText(0) == "All decks"
    assert widget._combo.currentData() != 0
    assert "Parent" in widget.tray.title


def test_all_decks_renders_every_top_level_deck(widget, fake_mw):
    col = fake_mw.col
    add_basic_note(col, "ZOther", "zebra stripes", "black and white")
    widget._populate_combo(force_render=True)

    widget._combo.setCurrentIndex(widget._combo.findData(0))
    html = widget.tray._web.page_html
    for name in ("Parent", "ZOther"):
        did = col.decks.id_for_name(name)
        assert f'data-deck-id="{did}"' in html
    assert widget.tray.title.startswith("All decks")
    # The synthetic root has no header chrome (nothing to add cards to).
    assert 'class="root-header"' not in html


def test_all_decks_search_spans_the_collection(widget, fake_mw):
    col = fake_mw.col
    add_basic_note(col, "ZOther", "zebra stripes", "black and white")
    widget._populate_combo(force_render=True)
    widget._combo.setCurrentIndex(widget._combo.findData(0))

    widget._card_search.setText("zebra")
    widget._apply_filters()
    html = widget.tray._web.page_html
    assert "zebra stripes" in html  # eager render of the single hit
    # Cards from the unmatched deck are filtered out.
    assert "banana bread" not in html


def test_all_decks_section_labels_are_not_prefixed(widget, fake_mw):
    widget._combo.setCurrentIndex(widget._combo.findData(0))
    assert "All decks::" not in widget.tray._web.page_html


def test_all_decks_refresh_section_not_prefixed(tray, fake_mw):
    """A targeted section rebuild under the all-decks root must render the
    deck's own name, not 'All decks::Deck' (regression: _find_node_context
    seeded the pseudo-root name)."""
    col = fake_mw.col
    tray._tree_root = col.decks.deck_tree()  # synthetic all-decks root (id 0)
    tray._tree_name = "All decks"
    tray._render_deck_tree(emit_tags=False)

    parent_did = col.decks.id_for_name("Parent")
    tray._web.reset_log()
    tray.refresh_section(parent_did)
    section_html = "".join(tray._web.evals_matching("replaceSection("))
    assert section_html  # the section was rebuilt
    assert "All decks::" not in section_html
    assert ">Parent<" in section_html


# ── Deferred section mounting ──


def test_deferred_sections_ship_empty_and_mount_on_request(tray, fake_mw, monkeypatch):
    col = fake_mw.col
    cids = col._test_cids
    monkeypatch.setattr(builder_mod, "SECTION_DEFER_LIMIT", 2)
    tray.refresh_tree()

    html = tray._web.page_html
    alpha_did = col.decks.id_for_name("Parent::Alpha")
    assert f'data-mount="{alpha_did}"' in html
    # Alpha's cards are not mounted up front (root's own cards still are).
    assert f'data-lazy="{cids["cherry"]}"' not in html

    tray._web.reset_log()
    tray._on_bridge_cmd(f"mount_section:{alpha_did}")
    mounts = [e for e in tray._web.evals if e.startswith("mountSection(")]
    assert len(mounts) == 1
    assert f'data-lazy=\\"{cids["cherry"]}\\"' in mounts[0] or str(cids["cherry"]) in mounts[0]


def test_deferred_mount_respects_active_filters(tray, fake_mw, monkeypatch):
    col = fake_mw.col
    cids = col._test_cids
    monkeypatch.setattr(builder_mod, "SECTION_DEFER_LIMIT", 0)
    monkeypatch.setattr(builder_mod, "EAGER_RENDER_LIMIT", 0)  # keep lazy path
    tray.set_filters(search_text="cherry")

    alpha_did = col.decks.id_for_name("Parent::Alpha")
    tray._web.reset_log()
    tray._on_bridge_cmd(f"mount_section:{alpha_did}")
    mounts = [e for e in tray._web.evals if e.startswith("mountSection(")]
    assert len(mounts) == 1
    assert str(cids["cherry"]) in mounts[0]
    assert str(cids["date"]) not in mounts[0]  # date scone doesn't match


def test_deferred_tree_op_replaces_the_card_in_place(tray, fake_mw, monkeypatch):
    col = fake_mw.col
    cids = col._test_cids
    monkeypatch.setattr(builder_mod, "SECTION_DEFER_LIMIT", 2)
    tray.refresh_tree()

    pages_before = len(tray._web.pages)
    tray._on_bridge_cmd(f"suspend:{cids['apple']}")
    # The root deck's own cards are on a deferred page from the start, so
    # the op is answered as on any other page.
    assert len(tray._web.pages) == pages_before
    assert len(tray._web.evals_matching(f"replaceCard({cids['apple']},")) == 1


def test_deferred_section_without_matches_left_goes_from_the_page(
    tray, fake_mw, monkeypatch
):
    col = fake_mw.col
    # Changed a minute ago, so that the op below is seen to change one note.
    col.db.execute("UPDATE cards SET mod = mod - 60")
    col.db.execute("UPDATE notes SET mod = mod - 60")
    monkeypatch.setattr(builder_mod, "SECTION_DEFER_LIMIT", 1)
    tray.set_filters(active_chips={"new"})  # apple, and elderberry in Beta
    beta_did = col.decks.id_for_name("Parent::Beta")
    assert tray._deferred
    assert f'data-deck-id="{beta_did}"' in tray._web.page_html

    tray._on_bridge_cmd(f"suspend:{col._test_cids['elder']}")

    assert f'data-deck-id="{beta_did}"' not in tray._web.page_html


def test_dom_deferred_section_mounts_via_observer(qapp, tray, fake_mw, monkeypatch):
    """End to end: the mount observer requests the section, Python serves
    it, and the mounted placeholders lazy-fill into real cards."""
    monkeypatch.setattr(builder_mod, "SECTION_DEFER_LIMIT", 2)
    tray.refresh_tree()
    page = DomPage(tray._web.page_html, connected=True)
    try:
        page.wait_loaded()
        cmds = page.pump_bridge(tray)
        assert any(c.startswith("mount_section:") for c in cmds)
        assert page.run_js(
            "document.querySelectorAll('.deck-cards.deferred').length"
        ) == 0
        # Alpha's cards made it all the way to rendered content.
        content = page.run_js("document.body.textContent")
        assert "cherry cake" in content
    finally:
        page.close()
