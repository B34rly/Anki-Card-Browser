"""State colours for the page, taken from Anki's theme.

The tray injects these as CSS variables so the card frames, badges and
header counts follow the user's Anki theme instead of hardcoded colours.
"""
from __future__ import annotations


def get_state_colors() -> dict[str, str]:
    """Return a dict of CSS variable values for state colors, including bg variants."""
    try:
        from aqt import colors as c
        from aqt.theme import theme_manager as tm
        new_hex = tm.var(c.STATE_NEW)
        learn_hex = tm.var(c.STATE_LEARN)
        review_hex = tm.var(c.STATE_REVIEW)
    except Exception:
        new_hex, learn_hex, review_hex = "#3b82f6", "#dc2626", "#16a34a"

    def _hex_to_rgba(h: str, alpha: float) -> str:
        h = h.lstrip("#")
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return f"rgba({r},{g},{b},{alpha})"

    return {
        "--state-new-color": new_hex,
        "--state-learn-color": learn_hex,
        "--state-review-color": review_hex,
        "--state-review-70": _hex_to_rgba(review_hex, 0.70),
        "--state-review-50": _hex_to_rgba(review_hex, 0.50),
        "--state-review-30": _hex_to_rgba(review_hex, 0.30),
        "--state-new-bg": _hex_to_rgba(new_hex, 0.12),
        "--state-learn-bg": _hex_to_rgba(learn_hex, 0.12),
        "--state-review-bg": _hex_to_rgba(review_hex, 0.12),
        "--state-review-soon-bg": _hex_to_rgba(review_hex, 0.08),
        "--state-review-mid-bg": _hex_to_rgba(review_hex, 0.06),
        "--state-review-later-bg": _hex_to_rgba(review_hex, 0.04),
    }
