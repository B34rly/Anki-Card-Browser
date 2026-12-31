"""Card frames: the base building blocks of every rendered unit.

Pure functions from card data to HTML — no collection access beyond the
`col` handle render_normal_card needs to fetch one card.
"""

from __future__ import annotations

from html import escape as _esc

from anki.cards import CardId
from anki.consts import (
    CARD_TYPE_NEW,
    QUEUE_TYPE_MANUALLY_BURIED,
    QUEUE_TYPE_NEW,
    QUEUE_TYPE_SIBLING_BURIED,
    QUEUE_TYPE_SUSPENDED,
)

from .sanitize import sanitize_card_html
from ..core.card_state import (
    build_state_badge,
    card_countdown_from_meta,
    card_state_from_meta,
)


def key_hint(key: str) -> str:
    """A small badge showing the keyboard shortcut for a button/menu row.

    The keys mirror the grid bindings in web/js/75_keyboard.js (they act on
    the focused unit, or the whole selection when one is active).
    """
    return f'<span class="key-hint">{key}</span>' if key else ""


def build_selection_bar() -> str:
    """The fixed bulk-action bar shown while a multiselect is active.

    Static page chrome: the selected cids are collected client-side, so every
    button goes through selectionAction (JS) rather than baked-in id lists.
    """
    swatches = "".join(
        f'<button class="flag-swatch" style="background:{c}" title="Flag {n} — key {n}" '
        f'onclick="selectionAction(event,\'flag_{n}\')"></button>'
        for n, c in FLAG_COLORS.items()
    )

    def btn(action: str, label: str, extra_cls: str = "", hint: str = "") -> str:
        return (
            f'<button class="sel-btn{extra_cls}" '
            f'onclick="selectionAction(event,\'{action}\')">{label}{key_hint(hint)}</button>'
        )

    return (
        f'<div id="selection-bar" onclick="event.stopPropagation()">'
        f'<span id="selection-count">0 selected</span>'
        f'<span class="flag-row">{swatches}'
        f'<button class="flag-swatch flag-clear" title="Clear flag — key 0" '
        f'onclick="selectionAction(event,\'flag_0\')">✕</button></span>'
        f'{btn("suspend", "Suspend", hint="S")}'
        f'{btn("unsuspend", "Unsuspend")}'
        f'{btn("bury", "Bury", hint="B")}'
        f'{btn("change_deck", "Change deck…")}'
        f'{btn("add_tag", "Add tag…")}'
        f'{btn("find_replace", "Find & replace…")}'
        f'{btn("change_notetype", "Change notetype…")}'
        f'{btn("delete", "Delete", " sel-danger", hint="Del")}'
        f'<button class="sel-btn sel-close" onclick="clearSelection()" '
        f'title="Clear selection">✕</button>'
        f'</div>'
    )


def build_add_card_ghost(deck_id: int) -> str:
    """The edit-mode "+ Add card" slot at the end of a deck's card grid.

    Opens Anki's Add Cards dialog pre-targeted at the deck (the add_card
    bridge command the header "+" menu already uses). Hidden in view mode;
    also serves as the empty-deck call to action.
    """
    return (
        f'<button class="add-card-ghost" '
        f'onclick="deckAction(event,\'add_card\',{deck_id})">'
        f'<span class="add-card-ghost-plus">+</span> Add card</button>'
    )


def build_empty_deck_state(add_deck_id: int | None = None) -> str:
    """Onboarding notice for a deck (or whole collection) with no cards.

    Offers an "Add card" button in edit mode when there's a real deck to add
    to (edit-only via the `edit-only` class); the all-decks root passes None.
    """
    cta = ""
    if add_deck_id:
        cta = (
            f'<button class="empty-state-clear edit-only" '
            f'onclick="deckAction(event,\'add_card\',{add_deck_id})">'
            f'+ Add your first card</button>'
        )
    return (
        '<div class="empty-state">'
        '<div class="empty-state-icon">'
        '<svg width="28" height="28" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/>'
        '<path d="M12 8v8M8 12h8"/></svg></div>'
        '<div class="empty-state-msg">No cards here yet</div>'
        f'{cta}'
        "</div>"
    )


