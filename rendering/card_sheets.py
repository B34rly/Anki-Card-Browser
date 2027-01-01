"""Card content without its notetype stylesheet, and the page's one copy of it.

Anki's renderer returns each side of a card with the notetype's CSS in front
of it. Shown that way, a page of cards parses and applies one stylesheet per
card. Here the two are kept apart: a side is built without its sheet, which is
recorded by notetype id so that the page holds it once for all of its cards.
"""
from __future__ import annotations

from .sanitize import sanitize_card_css, sanitize_card_html

CardSheets = dict[int, str]  # notetype id → that notetype's CSS


def card_question_html(card, sheets: CardSheets) -> str:
    """The card's question side; its notetype's sheet is added to *sheets*."""
    return _side_html(card, card.render_output().question_text, sheets)


def card_answer_html(card, sheets: CardSheets) -> str:
    """The card's answer side; its notetype's sheet is added to *sheets*."""
    return _side_html(card, card.render_output().answer_text, sheets)


def _side_html(card, text: str, sheets: CardSheets) -> str:
    sheets[card.note().mid] = card.render_output().css
    return sanitize_card_html(text)


def build_card_sheets(sheets: CardSheets) -> str:
    """The page element that holds the notetype stylesheets.

    The sheets are not scoped to their notetype's cards, so where two of them
    disagree the later one wins. They are kept in notetype-id order to make
    that the same notetype on every page, whichever cards were shown first.
    setCardSheets (web/js/42_card_sheets.js) adds to this element in the
    same order.
    """
    styles = "".join(
        f'<style data-notetype="{mid}">{sanitize_card_css(sheets[mid])}</style>'
        for mid in sorted(sheets)
    )
    return f'<div id="card-sheets" hidden>{styles}</div>'
