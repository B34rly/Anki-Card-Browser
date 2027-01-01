"""Which notetype stylesheets the tray page holds, so each is sent once.

Card content is built without its notetype's CSS (rendering/card_sheets.py).
Whatever builds it records the sheet in PageSheets.needed, and the tray
empties that just before it sends the content: into the script of a new page,
or as an update naming only the sheets the current page lacks or holds an
older text of. A notetype edited while the page is open is therefore restyled
by the next content sent for it, and by the page render a notetype op causes.

Either way the text reaches setCardSheets (web/js/42_card_sheets.js), which
confines each sheet to its notetype's cards.
"""
from __future__ import annotations

import json

from ..rendering import CardSheets


def _js_object(sheets: CardSheets) -> str:
    """*sheets* as a JS object literal, notetype id → CSS.

    With no "<" left in it the literal can also stand in a <script> element
    of the page markup: CSS text cannot end that element or open a comment.
    """
    by_id = {str(mid): css for mid, css in sheets.items()}
    return json.dumps(by_id).replace("<", "\\u003c")


class PageSheets:
    def __init__(self) -> None:
        self.needed: CardSheets = {}  # by content built and not yet sent
        self._held: CardSheets = {}   # by the page, as last sent

    def for_new_page(self) -> str:
        """The sheets a page about to replace the current one starts with,
        as a JS object literal for its script."""
        self._held = dict(self.needed)
        self.needed.clear()
        return _js_object(self._held)

    def update_js(self) -> str:
        """JS that gives the page the needed sheets it lacks; empty if none."""
        fresh = {
            mid: css for mid, css in self.needed.items()
            if self._held.get(mid) != css
        }
        self.needed.clear()
        if not fresh:
            return ""
        self._held.update(fresh)
        return f"setCardSheets({_js_object(fresh)})"