def build_empty_state(search_text: str = "") -> str:
    """A friendly in-page notice for a filtered view with zero matches.

    The clear button routes through pycmd so the Qt toolbar (which owns the
    filter controls) resets everything via its normal clear-all path.
    """
    if search_text:
        msg = f"No cards match &ldquo;{_esc(search_text)}&rdquo;"
    else:
        msg = "No cards match the current filters"
    return (
        '<div class="empty-state">'
        '<div class="empty-state-icon">'
        '<svg width="28" height="28" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round"><circle cx="11" cy="11" r="8"/>'
        '<path d="m21 21-4.3-4.3"/></svg></div>'
        f'<div class="empty-state-msg">{msg}</div>'
        '<button class="empty-state-clear" '
        "onclick=\"pycmd('clear_filters:1')\">Clear all filters</button>"
        "</div>"
    )


def frame_classes(state: str, suspended: bool, buried: bool = False, *extra: str) -> str:
    """Class list for a card frame; suspended outranks buried, then the state."""
    parts = ["card-frame", *extra]
    if suspended:
        parts.append("suspended")
    elif buried:
        parts.append("buried")
    if state:
        parts.append(f"state-{state}")
    return " ".join(parts)


def build_tag_strip(tags: list[str]) -> str:
    """Build an inline scrollable tag strip for the card top bar.

    Pills are clickable: they set the toolbar's tag filter (tagClicked).
    """
    if not tags:
        return ""
    pills = " ".join(
        f'<span class="card-tag" data-tag="{_esc(t)}" '
        f'onclick="tagClicked(event,this)" title="Filter by this tag">{_esc(t)}</span>'
        for t in tags
    )
    return f'<div class="card-tag-strip">{pills}</div>'


# Flag colours (1-7) matching Anki's flag palette.
FLAG_COLORS = {
    1: "#e74c3c", 2: "#e67e22", 3: "#2ecc71", 4: "#3498db",
    5: "#e84393", 6: "#1abc9c", 7: "#9b59b6",
}


def build_flag_indicator(flag: int) -> str:
    """Build a small coloured dot showing a card's flag (empty if unflagged)."""
    color = FLAG_COLORS.get(flag)
    if not color:
        return ""
    return f'<span class="card-flag" style="background:{color}" title="Flag {flag}"></span>'


def build_flag_row(cids_str: str) -> str:
    """Build the row of flag swatches (1-7 + clear), used by card menus and
    the detail overlay's action bar."""
    swatches = "".join(
        f'<button class="flag-swatch" style="background:{c}" title="Flag {n}" '
        f'onclick="cardAction(event,\'flag_{n}\',\'{cids_str}\')"></button>'
        for n, c in FLAG_COLORS.items()
    )
    return (
        f'<div class="flag-row">{swatches}'
        f'<button class="flag-swatch flag-clear" title="Clear flag" '
        f'onclick="cardAction(event,\'flag_0\',\'{cids_str}\')">✕</button>'
        f'</div>'
    )


