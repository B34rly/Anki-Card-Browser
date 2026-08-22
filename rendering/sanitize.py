"""Best-effort scrub of card-derived HTML before it is shown in the grid.

The browser renders many notes' answer/field HTML at once into a page that
also hosts the pycmd bridge. Card content is user data and Anki cards ARE
HTML, so visual markup is kept — but the executable vectors are removed:
event-handler attributes (``onerror=…``), ``<script>``/``<iframe>``/
``<object>``/``<embed>`` elements, and ``javascript:`` URLs. A maliciously
crafted note (e.g. from an imported shared deck) could otherwise fire the
bridge's mutating commands the moment its card scrolled into view.

This is defence in depth, not a guaranteed boundary: the grid is a browsing
surface that never ran card scripts, so nothing that displayed before is
lost. It is deliberately NOT applied to the inline field editor, which shows
one note the user chose to edit and must round-trip its raw HTML intact.
"""
from __future__ import annotations

import re

# <script>…</script> and friends, including their contents.
_ELEMENT_RE = re.compile(
    r"<\s*(script|iframe|object|embed)\b[^>]*>.*?<\s*/\s*\1\s*>",
    re.IGNORECASE | re.DOTALL,
)
# Any stray/self-closing/unbalanced tag of those kinds.
_ELEMENT_OPEN_RE = re.compile(
    r"<\s*/?\s*(?:script|iframe|object|embed)\b[^>]*>",
    re.IGNORECASE,
)
# on<event>="…" / '…' / bare — HTML has no non-handler attribute of this shape.
_EVENT_ATTR_RE = re.compile(
    r"""\son[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""",
    re.IGNORECASE,
)
# javascript: at the head of an href/src value (both quote styles + bare).
_JS_URL_RE = re.compile(
    r"""(\b(?:href|src)\s*=\s*)(["']?)\s*javascript:""",
    re.IGNORECASE,
)


def sanitize_card_html(html: str) -> str:
    """Strip executable vectors from card display HTML (keeps visual markup)."""
    if not html or "<" not in html:
        return html
    html = _ELEMENT_RE.sub("", html)
    html = _ELEMENT_OPEN_RE.sub("", html)
    html = _EVENT_ATTR_RE.sub("", html)
    html = _JS_URL_RE.sub(r"\1\2", html)
    return html
