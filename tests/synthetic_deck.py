"""Generates a large collection that costs about as much to show as a real one.

Modelled on a big shared medical deck: nearly every card in one deck, a cloze
notetype with a heavy template and stylesheet beside a rarely used basic one,
dozens of long hierarchical tags per note, and fields that run from one line
to several screens with images among them. Content is invented and depends
only on the card count and the seed; note and card ids are timestamps, as Anki
assigns them.
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path
from random import Random

from anki.collection import AddNoteRequest, Collection
from anki.consts import MODEL_CLOZE

DEFAULT_CARDS = 35_000
DECK = "Synthetic"
SUBDECK = "Synthetic::Instructions"
CLOZE_NOTETYPE = "Synthetic Cloze"
BASIC_NOTETYPE = "Synthetic Basic"

_BASIC_CARDS = 5  # the last of them is the subdeck's only card
_TAGS_PER_CARD = 1.5  # distinct tags in the collection, relative to its size
_IMAGE_SIZES = [(w, h) for w in (240, 480, 720, 960) for h in (120, 240, 360, 480)]
_ADD_BATCH = 200  # anki prints a stack trace for calls blocking over 200 ms


def generate_collection(
    path: Path, cards: int = DEFAULT_CARDS, seed: int = 17
) -> Collection:
    """Create a collection of exactly *cards* new cards at *path*; returns it open."""
    if cards <= _BASIC_CARDS:
        raise ValueError(f"need more than {_BASIC_CARDS} cards, got {cards}")
    rng = Random(seed)
    col = Collection(str(path))
    words = [_word(rng) for _ in range(3000)]
    tags = [_tag(rng, words, i) for i in range(int(cards * _TAGS_PER_CARD))]
    images = _write_images(col)
    cloze, basic = _add_cloze_notetype(col), _add_basic_notetype(col)
    deck, subdeck = col.decks.id(DECK), col.decks.id(SUBDECK)

    requests = []
    remaining = cards - _BASIC_CARDS
    while remaining:
        clozes = min(remaining, rng.choices((1, 2, 3), weights=(82, 15, 3))[0])
        remaining -= clozes
        note = col.new_note(cloze)
        note.fields = [
            _cloze_text(rng, words, clozes),
            _prose(rng, words, _length(rng, 80)) + _visible_image(rng, images),
            _prose(rng, words, _length(rng, 60)),
            _hidden_images(rng, images),
            _prose(rng, words, 8),
        ]
        note.tags = rng.sample(tags, min(len(tags), rng.randint(12, 36)))
        requests.append(AddNoteRequest(note, deck))
    for i in range(_BASIC_CARDS):
        note = col.new_note(basic)
        note.fields = [_prose(rng, words, 10), _prose(rng, words, 60)]
        note.tags = [tags[i]]
        requests.append(
            AddNoteRequest(note, subdeck if i == _BASIC_CARDS - 1 else deck)
        )
    for start in range(0, len(requests), _ADD_BATCH):
        col.add_notes(requests[start : start + _ADD_BATCH])
    return col


# ── Field content ──


def _word(rng: Random) -> str:
    return "".join(
        rng.choice("bcdfglmnprstv") + rng.choice("aeiou")
        for _ in range(rng.randint(1, 5))
    )


def _tag(rng: Random, words: list[str], index: int) -> str:
    """A unique tag with four levels below the root, around 70 characters."""
    levels = ["_".join(rng.sample(words, 2)) for _ in range(4)]
    return "::".join([f"#Source{index % 12:02}", *levels, str(index)])


def _length(rng: Random, typical: int) -> int:
    """Words in a field: spread widely around *typical*, with a long tail."""
    return max(1, int(typical * rng.lognormvariate(0, 0.8)))


def _prose(rng: Random, words: list[str], count: int) -> str:
    return " ".join(rng.choices(words, k=count))


def _cloze_text(rng: Random, words: list[str], clozes: int) -> str:
    """Prose with one deletion, and so one card, per cloze."""
    return " ".join(
        f"{_prose(rng, words, _length(rng, 20))} "
        f"{{{{c{n}::{_prose(rng, words, 2)}}}}}"
        for n in range(1, clozes + 1)
    )


def _visible_image(rng: Random, images: list[str]) -> str:
    """One note in four shows an image."""
    return _image_tag(rng.choice(images)) if rng.random() < 0.25 else ""


def _hidden_images(rng: Random, images: list[str]) -> str:
    """Up to eight images inside a closed hint panel, none for one note in ten.

    They take no space, but the page still waits for them to lay out again.
    """
    count = 0 if rng.random() < 0.1 else rng.randint(1, 8)
    return "".join(map(_image_tag, rng.choices(images, k=count)))


def _image_tag(name: str) -> str:
    return f'<img src="{name}">'


def _write_images(col: Collection) -> list[str]:
    """Plain grey PNGs in assorted shapes, stored in the media folder."""
    return [
        col.media.write_data(f"synthetic_{width}x{height}.png", _png(width, height))
        for width, height in _IMAGE_SIZES
    ]


def _png(width: int, height: int) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data)
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    greyscale_8bit = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    rows = (b"\x00" + b"\xb0" * width) * height
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", greyscale_8bit)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


# ── Notetypes ──


def _add_cloze_notetype(col: Collection):
    # Big shared notetypes carry a toolbar of hidden hint panels.
    hints = "".join(
        f'<div class="hint part-{i}"><button>Hint {i}</button>'
        f"<span><b>Panel</b> {i}</span></div>"
        for i in range(30)
    )
    back = (
        "{{cloze:Text}}<hr>"
        '<div class="part-0">{{Extra}}</div>'
        '<div class="part-1">{{Mechanism}}</div>'
        '<div class="hint part-2">{{Figures}}</div>'
        '<div class="part-3">{{References}}</div>'
    )
    return _add_notetype(
        col, CLOZE_NOTETYPE, ("Text", "Extra", "Mechanism", "Figures", "References"),
        "{{cloze:Text}}", back + hints, MODEL_CLOZE,
    )


def _add_basic_notetype(col: Collection):
    return _add_notetype(
        col, BASIC_NOTETYPE, ("Front", "Back"),
        "{{Front}}", "{{FrontSide}}<hr>{{Back}}",
    )


def _add_notetype(col, name: str, fields, front: str, back: str, kind: int | None = None):
    notetype = col.models.new(name)
    if kind is not None:
        notetype["type"] = kind
    for field in fields:
        col.models.add_field(notetype, col.models.new_field(field))
    template = col.models.new_template("Card")
    template["qfmt"], template["afmt"] = front, back
    col.models.add_template(notetype, template)
    notetype["css"] = _stylesheet()
    col.models.add(notetype)
    return col.models.by_name(name)


def _stylesheet() -> str:
    """About 17 KB of rules, as big shared notetypes have; every filled card
    embeds its notetype's sheet."""
    return ".hint { display: none; }\n" + "\n".join(
        f".card .part-{i}, .night_mode .card .part-{i} "
        f"{{ margin: 4px 0; padding: 2px; border-radius: 3px; line-height: 1.4; }}"
        for i in range(145)
    )
