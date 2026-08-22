"""Regression tests for the pre-release hardening batch.

Covers: the empty-deck onboarding state, all-decks section labels on a
targeted refresh, IO cards routed away from the inline editor in table mode,
and the toolbar dropdowns staying current after an op in deferred/table mode.
"""
from __future__ import annotations

from conftest import addon_module, add_basic_note, deck_node

builder_mod = addon_module("tray.builder")
tray_mod = addon_module("tray.tray")


# ── empty-deck onboarding ──


def test_empty_deck_shows_onboarding_state(tray, fake_mw):
    col = fake_mw.col
    col.decks.id("Empty Deck")  # a deck with no cards
    tray.set_deck_tree(deck_node(col, "Empty Deck"), "Empty Deck")
    html = tray._web.page_html
    assert "No cards here yet" in html
    assert "add_card" in html  # the (edit-only) CTA


def test_nonempty_deck_has_no_onboarding_state(tray, fake_mw):
    assert "No cards here yet" not in tray._web.page_html


# ── all-decks: targeted section refresh keeps clean labels ──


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
    assert ">Parent<" in section_html or "Parent" in section_html


# ── IO cards never get the inline field editor in table mode ──


def test_io_card_routed_to_readonly_detail_in_table(tray, fake_mw, monkeypatch):
    col = fake_mw.col
    cid = col._test_cids["apple"]
    # Pretend apple's notetype is Image Occlusion.
    monkeypatch.setattr(tray_mod, "is_io_mid", lambda c, mid: True)
    tray.set_table_view(True, persist=False)

    assert tray._card_is_io(col, cid) is True
    tray._web.reset_log()
    tray._on_bridge_cmd(f"card_detail:{cid}")
    detail = "".join(tray._web.evals_matching("showCardDetail("))
    # IO detail has no editable field section / save wiring.
    assert "detail-fields" not in detail
    assert "occlusion" in detail.lower()


def test_io_card_edit_pencil_avoids_inline_editor(tray, fake_mw, monkeypatch):
    col = fake_mw.col
    cid = col._test_cids["apple"]
    tray._edit_target = "inline"
    monkeypatch.setattr(tray_mod, "is_io_mid", lambda c, mid: True)

    opened = []
    import aqt
    monkeypatch.setattr(aqt.dialogs, "open",
                        lambda *a, **k: opened.append(a) or None)
    tray._web.reset_log()
    tray._on_bridge_cmd(f"edit_card:{cid}")
    # IO note → Browser, not the inline field editor.
    assert opened and opened[0][0] == "Browser"
    assert "focusDetailFields()" not in tray._web.evals


# ── deferred/table op keeps the toolbar dropdowns current ──


def test_table_mode_op_emits_filter_options(tray, fake_mw):
    """In table mode ops full-render (emit_tags=False), so the op pipeline
    must re-emit the toolbar dropdown options itself — regression: the
    deferred/table branch used to skip _emit_filter_options."""
    flags_seen = []
    tray.flags_updated.connect(flags_seen.append)
    tray.set_table_view(True, persist=False)
    cid = fake_mw.col._test_cids["apple"]

    tray._on_bridge_cmd(f"flag_2:{cid}")  # a card change
    assert flags_seen, "flags dropdown not refreshed after a table-mode op"
    assert 2 in flags_seen[-1]
