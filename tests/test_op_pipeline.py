"""The unified CollectionOp refresh pipeline.

Our own mutations run as ops and refresh through the same
operation_did_execute path as external changes (the conftest fake_mw makes
ops synchronous). These tests pin the guarantees the migration added —
each was a confirmed staleness bug beforehand (ROADMAP §4 findings 3–5).
"""
from __future__ import annotations

from conftest import add_basic_note, addon_module, deck_node


def test_partial_group_move_forces_full_render(tray, fake_mw, monkeypatch):
    """Moving one inner card out of a rendered note group must fully
    re-render (stale group maps previously resurrected the moved card)."""
    col = fake_mw.col
    nt = col.models.by_name("Basic (and reversed card)")
    note = col.new_note(nt)
    note["Front"] = "pair front"
    note["Back"] = "pair back"
    col.add_note(note, col.decks.id("Parent::Alpha"))

    tray.display_mode = "notes"
    tray.set_deck_tree(deck_node(col, "Parent"), "Parent")
    lead, second = note.card_ids()
    assert lead in tray._builder.note_groups

    beta_did = col.decks.id_for_name("Parent::Beta")
    monkeypatch.setattr(
        addon_module("tray.actions"), "prompt_change_deck",
        lambda parent, c, ids: beta_did,
    )
    pages_before = len(tray._web.pages)
    tray._on_bridge_cmd(f"change_deck:{second}")  # one inner card only

    assert col.get_card(second).did == beta_did
    assert len(tray._web.pages) == pages_before + 1, \
        "group-touching move must fall back to a full render"
    # the fresh page shows the moved card outside the (now 1-card) group
    assert second not in tray._builder.note_groups.get(lead, [lead])


def test_force_review_refreshes_page(tray, fake_mw):
    """'Force review all' now runs as an op → badges refresh (previously
    the browser kept stale New/Upcoming states)."""
    col = fake_mw.col
    alpha_did = col.decks.id_for_name("Parent::Alpha")

    from aqt.qt import QMessageBox
    orig = QMessageBox.question
    QMessageBox.question = staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.Yes
    )
    try:
        tray._web.reset_log()
        tray._on_bridge_cmd(f"force_review_deck:{alpha_did}")
    finally:
        QMessageBox.question = orig

    assert fake_mw.moved_to == ["review"]
    # the op pipeline refreshed the affected notes in place
    assert tray._web.evals_matching("replaceCard(") or tray._web.pages


def test_external_edit_refreshes_open_detail(tray, fake_mw):
    """An external op touching the card shown in the open detail overlay
    re-pushes the detail (previously it stayed stale indefinitely)."""
    from types import SimpleNamespace

    from aqt import gui_hooks

    col = fake_mw.col
    cids = col._test_cids
    tray._on_bridge_cmd(f"card_detail:{cids['banana']}")
    assert tray._open_detail == ("card", cids["banana"])

    note = col.get_note(col._test_notes["banana"].id)
    note["Back"] = "loaf, externally edited"
    col.update_note(note)  # direct write, like another add-on would
    tray._web.reset_log()
    gui_hooks.operation_did_execute(
        SimpleNamespace(card=True, note=True, deck=False, notetype=False,
                        study_queues=False),
        None,
    )

    details = tray._web.evals_matching("showCardDetail(")
    assert len(details) == 1
    assert "externally edited" in details[0]


def test_external_delete_closes_open_detail(tray, fake_mw, monkeypatch):
    """Deleting the shown card (our op or external) closes the overlay."""
    col = fake_mw.col
    cids = col._test_cids
    monkeypatch.setattr(
        addon_module("tray.actions"), "confirm_delete", lambda p, n: True
    )
    tray._on_bridge_cmd(f"card_detail:{cids['apple']}")
    tray._web.reset_log()
    tray._on_bridge_cmd(f"delete_card:{cids['apple']}")

    assert tray._open_detail is None
    assert tray._web.evals_matching("closeOverlay()")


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


# ── The toolbar's flag and notetype lists follow each op ──


def _external_op(**changed) -> None:
    """Report a change made directly on the collection, as Anki does for an
    op the tray did not start."""
    from types import SimpleNamespace

    from aqt import gui_hooks

    flags = dict(card=False, note=False, deck=False, notetype=False,
                 study_queues=False)
    gui_hooks.operation_did_execute(SimpleNamespace(**{**flags, **changed}), None)


def test_flag_list_follows_the_flags_in_the_tree(tray, fake_mw):
    """The sample tree has one flagged card: banana, flag 1."""
    from anki.cards import CardId

    col = fake_mw.col
    cids = col._test_cids
    seen = []
    tray.flags_updated.connect(seen.append)

    tray._on_bridge_cmd(f"flag_4:{cids['elder']}")  # a flag new to the tree
    assert seen[-1] == [1, 4]

    tray._on_bridge_cmd(f"flag_0:{cids['banana']}")  # the last card with flag 1
    assert seen[-1] == [4]

    outside = add_basic_note(col, "Elsewhere", "kiwi", "x").card_ids()[0]
    col.set_user_flag_for_cards(6, [CardId(outside)])
    _external_op(card=True)
    assert seen[-1] == [4]


def test_notetype_list_follows_the_notetypes_in_the_tree(tray, fake_mw):
    col = fake_mw.col
    basic = (col.models.by_name("Basic")["id"], "Basic")
    cloze = col.models.by_name("Cloze")
    seen = []
    tray.notetypes_updated.connect(seen.append)

    def add_cloze(deck: str):
        note = col.new_note(cloze)
        note["Text"] = "{{c1::lemon}} curd"
        col.add_note(note, col.decks.id(deck))
        _external_op(card=True, note=True)
        return note

    add_cloze("Elsewhere")  # a notetype used outside the tree only
    assert seen[-1] == [basic]

    note = add_cloze("Parent::Beta")
    assert seen[-1] == [basic, (cloze["id"], "Cloze")]

    col.remove_notes([note.id])
    _external_op(card=True, note=True)
    assert seen[-1] == [basic]
