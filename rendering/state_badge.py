"""The state badge shown in a card's corner: icon plus countdown text."""
from __future__ import annotations

from html import escape as _esc

STATE_ICONS = {
    "new": (
        '<svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor">'
        '<path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 '
        '3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>'
    ),
    "learn": (
        '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="2.5" stroke-linecap="round" '
        'stroke-linejoin="round"><path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/></svg>'
    ),
    "review": (
        '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="2.5" stroke-linecap="round" '
        'stroke-linejoin="round"><circle cx="12" cy="12" r="10"/>'
        '<path d="M12 6v6l4 2"/></svg>'
    ),
}


def build_state_badge(state: str, countdown: str) -> str:
    """Build the HTML for the state badge shown in the card corner."""
    if not state:
        return ""
    # Review sub-states all share the 'review' icon
    icon_key = "review" if state.startswith("review") else state
    icon = STATE_ICONS.get(icon_key, "")
    text = f'<span class="card-state-text">{_esc(countdown)}</span>' if countdown else ""
    return f'<span class="card-state-badge"><span class="card-state-icon">{icon}</span>{text}</span>'
