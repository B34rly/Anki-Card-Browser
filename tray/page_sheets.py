"""Which notetype stylesheets the tray page holds, so each is sent once.

Card content is built without its notetype's CSS (rendering/card_sheets.py).
Whatever builds it records the sheet in PageSheets.needed, and the tray
empties that just before it sends the content: into the markup of a new page,
or as an update naming only the sheets the current page lacks or holds an
older text of. A notetype edited while the page is open is therefore restyled
by the next content sent for it, and by the page render a notetype op causes.
"""
from __future__ import annotations

import json

from ..rendering import CardSheets, build_card_sheets, sanitize_card_css


class PageSheets:
    def __init__(self) -> None:
        self.needed: CardSheets = {}  # by content built and not yet sent
        self._held: CardSheets = {}   # by the page, as last sent

    def for_new_page(self) -> str:
        """The sheet-holding element of a page about to replace the current one."""
        self._held = dict(self.needed)
        self.needed.clear()
        return build_card_sheets(self._held)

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
        # The same text the page markup would hold (build_card_sheets).
        payload = {str(mid): sanitize_card_css(css) for mid, css in fresh.items()}
        return f"setCardSheets({json.dumps(payload)})"
