"""Level-3 tests: with a filter on, an action on a card updates the page where
the card stands. A card that still matches is replaced, one that no longer
matches leaves the page, and the other cards keep their nodes. The page is
rendered again only when a card has to appear or a section has to go.

The filter is the "new" chip over this tree (new cards marked *):

    Parent            apple*, banana, kiwi*
    ├── Alpha         cherry, date, lime*, melon*
    └── Beta          elderberry*
"""
from __future__ import annotations

import pytest

from conftest import add_basic_note, addon_module, deck_node
from webview_harness import DomPage, js_str

builder_mod = addon_module("tray.builder")


@pytest.fixture
def filtered(qapp, tray, fake_mw):
    col = fake_mw.col
    for name, deck, front in (
        ("kiwi", "Parent", "kiwi tart"),
        ("lime", "Parent::Alpha", "lime pie"),
        ("melon", "Parent::Alpha", "melon ice"),
    ):
        col._test_cids[name] = add_basic_note(col, deck, front, "x").card_ids()[0]
    # Last changed a minute ago: an op is then seen to change its own cards.
    col.db.execute("UPDATE cards SET mod = mod - 60")
    col.db.execute("UPDATE notes SET mod = mod - 60")
    tray.set_deck_tree(deck_node(col, "Parent"), "Parent")
    tray.set_filters(active_chips={"new"})
    return tray


@pytest.fixture
def page(filtered):
    page = _open(filtered)
    yield page
    page.close()


def _open(tray) -> DomPage:
    page = DomPage(tray._web.page_html)
    page.wait_loaded()
    page.run_js("setEditMode(true); true")
    page.pump_bridge(tray)
    return page


class Watch:
    """What must not change when a card is updated in place: the page, and
    the nodes of other cards."""

    def __init__(self, page, tray, others):
        self.page, self.tray = page, tray
        self.others = [str(c) for c in others]
        self.pages = len(tray._web.pages)
        page.run_js(
            f"window._kept = {self.others!r}.map(function(id) {{"
            " return unitEl(id); }); true"
        )

    def assert_updated_in_place(self):
        assert len(self.tray._web.pages) == self.pages  # no page render
        assert self.page.run_js(
            f"{self.others!r}.every(function(id, i) {{"
            " return window._kept[i] !== null && window._kept[i] === unitEl(id); })"
        )


def _click_menu(page, tray, cid: int, call: str) -> None:
    """Click the button of card *cid*'s menu whose handler starts with *call*."""
    selector = f'#menu-{cid} button[onclick^="{call}"]'
    page.run_js(f"document.querySelector({js_str(selector)}).click(); true")
    page.pump_bridge(tray)


def _shown(page) -> set[int]:
    """The cards the page has a unit for."""
    return {int(cid) for cid in page.run_js("unitIds()")}


def _names(col, cids) -> set[str]:
    by_cid = {cid: name for name, cid in col._test_cids.items()}
    return {by_cid[cid] for cid in cids}


def test_the_filter_shows_the_new_cards(page, filtered, fake_mw):
    """What the tests below start from."""
    assert _names(fake_mw.col, _shown(page)) == {
        "apple", "kiwi", "lime", "melon", "elder"
    }
    assert filtered.title == "Parent  (5 / 8 cards)"


def test_a_card_that_stops_matching_leaves_the_page(page, filtered, fake_mw):
    col = fake_mw.col
    cids = col._test_cids
    watch = Watch(page, filtered, [cids[n] for n in ("kiwi", "lime", "melon", "elder")])

    _click_menu(page, filtered, cids["apple"], "cardAction(event,'suspend'")

    assert _names(col, _shown(page)) == {"kiwi", "lime", "melon", "elder"}
    assert page.run_js(f"unitEl({str(cids['apple'])!r})") is None
    assert filtered.title == "Parent  (4 / 8 cards)"
    assert not filtered.shows_card(cids["apple"])
    watch.assert_updated_in_place()


