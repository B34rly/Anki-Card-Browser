"""Card-HTML sanitizer: strips executable vectors, keeps visual markup.

The grid renders many notes' content into a page that hosts the pycmd
bridge, so a crafted note's event handlers must not survive to fire it.
"""
from __future__ import annotations

from conftest import addon_module

sanitize = addon_module("rendering.sanitize").sanitize_card_html


def test_strips_event_handler_attributes():
    out = sanitize('<img src="x" onerror="pycmd(\'delete_deck:1\')">')
    assert "onerror" not in out
    assert "pycmd" not in out
    assert 'src="x"' in out  # the image itself is kept


def test_strips_script_iframe_object_embed():
    for tag in ("script", "iframe", "object", "embed"):
        out = sanitize(f"before<{tag}>evil</{tag}>after")
        assert f"<{tag}" not in out.lower()
        assert "before" in out and "after" in out


def test_strips_unbalanced_script_tag():
    assert "<script" not in sanitize('<script src="e.js">').lower()


def test_neutralises_javascript_urls():
    out = sanitize('<a href="javascript:pycmd(\'x\')">t</a>')
    assert "javascript:" not in out.lower()


def test_neutralises_obfuscated_javascript_urls():
    # Browsers entity-decode attribute values and ignore control chars /
    # whitespace inside the scheme — the literal spelling isn't enough.
    for href in (
        "&#106;avascript:pycmd('x')",   # entity-encoded 'j'
        "java\tscript:pycmd('x')",       # tab inside the scheme
        "\njavascript:pycmd('x')",       # leading whitespace
        "JaVaScRiPt:pycmd('x')",         # case games
    ):
        out = sanitize(f'<a href="{href}">t</a>')
        assert "pycmd" not in out, href
    # formaction submits a form to an arbitrary URL — same treatment.
    out = sanitize('<button formaction="javascript:pycmd(\'x\')">go</button>')
    assert "pycmd" not in out


def test_keeps_ordinary_urls_intact():
    html = '<a href="https://example.com/a?b=1">link</a> <img src="pic.jpg">'
    assert sanitize(html) == html


def test_keeps_ordinary_markup_and_styling():
    html = ('<div class="x" style="color:red"><b>bold</b> '
            '<img src="paste-123.jpg"> <span>tag</span></div>')
    assert sanitize(html) == html


def test_handles_plain_text_and_empty():
    assert sanitize("just words") == "just words"
    assert sanitize("") == ""


def test_strips_event_handlers_without_a_whitespace_separator():
    # Browsers start a new attribute after a closing quote or a "/" too.
    out = sanitize('<img src="x"onerror=pycmd(1)>')
    assert "onerror" not in out
    assert 'src="x"' in out
    assert "onload" not in sanitize("<svg/onload=pycmd(1)></svg>")


def test_unterminated_tag_cannot_swallow_the_markup_after_it():
    # The caller concatenates more HTML after the card's, whose next ">"
    # would otherwise complete this tag with its handler intact.
    out = sanitize("<b>x</b><img src=x data-a=pycmd(1)")
    assert "<img" not in out
    assert "<b>x</b>" in out


def test_does_not_touch_text_that_looks_like_a_handler():
    for html in ("<p>one online lesson</p>", "<p>which one = 1?</p>"):
        assert sanitize(html) == html


def test_keeps_text_entities_and_style_rules():
    html = "<style>.a > .b { color: red }</style><b>a &lt; b &amp; c</b>"
    assert sanitize(html) == html


def test_rendered_card_content_is_sanitized(sample_col):
    """End to end: a note with an onerror handler renders without it."""
    frames = addon_module("rendering.frames")
    from anki.cards import CardId
    col = sample_col
    note = col._test_notes["apple"]
    note["Front"] = '<img src="x" onerror="pycmd(\'forget:1\')">malicious'
    col.update_note(note)
    cid = CardId(col._test_cids["apple"])
    html = frames.render_normal_card(col, cid, {})
    assert "onerror" not in html
    assert "malicious" in html  # visible text survives
