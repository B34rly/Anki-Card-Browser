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


def test_keeps_ordinary_markup_and_styling():
    html = ('<div class="x" style="color:red"><b>bold</b> '
            '<img src="paste-123.jpg"> <span>tag</span></div>')
    assert sanitize(html) == html


def test_handles_plain_text_and_empty():
    assert sanitize("just words") == "just words"
    assert sanitize("") == ""


def test_does_not_touch_ordinary_on_prefixed_words():
    # "on" only strips when it's an attribute (space, on<letters>, =).
    assert sanitize("<p>one online lesson</p>") == "<p>one online lesson</p>"


def test_rendered_card_content_is_sanitized(sample_col):
    """End to end: a note with an onerror handler renders without it."""
    frames = addon_module("rendering.frames")
    from anki.cards import CardId
    col = sample_col
    note = col._test_notes["apple"]
    note["Front"] = '<img src="x" onerror="pycmd(\'forget:1\')">malicious'
    col.update_note(note)
    cid = CardId(col._test_cids["apple"])
    html = frames.render_normal_card(col, cid)
    assert "onerror" not in html
    assert "malicious" in html  # visible text survives
