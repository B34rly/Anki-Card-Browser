"""What the generated decks hold beyond tests/synthetic_deck.py, and what the
scenarios may therefore expect of them.

prepare_base.py adds these to a generated collection; it loads this file by
path, so nothing here imports from the driver package.
"""
from __future__ import annotations

CLOZE_NOTETYPE = "Synthetic Cloze"
BASIC_NOTETYPE = "Synthetic Basic"
DECK = "Synthetic"

# Each notetype colours its own cards the way notetypes do (.card is the page
# body in Anki's reviewer) and the rule under their answers, and both try to
# restyle the page around the cards: the page has to keep each sheet to its
# own cards.
CARD_COLOURS = {CLOZE_NOTETYPE: "rgb(170, 0, 0)", BASIC_NOTETYPE: "rgb(0, 0, 170)"}
HOSTILE_SPACING = "3px"
_SMOKE_CSS = """
.card {{ color: {colour}; }}
hr {{ border-top-color: {colour}; }}
body, button, .deck-header, .root-header, #toast, #selection-bar,
.card-top-bar, .card-tag {{ letter-spacing: {spacing}; }}
"""
SMOKE_TAG = "smoke::basic"
# Two notes with this Front, for Find Duplicates.
DUPLICATE_FRONT = "Smoke duplicate front"
# Part of the cache folder's name: raise it when the fixtures change.
VERSION = 2
_EXTRA_BASIC_NOTES = 40
_REVIEW_CARDS = 30


def add_smoke_fixtures(col) -> None:
    """Two notetypes that look different, enough notes of the second to share
    a page with the first, and some cards that have been studied."""
    for name, colour in CARD_COLOURS.items():
        notetype = col.models.by_name(name)
        notetype["css"] += _SMOKE_CSS.format(colour=colour, spacing=HOSTILE_SPACING)
        col.models.update_dict(notetype)
    basic = col.models.by_name(BASIC_NOTETYPE)
    deck = col.decks.id(DECK)
    for i in range(_EXTRA_BASIC_NOTES):
        note = col.new_note(basic)
        note.fields = [f"Smoke front {i}", f"Smoke back {i}"]
        note.tags = [SMOKE_TAG, f"smoke::group{i % 4}"]
        col.add_note(note, deck)
    for i in range(2):
        note = col.new_note(basic)
        note.fields = [DUPLICATE_FRONT, f"Smoke duplicate back {i}"]
        col.add_note(note, deck)
    cids = col.find_cards(f'"deck:{DECK}"')
    col.sched.set_due_date(cids[:_REVIEW_CARDS], "0-9")
