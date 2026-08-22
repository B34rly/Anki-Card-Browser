"""Change Notetype hands off to Anki's own dialog — the single-notetype
rule, the picker UI and the op all live there. We only resolve the cids to
note ids and open it (from the card menu and the selection bar)."""
from __future__ import annotations

import aqt.changenotetype
from anki.cards import CardId

from conftest import addon_module

addon_module("tray.actions")


def _capture_dialog(monkeypatch):
    seen = {}

    def fake_dialog(*, parent, note_ids):
        seen["parent"] = parent
        seen["note_ids"] = list(note_ids)

    monkeypatch.setattr(aqt.changenotetype, "change_notetype_dialog", fake_dialog)
    return seen


def test_menu_change_notetype_opens_dialog(tray, fake_mw, monkeypatch):
    col = fake_mw.col
    cid = col._test_cids["apple"]
    seen = _capture_dialog(monkeypatch)

    tray._on_bridge_cmd(f"change_notetype:{cid}")

    assert seen["note_ids"] == [col.get_card(CardId(cid)).note().id]


def test_bulk_change_notetype_spans_selection_and_keeps_it(tray, fake_mw, monkeypatch):
    col = fake_mw.col
    cids = col._test_cids
    seen = _capture_dialog(monkeypatch)
    tray._web.reset_log()

    tray._on_bridge_cmd(f"bulk:change_notetype:{cids['apple']},{cids['banana']}")

    expected = sorted(
        col.get_card(CardId(cids[k])).note().id for k in ("apple", "banana")
    )
    assert seen["note_ids"] == expected
    # The dialog is async (may be cancelled) — the selection must survive.
    assert not any("clearSelection()" in e for e in tray._web.evals)
