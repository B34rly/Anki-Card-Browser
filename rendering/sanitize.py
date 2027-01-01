"""Scrub of card-derived HTML before it is shown in the grid.

The browser renders many notes' answer/field HTML at once into a page that
also hosts the pycmd bridge. Card content is user data and Anki cards ARE
HTML, so visual markup is kept — but the executable vectors are removed:
event-handler attributes (``onerror=…``), ``<script>``/``<iframe>``/
``<object>``/``<embed>`` elements, and ``javascript:`` URLs. A maliciously
crafted note (e.g. from an imported shared deck) could otherwise fire the
bridge's mutating commands the moment its card scrolled into view.

The HTML is parsed and written out again rather than pattern-matched: every
tag in the output is one this module emitted, with attributes it checked and
quoted itself, so the page's parser cannot read the markup differently from
the way it was checked. Text is never rewritten beyond re-escaping.

The grid is a browsing surface that never ran card scripts, so nothing that
displayed before is lost. This is deliberately NOT applied to the inline
field editor, which shows one note the user chose to edit and must
round-trip its raw HTML intact.
"""
from __future__ import annotations

import re
from html import escape as _escape
from html.parser import HTMLParser

# Dropped together with everything inside them.
_DROP_WITH_CONTENT = frozenset({"script", "iframe"})
# Only the tag is dropped. <embed> is void, and an unclosed <object> must not
# take the rest of the card with it; its fallback content is ordinary markup.
_DROP_TAG_ONLY = frozenset({"object", "embed"})

_TAG_NAME_RE = re.compile(r"[a-z][a-z0-9:-]*\Z")
# Characters that could end or re-open an attribute once written back out.
_UNSAFE_ATTR_NAME_RE = re.compile(r"""[\s"'<>=`/]""")
_URL_FILLER_RE = re.compile(r"[\x00-\x20]+")


def _is_script_url(value: str) -> bool:
    """True when an attribute value is a script URL.

    Browsers ignore ASCII control chars and whitespace inside the scheme, so
    ``java\\tscript:`` must be caught, not just the literal spelling. The
    parser has already entity-decoded the value.
    """
    value = _URL_FILLER_RE.sub("", value).lower()
    return value.startswith(("javascript:", "vbscript:"))


class _Scrubber(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self._dropping: list[str] = []  # open _DROP_WITH_CONTENT elements
        self._in_style = False

    def _open_tag(self, tag: str, attrs, close: str) -> None:
        if tag in _DROP_WITH_CONTENT:
            if not close:
                self._dropping.append(tag)
            return
        if self._dropping or tag in _DROP_TAG_ONLY or not _TAG_NAME_RE.match(tag):
            return
        parts = [tag]
        for name, value in attrs:
            if name.startswith("on") or _UNSAFE_ATTR_NAME_RE.search(name):
                continue
            if value is None:
                parts.append(name)
            # Any attribute can carry a URL (href, src, action, formaction,
            # xlink:href…), so the scheme check is not tied to a name list.
            elif not _is_script_url(value):
                parts.append(f'{name}="{_escape(value)}"')
        self.out.append(f"<{' '.join(parts)}{close}>")
        self._in_style = tag == "style" and not close

    def handle_starttag(self, tag, attrs):
        self._open_tag(tag, attrs, "")

    def handle_startendtag(self, tag, attrs):
        self._open_tag(tag, attrs, "/")

    def handle_endtag(self, tag):
        if tag in _DROP_WITH_CONTENT:
            if tag in self._dropping:
                while self._dropping.pop() != tag:
                    pass
            return
        if self._dropping or tag in _DROP_TAG_ONLY or not _TAG_NAME_RE.match(tag):
            return
        self._in_style = False
        self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if self._dropping:
            return
        if self._in_style:
            self.out.append(sanitize_card_css(data))
        else:
            self.out.append(_escape(data, quote=False))


def sanitize_card_css(css: str) -> str:
    """Make stylesheet text safe to write inside a ``<style>`` element.

    CSS is raw text and cannot be entity-escaped. With every "</" broken, the
    page cannot end the element earlier than the writer meant it to.
    """
    return css.replace("</", "< /")


def sanitize_card_html(html: str) -> str:
    """Strip executable vectors from card display HTML (keeps visual markup)."""
    if not html or "<" not in html:
        return html
    scrubber = _Scrubber()
    scrubber.feed(html)
    scrubber.close()
    if scrubber._in_style:
        # An unclosed <style> would read the rest of the page as CSS.
        scrubber.out.append("</style>")
    return "".join(scrubber.out)
