"""The lazily split tag tree (core/tag_tree.py) against Anki's own."""
from __future__ import annotations

from conftest import add_basic_note, addon_module

tag_tree = addon_module("core.tag_tree")


def _ours(nodes) -> list:
    return [(n.name, _ours(n.children())) for n in nodes]


def _ankis(node) -> list:
    return [(c.name, _ankis(c)) for c in node.children]


def test_fully_expanded_tree_equals_ankis(col):
    """Same nodes, nesting, spelling and order as col.tags.tree(), including
    parents that are no tag themselves and tags differing only in case."""
    add_basic_note(col, "D", "one", "", tags=[
        "Zeta", "alpha::B", "alpha::a::deep::er", "Alpha::c", "beta",
        "_under", "#hash", "a(b)", "über::x",
    ])
    add_basic_note(col, "D", "two", "", tags=["alpha", "beta::only::leaf"])

    ours = _ours(tag_tree.tag_roots(col))
    assert ours == _ankis(col.tags.tree())
    assert ("alpha", [("a", [("deep", [("er", [])])]), ("B", []), ("c", [])]) in ours


def test_node_knows_its_full_name_and_whether_it_has_children(col):
    add_basic_note(col, "D", "one", "", tags=["cooking::fruit::citrus", "plain"])
    cooking, plain = tag_tree.tag_roots(col)
    assert (cooking.has_children, plain.has_children) == (True, False)
    (fruit,) = cooking.children()
    (citrus,) = fruit.children()
    assert citrus.full_name == "cooking::fruit::citrus"
    assert citrus.children() == []


def test_a_filter_matches_within_one_part_of_a_tag_path(col):
    """Never across the separator, also for text with a colon in it."""
    add_basic_note(col, "Default", "f", "b", tags=["top::Mid:way::leaf"])
    (top,) = tag_tree.tag_roots(col)
    assert top.has_match_below("mid:w")  # case ignored; the needle is casefolded
    assert top.has_match_below("leaf")
    assert not top.has_match_below("top")  # its own name is not below it
    assert not top.has_match_below("way::leaf")
    assert not top.has_match_below("way:")
    (mid,) = top.children()
    assert mid.has_match_below("leaf") and not mid.has_match_below("mid")


def test_the_levels_of_a_filter_hold_the_matches_and_what_leads_to_them(col):
    for tag in ("fruit::citrus::lemon", "fruit::stone::plum", "veg::leek", "lemonade"):
        add_basic_note(col, "Default", tag, "b", tags=[tag])
    roots = tag_tree.matching_roots(col, "lemon")
    assert [n.full_name for n in roots] == ["fruit", "lemonade"]
    (fruit, _lemonade) = roots
    # Below a tag that does not match itself, only the way to the match.
    assert _ours(fruit.matching_children("lemon")) == [("citrus", [("lemon", [])])]
    # A tag that matches keeps everything below it.
    (citrus,) = tag_tree.matching_roots(col, "fru")[0].matching_children("citr")
    assert _ours([citrus]) == [("citrus", [("lemon", [])])]
    (whole,) = tag_tree.matching_roots(col, "fru")
    assert _ours(whole.children()) == [("citrus", [("lemon", [])]), ("stone", [("plum", [])])]