def test_a_card_that_still_matches_is_replaced_where_it_stands(
    page, filtered, fake_mw
):
    col = fake_mw.col
    cids = col._test_cids
    watch = Watch(page, filtered, [cids[n] for n in ("kiwi", "lime", "melon", "elder")])

    _click_menu(page, filtered, cids["apple"], "cardAction(event,'flag_3'")

    assert page.run_js(
        f"document.querySelector('#card-{cids['apple']} .card-flag').title"
    ) == "Flag 3"
    assert _names(col, _shown(page)) == {"apple", "kiwi", "lime", "melon", "elder"}
    assert filtered.title == "Parent  (5 / 8 cards)"
    watch.assert_updated_in_place()


def test_a_card_of_a_section_leaves_without_its_section_being_rebuilt(
    page, filtered, fake_mw
):
    col = fake_mw.col
    cids = col._test_cids
    watch = Watch(page, filtered, [cids[n] for n in ("apple", "kiwi", "melon", "elder")])

    _click_menu(page, filtered, cids["lime"], "cardAction(event,'suspend'")

    assert _names(col, _shown(page)) == {"apple", "kiwi", "melon", "elder"}
    watch.assert_updated_in_place()


def test_selected_cards_that_stop_matching_all_leave(page, filtered, fake_mw):
    col = fake_mw.col
    cids = col._test_cids
    watch = Watch(page, filtered, [cids[n] for n in ("kiwi", "melon", "elder")])

    page.run_js(f"selectUnits({[str(cids['apple']), str(cids['lime'])]!r}); true")
    page.run_js(
        "document.querySelector('#selection-bar button[onclick*=\"suspend\"]')"
        ".click(); true"
    )
    page.pump_bridge(filtered)

    assert _names(col, _shown(page)) == {"kiwi", "melon", "elder"}
    assert filtered.title == "Parent  (3 / 8 cards)"
    watch.assert_updated_in_place()


def test_under_a_search_a_card_leaves_and_another_is_replaced(
    qapp, filtered, fake_mw
):
    col = fake_mw.col
    cids = col._test_cids
    filtered.set_filters(search_text="-is:suspended")  # all but date
    page = _open(filtered)
    try:
        assert _names(col, _shown(page)) == set(cids) - {"date"}
        watch = Watch(page, filtered, [cids[n] for n in ("banana", "cherry", "elder")])

        _click_menu(page, filtered, cids["apple"], "cardAction(event,'suspend'")
        _click_menu(page, filtered, cids["kiwi"], "cardAction(event,'flag_3'")

        assert _names(col, _shown(page)) == set(cids) - {"date", "apple"}
        assert page.run_js(
            f"document.querySelector('#card-{cids['kiwi']} .card-flag').title"
        ) == "Flag 3"
        assert filtered.title == "Parent  (6 / 8 cards)"
        watch.assert_updated_in_place()
    finally:
        page.close()


def _page_now(page, tray, pages_before: int) -> DomPage:
    """The page the user is looking at: *page*, or the one rendered since."""
    if len(tray._web.pages) == pages_before:
        return page
    return _open(tray)


def test_a_section_that_loses_its_last_match_goes_from_the_page(
    page, filtered, fake_mw
):
    col = fake_mw.col
    beta = col.decks.id_for_name("Parent::Beta")
    pages = len(filtered._web.pages)

    _click_menu(page, filtered, col._test_cids["elder"], "cardAction(event,'suspend'")

    now = _page_now(page, filtered, pages)
    try:
        assert _names(col, _shown(now)) == {"apple", "kiwi", "lime", "melon"}
        assert now.run_js(
            f"document.querySelector('[data-deck-id=\"{beta}\"]')"
        ) is None
    finally:
        if now is not page:
            now.close()


