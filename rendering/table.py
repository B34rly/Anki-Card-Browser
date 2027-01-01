"""Flat table view: one row per card, built from card metadata alone.

The table is the triage counterpart to the spatial grid — a globally sorted,
compact list that answers questions per-section sorting can't ("the worst
lapse counts across everything"). Every cell comes from the metadata the
render already fetched (sfld, deck, due, ease, …), so building rows costs
no extra SQL and no template rendering.

Rows carry data-cid and open the detail overlay through the same
expandCard/maybeSelect path as card frames, and the table body carries its
rows' ids in order (data-units) as a deck's card container does, so selection,
the bulk bar and keyboard navigation work unchanged. Column headers send
`sort:<key>` so the Qt toolbar owns the sort state, exactly like every other
filter control.
"""
from __future__ import annotations

from html import escape as _esc

from anki.consts import (
    QUEUE_TYPE_MANUALLY_BURIED,
    QUEUE_TYPE_SIBLING_BURIED,
    QUEUE_TYPE_SUSPENDED,
)

from ..core.card_state import card_countdown_from_meta, card_state_from_meta
from .frames import FLAG_COLORS

# Keep the DOM bounded on huge collections — beyond this the user should
# narrow the filters (the notice row says so).
TABLE_ROW_LIMIT = 5000

# (sort key, column label). Sort keys match the toolbar's sort dropdown.
_COLUMNS = (
    ("state", "State"),
    ("sort_field", "Front"),
    ("deck", "Deck"),
    ("due", "Due"),
    ("ease", "Ease"),
    ("interval", "Interval"),
    ("lapses", "Lapses"),
    ("reps", "Reviews"),
)


def _state_cell(m: dict, today: int) -> str:
    q = m["queue"]
    if q == QUEUE_TYPE_SUSPENDED:
        return '<span class="row-state st-suspended">suspended</span>'
    if q in (QUEUE_TYPE_MANUALLY_BURIED, QUEUE_TYPE_SIBLING_BURIED):
        return '<span class="row-state st-buried">buried</span>'
    state = card_state_from_meta(m, today) or "none"
    label = {
        "new": "new", "learn": "learn", "review-due": "due",
        "review-soon": "soon", "review-mid": "later", "review-later": "later",
    }.get(state, "")
    return f'<span class="row-state st-{state}">{label}</span>'


def _row_html(cid: int, m: dict, today: int, deck_name: str) -> str:
    flag = m.get("flags", 0) or 0
    flag_html = (
        f'<span class="row-flag" style="background:{FLAG_COLORS[flag]}"></span>'
        if flag in FLAG_COLORS else ""
    )
    ease = m.get("factor", 0)
    ease_txt = f"{ease // 10}%" if ease else "—"
    ivl = m.get("ivl", 0)
    ivl_txt = f"{ivl}d" if ivl > 0 else "—"
    due_txt = card_countdown_from_meta(m, today) or "—"
    front = _esc(str(m.get("sfld", "")))[:120]
    return (
        f'<tr class="card-row" id="card-{cid}" data-cid="{cid}" onclick="expandCard(this)">'
        f'<td class="col-state">{flag_html}{_state_cell(m, today)}</td>'
        f'<td class="col-front" title="{front}">{front}</td>'
        f'<td class="col-deck">{_esc(deck_name)}</td>'
        f'<td class="col-num">{due_txt}</td>'
        f'<td class="col-num">{ease_txt}</td>'
        f'<td class="col-num">{ivl_txt}</td>'
        f'<td class="col-num">{m.get("lapses", 0)}</td>'
        f'<td class="col-num">{m.get("reps", 0)}</td>'
        f'</tr>'
    )


def build_card_table(
    ordered_cids, meta: dict, today: int, deck_names: dict,
    sort_key: str, sort_reverse: bool,
) -> str:
    """The full table for *ordered_cids* (already filtered and sorted)."""
    arrow = " ▼" if sort_reverse else " ▲"
    headers = "".join(
        f'<th data-sort="{key}" onclick="tableSort(event,\'{key}\')">'
        f'{label}{arrow if key == sort_key else ""}</th>'
        for key, label in _COLUMNS
    )
    shown = ordered_cids[:TABLE_ROW_LIMIT]
    row_cids = [cid for cid in shown if cid in meta]
    rows = "".join(
        _row_html(cid, meta[cid], today, deck_names.get(meta[cid].get("did", 0), ""))
        for cid in row_cids
    )
    notice = ""
    if len(ordered_cids) > len(shown):
        notice = (
            f'<div class="table-notice">Showing the first {len(shown):,} of '
            f'{len(ordered_cids):,} cards — narrow the filters to see the rest.</div>'
        )
    return (
        f'<div class="card-table-wrap">'
        f'<table class="card-table">'
        f'<thead><tr>{headers}</tr></thead>'
        f'<tbody data-units="{",".join(map(str, row_cids))}">{rows}</tbody>'
        f'</table>{notice}</div>'
    )
