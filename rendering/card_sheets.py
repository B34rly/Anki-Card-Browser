"""Card sides without their notetype stylesheet, which the page holds once.

Anki's renderer returns each side of a card with the notetype's CSS in front
of it. Shown that way, a page of cards parses and applies one stylesheet per
card. Here the two are kept apart: a side is built without its sheet, which is
recorded by notetype id so that the page holds it once for all of its cards.

A side is wrapped in an element that names its notetype. The page confines
each sheet to the sides that name it (setCardSheets, web/js/42_card_sheets.js),
so a notetype styles its own cards and nothing else on the page.
"""
from __future__ import annotations

from .sanitize import sanitize_card_html

CardSheets = dict[int, str]  # notetype id → that notetype's CSS


def card_question_html(card, sheets: CardSheets) -> str:
    """The card's question side; its notetype's sheet is added to *sheets*."""
    return _side_html(card, card.render_output().question_text, sheets)


def card_answer_html(card, sheets: CardSheets) -> str:
    """The card's answer side; its notetype's sheet is added to *sheets*."""
    return _side_html(card, card.render_output().answer_text, sheets)


def _side_html(card, text: str, sheets: CardSheets) -> str:
    mid = card.note().mid
    sheets[mid] = card.render_output().css
    return (
        f'<div class="card-side" data-notetype="{mid}">'
        f"{sanitize_card_html(text)}</div>"
    )