@pytest.mark.parametrize("name", ["cherry", "banana"])
def test_a_card_that_starts_matching_appears(page, filtered, fake_mw, name):
    """cherry is in a section, banana in the root deck; neither is new, and
    so neither is on the page, until it is reset."""
    col = fake_mw.col
    cid = col._test_cids[name]
    pages = len(filtered._web.pages)

    filtered._on_bridge_cmd(f"forget:{cid}")
    page.pump_bridge(filtered)

    now = _page_now(page, filtered, pages)
    try:
        now.pump_bridge(filtered)
        assert _names(col, _shown(now)) == {
            "apple", "kiwi", "lime", "melon", "elder", name
        }
        assert filtered.title == "Parent  (6 / 8 cards)"
        assert filtered.shows_card(cid)
    finally:
        if now is not page:
            now.close()


def test_the_last_match_leaving_shows_the_empty_state(qapp, filtered, fake_mw):
    banana = fake_mw.col._test_cids["banana"]  # the one card that is due
    filtered.set_filters(active_chips={"due"})
    page = _open(filtered)
    try:
        assert _shown(page) == {banana}
        pages = len(filtered._web.pages)
        _click_menu(page, filtered, banana, "cardAction(event,'suspend'")
        now = _page_now(page, filtered, pages)
        try:
            assert _shown(now) == set()
            assert now.run_js("!!document.querySelector('.empty-state')")
        finally:
            if now is not page:
                now.close()
    finally:
        page.close()


def test_a_whole_group_that_stops_matching_leaves(qapp, filtered, fake_mw):
    col = fake_mw.col
    pair = col.new_note(col.models.by_name("Basic (and reversed card)"))
    pair["Front"], pair["Back"] = "pair front", "pair back"
    col.add_note(pair, col.decks.id("Parent"))
    lead, second = pair.card_ids()
    col.db.execute("UPDATE cards SET mod = mod - 60")
    col.db.execute("UPDATE notes SET mod = mod - 60")
    filtered.display_mode = "notes"
    filtered.refresh_tree()
    page = _open(filtered)
    try:
        assert lead in _shown(page)
        watch = Watch(page, filtered, [col._test_cids["kiwi"]])

        filtered._on_bridge_cmd(f"bulk:suspend:{lead}")
        page.pump_bridge(filtered)

        assert lead not in _shown(page)
        assert page.run_js(f"unitEl({str(lead)!r})") is None
        watch.assert_updated_in_place()
    finally:
        page.close()


def test_a_group_that_loses_one_card_to_the_filter_shows_the_rest(
    qapp, filtered, fake_mw
):
    col = fake_mw.col
    pair = col.new_note(col.models.by_name("Basic (and reversed card)"))
    pair["Front"], pair["Back"] = "pair front", "pair back"
    col.add_note(pair, col.decks.id("Parent"))
    lead, second = pair.card_ids()
    col.db.execute("UPDATE cards SET mod = mod - 60")
    col.db.execute("UPDATE notes SET mod = mod - 60")
    filtered.display_mode = "notes"
    filtered.refresh_tree()
    page = _open(filtered)
    pages = len(filtered._web.pages)
    try:
        filtered._on_bridge_cmd(f"suspend:{lead}")
        page.pump_bridge(filtered)
        now = _page_now(page, filtered, pages)
        try:
            shown = _shown(now)
            assert second in shown and lead not in shown
        finally:
            if now is not page:
                now.close()
    finally:
        page.close()


def test_on_a_tree_above_the_defer_limit_the_card_leaves_in_place(
    qapp, filtered, fake_mw, monkeypatch
):
    col = fake_mw.col
    cids = col._test_cids
    monkeypatch.setattr(builder_mod, "SECTION_DEFER_LIMIT", 3)
    monkeypatch.setattr(builder_mod, "EAGER_RENDER_LIMIT", 0)
    filtered.refresh_tree()
    assert filtered._deferred
    page = _open(filtered)
    try:
        watch = Watch(page, filtered, [cids["kiwi"]])

        _click_menu(page, filtered, cids["apple"], "cardAction(event,'suspend'")

        assert cids["apple"] not in _shown(page)
        assert cids["kiwi"] in _shown(page)
        assert filtered.title == "Parent  (4 / 8 cards)"
        watch.assert_updated_in_place()
    finally:
        page.close()
