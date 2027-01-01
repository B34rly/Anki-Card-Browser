"""The detail overlay for CardTray: opening it for a card or note group,
keeping it current, and the inline field editor it hosts.

DetailOverlayMixin tracks which unit is open (_open_detail) and pushes the
overlay body built by details.py. Shares CardTray's state contract (see
tray.py).
"""
from __future__ import annotations

import json

from anki.cards import CardId
from aqt import mw
from aqt.operations import CollectionOp

from ..core.card_data import is_io_mid
from . import details


class DetailOverlayMixin:
    def _on_card_detail(self, col, payload: str) -> None:
        # A note-group lead can arrive here too (e.g. arrow-navigating onto a
        # not-yet-loaded placeholder) — show the right detail kind.
        cid = int(payload)
        if cid in self._builder.note_groups:
            self._push_note_detail(col, cid)
        else:
            self._push_card_detail(col, cid)

    def _on_note_detail(self, col, payload: str) -> None:
        self._push_note_detail(col, int(payload))

    def _on_detail_closed(self, col, payload: str) -> None:
        self._open_detail = None

    def _card_is_io(self, col, cid: int) -> bool:
        """True when *cid* is an Image Occlusion card (by notetype).

        Checks the notetype directly rather than the render-populated
        io_groups map, so it's correct in table mode too (where groups
        aren't built) — otherwise IO cards there would fall through to the
        inline field editor over raw occlusion JSON.
        """
        try:
            return is_io_mid(col, col.get_card(CardId(cid)).note().mid)
        except Exception:
            return False

    def _push_card_detail(self, col, cid: int, is_refresh: bool = False) -> bool:
        """Build and show the detail overlay for a single card or IO group."""
        try:
            if cid in self._builder.io_groups:
                html = details.build_io_detail(
                    col, self._builder.io_groups[cid], self._sheets.needed
                )
            elif self._card_is_io(col, cid):
                # Table mode / ungrouped: still render as occlusion (read-only
                # fields), never the free-form editor over occlusion JSON.
                html = details.build_io_detail(col, [cid], self._sheets.needed)
            else:
                html = details.build_card_detail(col, cid, self._sheets.needed)
        except Exception:
            return False  # the unit vanished; leave the page as it is
        self._open_detail = ("card", cid)
        self._eval_show_detail(html, cid, is_refresh)
        return True

    def _push_note_detail(self, col, lead_cid: int, is_refresh: bool = False) -> bool:
        """Build and show the detail overlay for a multi-card note group."""
        try:
            html = details.build_note_detail(
                col, self._builder.note_groups, lead_cid
            )
        except Exception:
            return False
        self._open_detail = ("note", lead_cid)
        self._eval_show_detail(html, lead_cid, is_refresh)
        return True

    def _eval_show_detail(self, html: str, unit_id: int, is_refresh: bool) -> None:
        # is_refresh lets the JS drop a push that races the close animation
        # (the page already closed the overlay but its detail_closed message
        # hasn't reached us yet — accepting the push would reopen it).
        flag = "true" if is_refresh else "false"
        self._eval_card_html(
            f"showCardDetail({json.dumps(html)}, {unit_id}, {flag})"
        )

    def _refresh_open_detail(self, col) -> None:
        """Re-push the open detail overlay after an action changed its unit.

        No-op when no detail is open — including after a full re-render,
        which resets the overlay and clears the state. If the unit can no
        longer be rendered (deleted underneath the overlay), close it rather
        than leave stale content.
        """
        if self._open_detail is None:
            return
        kind, oid = self._open_detail
        ok = (
            self._push_note_detail(col, oid, is_refresh=True) if kind == "note"
            else self._push_card_detail(col, oid, is_refresh=True)
        )
        if not ok:
            self._open_detail = None
            self._web.eval("closeOverlay()")

    # ── Inline editing ──

    def _on_edit_card(self, col, payload: str) -> None:
        """Explicit ✎ buttons on card frames — obeys the edit_target config.

        "inline" opens the unit's detail popup (whose fields are editable in
        place) and drops focus into the first field; "browser" (and IO notes,
        whose fields hold occlusion JSON) opens Anki's Browser. The popup's
        own ✎ Edit button never comes through here — it just focuses the
        fields client-side (focusDetailFields).
        """
        cid = int(payload)
        if self._edit_target == "inline" and not self._card_is_io(col, cid):
            self._on_card_detail(col, payload)
            self._web.eval("focusDetailFields()")
            return
        self._web.eval("closeOverlay()")
        from aqt import dialogs
        browser = dialogs.open("Browser", mw)
        if browser:
            browser.search_for(f"cid:{payload}")

    def _on_save_note(self, col, payload: str) -> None:
        """Inline editor Save: JSON {nid, unit, fields} → update_note op.

        The op pipeline refreshes the grid card; the success callback swaps
        the overlay back to the read view and toasts.
        """
        try:
            data = json.loads(payload)
            nid = int(data["nid"])
            fields = [str(f) for f in data["fields"]]
            unit = int(data["unit"])
        except Exception:
            return
        # Bind the save to the overlay that's actually open: the editor may
        # only rewrite the note behind the currently-shown detail unit. Stops
        # a crafted save_note payload (e.g. from event-handler markup in a
        # rendered note) from overwriting an arbitrary note by id.
        if self._open_detail is None or unit != self._open_detail[1]:
            return
        try:
            note = col.get_card(CardId(unit)).note()
        except Exception:
            return
        if note.id != nid:
            return
        if len(fields) != len(note.fields):
            # The notetype changed under the open form; saving would scramble
            # field assignments.
            self.show_toast("Note layout changed. Not saved.")
            return
        note.fields = fields

        def _back_to_view(_res) -> None:
            self.show_op_toast("Saved")
            self._on_card_detail(col, str(unit))

        CollectionOp(self, lambda c: c.update_note(note)).success(
            _back_to_view
        ).run_in_background(initiator=self)