def build_card_menu(
    cids_str: str,
    *,
    suspended: bool,
    buried: bool,
    is_group: bool,
    can_reposition: bool,
    delete_label: str,
) -> str:
    """Build the inner buttons of a card / group dropdown menu.

    All actions operate on *cids_str* (a comma-separated card-id list), so the
    same menu serves single cards, IO groups and note groups.
    """
    suffix = " all" if is_group else ""
    susp_action = "unsuspend" if suspended else "suspend"
    susp_label = ("Unsuspend" if suspended else "Suspend") + suffix + key_hint("S")
    bury_action = "unbury" if buried else "bury"
    bury_label = ("Unbury" if buried else "Bury") + suffix + key_hint("B")
    bury_btn = f'<button onclick="cardAction(event,\'{bury_action}\',\'{cids_str}\')">{bury_label}</button>'

    reposition_btn = (
        f'<button onclick="cardAction(event,\'reposition\',\'{cids_str}\')">Reposition…</button>'
        if can_reposition else ""
    )

    return (
        f'{build_flag_row(cids_str)}'
        f'<hr class="card-menu-sep">'
        f'<button onclick="cardAction(event,\'{susp_action}\',\'{cids_str}\')">{susp_label}</button>'
        f'{bury_btn}'
        f'<button onclick="cardAction(event,\'review_now\',\'{cids_str}\')">Review{suffix} now</button>'
        f'<button onclick="cardAction(event,\'set_due\',\'{cids_str}\')">Set due date…</button>'
        f'<button onclick="cardAction(event,\'forget\',\'{cids_str}\')">Forget{suffix}</button>'
        f'{reposition_btn}'
        f'<hr class="card-menu-sep">'
        f'<button onclick="cardAction(event,\'add_tag\',\'{cids_str}\')">Add tag…</button>'
        f'<button onclick="cardAction(event,\'remove_tag\',\'{cids_str}\')">Remove tag…</button>'
        f'<button onclick="cardAction(event,\'change_deck\',\'{cids_str}\')">Change deck…</button>'
        f'<button onclick="cardAction(event,\'change_notetype\',\'{cids_str}\')">Change notetype…</button>'
        f'<hr class="card-menu-sep">'
        f'<button class="card-menu-danger edit-only" onclick="deleteCard(event,\'{cids_str}\')">{delete_label}{key_hint("Del")}</button>'
    )


def render_normal_card(col, cid: int) -> str:
    """Render full card HTML for a single non-IO card (called during lazy load)."""
    card = col.get_card(CardId(cid))
    suspended = card.queue == QUEUE_TYPE_SUSPENDED
    buried = card.queue in (QUEUE_TYPE_MANUALLY_BURIED, QUEUE_TYPE_SIBLING_BURIED)
    is_new = card.queue == QUEUE_TYPE_NEW or card.type == CARD_TYPE_NEW
    m = {"queue": card.queue, "type": card.type, "due": card.due}
    state = card_state_from_meta(m, col.sched.today)
    countdown = card_countdown_from_meta(m, col.sched.today)
    cls = frame_classes(state, suspended, buried)

    answer_html = sanitize_card_html(card.answer())
    badge = build_state_badge(state, countdown)
    flag_html = build_flag_indicator(card.user_flag())
    try:
        tags = card.note().tags
    except Exception:
        tags = []
    tag_strip = build_tag_strip(tags)
    menu = build_card_menu(
        str(cid), suspended=suspended, buried=buried, is_group=False,
        can_reposition=is_new, delete_label="Delete card",
    )
    return (
        f'<div class="{cls}" data-cid="{cid}" draggable="true" onclick="expandCard(this)">'
        f'  <div class="card-top-bar">'
        f'    {flag_html}'
        f'    {badge}'
        f'    {tag_strip}'
        f'    <div class="card-actions">'
        f'      <button class="edit-card-btn" onclick="editCard(event,{cid})" title="Edit card — key E">&#9998;</button>'
        f'      <button class="card-menu-btn" onclick="toggleMenu(event,{cid})">&#8942;</button>'
        f'    </div>'
        f'  </div>'
        f'  <div class="card-menu" id="menu-{cid}" onclick="event.stopPropagation()">'
        f'    {menu}'
        f'  </div>'
        f'  <div class="card-content">{answer_html}</div>'
        f'</div>'
    )


def format_deck_path(full_path: str) -> str:
    """Return a truncated path-style label with the leaf part bolded."""
    parts = full_path.split("::")
    leaf = _esc(parts[-1])
    if len(parts) <= 2:
        prefix_parts = [_esc(p) for p in parts[:-1]]
    else:
        tail3 = parts[-3:]
        tail2 = parts[-2:]
        if sum(len(p) for p in tail3) + 4 <= 50:
            prefix_parts = ["..."] + [_esc(p) for p in tail3[:-1]]
        else:
            prefix_parts = ["..."] + [_esc(p) for p in tail2[:-1]]
    prefix = "::".join(prefix_parts)
    if prefix:
        return f'<span class="deck-path">{prefix}::</span><span class="deck-leaf">{leaf}</span>'
    return f'<span class="deck-leaf">{leaf}</span>'


# ── Note group rendering ──
