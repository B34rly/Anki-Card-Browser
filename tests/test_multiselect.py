"""Multiselect bulk actions: bridge round trips and the live selection UI."""
from __future__ import annotations

from anki.cards import CardId

from conftest import addon_module, deck_node
from webview_harness import DomPage, spin

QUEUE_SUSPENDED = -1


def test_bulk_suspend_refreshes_each_unit(tray, fake_mw):
    col = fake_mw.col
    cids = col._test_cids
    tray._web.reset_log()

    tray._on_bridge_cmd(f"bulk:suspend:{cids['apple']},{cids['elder']}")

    assert col.get_card(cids["apple"]).queue == QUEUE_SUSPENDED
    assert col.get_card(cids["elder"]).queue == QUEUE_SUSPENDED
    assert tray._web.evals_matching("clearSelection()")
    replaced = "".join(tray._web.evals_matching("replaceCard("))
    assert f"replaceCard({cids['apple']}" in replaced
    assert f"replaceCard({cids['elder']}" in replaced


def test_bulk_delete_removes_units(tray, fake_mw):
    col = fake_mw.col
    cids = col._test_cids
    monkey_target = addon_module("tray.actions")
    orig = monkey_target.confirm_delete
    monkey_target.confirm_delete = lambda parent, count: True
    try:
        tray._web.reset_log()
        tray._on_bridge_cmd(f"bulk:delete:{cids['apple']},{cids['cherry']}")
    finally:
        monkey_target.confirm_delete = orig

    remaining = set(col.decks.cids(deck_node(col, "Parent").deck_id, children=True))
    assert cids["apple"] not in remaining
    assert cids["cherry"] not in remaining
    evals = "".join(tray._web.evals)
    assert f"removeCard({cids['apple']})" in evals
    assert f"removeCard({cids['cherry']})" in evals
    assert "clearSelection()" in evals


def test_bulk_change_deck_moves_selection(tray, fake_mw, monkeypatch):
    col = fake_mw.col
    cids = col._test_cids
    beta_did = col.decks.id_for_name("Parent::Beta")
    monkeypatch.setattr(
        addon_module("tray.actions"), "prompt_change_deck",
        lambda parent, c, ids: beta_did,
    )

    tray._on_bridge_cmd(f"bulk:change_deck:{cids['cherry']},{cids['date']}")

    assert col.get_card(cids["cherry"]).did == beta_did
    assert col.get_card(cids["date"]).did == beta_did


def test_bulk_expands_note_group_leads(tray, fake_mw):
    """In notes mode a selected group lead stands in for all its cards."""
    col = fake_mw.col
    nt = col.models.by_name("Basic (and reversed card)")
    note = col.new_note(nt)
    note["Front"] = "pair front"
    note["Back"] = "pair back"
    col.add_note(note, col.decks.id("Parent::Beta"))

    tray.display_mode = "notes"
    tray.set_deck_tree(deck_node(col, "Parent"), "Parent")
    lead = note.card_ids()[0]
    assert lead in tray._builder.note_groups

    tray._on_bridge_cmd(f"bulk:suspend:{lead}")
    for cid in note.card_ids():
        assert col.get_card(cid).queue == QUEUE_SUSPENDED


def test_dom_select_all_and_body_padding_class(qapp, tray, fake_mw):
    """Ctrl+A selects every rendered unit and the body gets the padding
    class so the bar can't cover the last row."""
    tray.set_filters(search_text="a")  # matches every sample card
    page = DomPage(tray._web.page_html, connected=True)
    try:
        page.wait_loaded()
        page.run_js("setEditMode(true); true")
        page.run_js(
            "document.dispatchEvent(new KeyboardEvent('keydown',"
            " {key: 'a', ctrlKey: true, bubbles: true, cancelable: true})); true"
        )
        units = page.run_js("_detailUnits().length")
        assert units > 0
        assert page.run_js("_selected.size") == units
        assert page.run_js("document.body.classList.contains('selection-open')")
        page.run_js("clearSelection(); true")
        assert not page.run_js("document.body.classList.contains('selection-open')")
    finally:
        page.close()


def test_dom_selection_bar_fits_a_narrow_window(qapp, tray, fake_mw):
    """Regression: the bar was one unbreakable row, centred, so a window
    narrower than its buttons cut off both ends: the count and the first
    buttons on the left, Delete and the close button on the right."""
    page = DomPage(tray._web.page_html, connected=True, width=640, height=600)
    try:
        page.wait_loaded()
        page.run_js("setEditMode(true); true")
        page.run_js("toggleSelect(_detailUnits()[0]); true")
        spin(400)  # the bar slides in
        left, right, top, width, height, padding = page.run_js(
            "(function() {"
            " var r = document.getElementById('selection-bar').getBoundingClientRect();"
            " return [r.left, r.right, r.top, window.innerWidth, window.innerHeight,"
            "   parseFloat(getComputedStyle(document.body).paddingBottom)];"
            "})()"
        )
        assert left >= 0 and right <= width
        # The page keeps as much room under its last row as the bar covers.
        assert padding >= height - top
    finally:
        page.close()


def test_dom_select_all_skips_collapsed_sections(qapp, tray, fake_mw):
    """Ctrl+A selects only what the user can see: units inside a collapsed
    section stay unselected."""
    col = fake_mw.col
    alpha_did = col.decks.id_for_name("Parent::Alpha")
    page = DomPage(tray._web.page_html, connected=True)
    try:
        page.wait_loaded()
        page.run_js("setEditMode(true); true")
        page.run_js(f"toggleSection({alpha_did}); true")
        total = page.run_js("_detailUnits().length")
        hidden = page.run_js(
            "_detailUnits().filter(function(el) {"
            " return el.closest('.deck-body.collapsed') !== null; }).length"
        )
        assert total > 0 and 0 < hidden < total  # Alpha holds cherry + date
        page.run_js(
            "document.dispatchEvent(new KeyboardEvent('keydown',"
            " {key: 'a', ctrlKey: true, bubbles: true, cancelable: true})); true"
        )
        assert page.run_js("_selected.size") == total - hidden
        for key in ("cherry", "date"):
            assert not page.run_js(
                f"_selected.has('{col._test_cids[key]}')"
            )
        # Expanding the section and selecting again picks the rest up
        # (expanded directly — toggleSection only drops .collapsed on
        # transitionend, which is timing-dependent offscreen).
        page.run_js(
            f"var b = document.getElementById('body-{alpha_did}');"
            "b.classList.remove('collapsed'); b.style.height = 'auto'; true"
        )
        page.run_js("selectAll(); true")
        assert page.run_js("_selected.size") == total
    finally:
        page.close()


def test_dom_tag_pill_click_requests_filter(qapp, tray, fake_mw):
    """Clicking a tag pill sends filter_tag (and doesn't open the card)."""
    cids = fake_mw.col._test_cids
    tray.set_filters(search_text="banana")  # banana has tag "baking"
    page = DomPage(tray._web.page_html, connected=True)
    try:
        page.wait_loaded()
        page.drain_pycmds()
        assert page.run_js(
            f"document.querySelector('[data-cid=\"{cids['banana']}\"]"
            " .card-tag') !== null"
        )
        page.run_js(
            f"document.querySelector('[data-cid=\"{cids['banana']}\"]"
            " .card-tag').click(); true"
        )
        cmds = page.drain_pycmds()
        assert "filter_tag:baking" in cmds
        assert not any(c.startswith("card_detail:") for c in cmds)
    finally:
        page.close()


def test_dom_ctrl_click_selects_and_bulk_sends(qapp, tray, fake_mw):
    """Real DOM: Ctrl-click selects two cards, the bar opens, Suspend sends
    one bulk command, Escape clears."""
    cids = fake_mw.col._test_cids
    tray.set_filters(search_text="a")  # eager render: apple/banana/date match
    page = DomPage(tray._web.page_html, connected=True)
    try:
        page.wait_loaded()
        page.run_js("setEditMode(true); true")
        for key in ("apple", "banana"):
            page.run_js(
                f"document.querySelector('[data-cid=\"{cids[key]}\"]')"
                ".dispatchEvent(new MouseEvent('click', "
                "{bubbles: true, cancelable: true, ctrlKey: true})); true"
            )
        assert page.run_js("document.querySelectorAll('.selected').length") == 2
        assert page.run_js(
            "document.getElementById('selection-bar').classList.contains('open')"
        )
        assert page.run_js(
            "document.getElementById('selection-count').textContent"
        ) == "2 selected"
        page.screenshot("/tmp/card_browser_multiselect.png")

        page.drain_pycmds()
        page.run_js(
            "document.querySelector('#selection-bar .sel-btn').click(); true"
        )
        cmds = page.drain_pycmds()
        bulk = [c for c in cmds if c.startswith("bulk:suspend:")]
        assert len(bulk) == 1
        sent = set(bulk[0].split(":", 2)[2].split(","))
        assert sent == {str(cids["apple"]), str(cids["banana"])}

        page.run_js(
            "document.dispatchEvent(new KeyboardEvent('keydown', "
            "{key: 'Escape', bubbles: true})); true"
        )
        assert page.run_js("document.querySelectorAll('.selected').length") == 0
    finally:
        page.close()


# ── Invert selection / select notes ──


def _selected_ids(page) -> set[int]:
    return {int(i) for i in page.run_js("Array.from(_selected)")}


def _marked_ids(page) -> set[int]:
    """The units whose nodes show as selected."""
    return {int(i) for i in page.run_js(
        "Array.from(document.querySelectorAll('.selected')).map(_selId)"
    )}


def test_dom_invert_selection_over_unfilled_units(qapp, tray, fake_mw):
    """Ctrl+Alt+S (Anki's shortcut) and the bar's button swap selected and
    unselected among the visible units. No card has been filled here: the
    page's unit ids are enough."""
    cids = fake_mw.col._test_cids
    everything = set(cids.values())
    page = DomPage(tray._web.page_html, connected=True)
    try:
        page.wait_loaded()
        assert page.run_js("document.querySelectorAll('[data-cid]').length") == 0
        page.run_js("setEditMode(true); true")
        page.run_js(
            f"toggleSelect(document.querySelector('[data-lazy=\"{cids['apple']}\"]')); true"
        )
        page.run_js(
            "document.dispatchEvent(new KeyboardEvent('keydown', {key: 's',"
            " ctrlKey: true, altKey: true, bubbles: true, cancelable: true})); true"
        )
        rest = everything - {cids["apple"]}
        assert _selected_ids(page) == rest
        assert _marked_ids(page) == rest
        assert page.run_js(
            "document.getElementById('selection-count').textContent"
        ) == "4 selected"

        page.run_js(
            "document.querySelector("
            "'#selection-bar button[onclick*=\"invertSelection\"]').click(); true"
        )
        assert _selected_ids(page) == {cids["apple"]}
        assert _marked_ids(page) == {cids["apple"]}
    finally:
        page.close()


def test_dom_invert_selection_leaves_collapsed_sections_out(qapp, tray, fake_mw):
    """Like select-all, inverting reaches only what the user can see."""
    col = fake_mw.col
    cids = col._test_cids
    alpha_did = col.decks.id_for_name("Parent::Alpha")
    page = DomPage(tray._web.page_html, connected=True)
    try:
        page.wait_loaded()
        page.run_js("setEditMode(true); true")
        page.run_js(
            f"document.querySelector('.deck-section[data-deck-id=\"{alpha_did}\"]"
            " .deck-body').classList.add('collapsed'); true"
        )
        page.run_js("invertSelection(); true")
        assert _selected_ids(page) == {cids["apple"], cids["banana"], cids["elder"]}
    finally:
        page.close()


def test_dom_select_notes_adds_the_sibling_cards_on_the_page(
    qapp, tray, fake_mw, monkeypatch,
):
    """"Select notes" extends the selection to every card of the selected
    cards' notes that the page shows; a sibling outside the page is not
    counted."""
    col = fake_mw.col
    cids = col._test_cids
    reversed_nt = col.models.by_name("Basic (and reversed card)")

    def two_card_note(front: str) -> list[int]:
        note = col.new_note(reversed_nt)
        note["Front"], note["Back"] = front, "back"
        col.add_note(note, col.decks.id("Parent"))
        return list(note.card_ids())

    fig, fig_reversed = two_card_note("fig tart")
    grape, grape_elsewhere = two_card_note("grape jelly")
    col.set_deck([CardId(grape_elsewhere)], col.decks.id("Elsewhere"))
    tray.set_deck_tree(deck_node(col, "Parent"), "Parent")

    page = DomPage(tray._web.page_html, connected=True)
    try:
        page.wait_loaded()
        page.run_js("setEditMode(true); true")
        for cid in (fig, grape):
            page.run_js(
                f"toggleSelect(document.querySelector('[data-lazy=\"{cid}\"]')); true"
            )
        page.drain_pycmds()  # lazy-load requests: the units stay unfilled
        page.run_js(
            "document.querySelector("
            "'#selection-bar button[onclick*=\"selectNotes\"]').click(); true"
        )
        for cmd in page.drain_pycmds():
            if cmd.startswith("select_notes:"):
                tray._on_bridge_cmd(cmd)
        for js in tray._web.evals_matching("selectUnits("):
            page.run_js(js + "; true")

        assert _selected_ids(page) == {fig, fig_reversed, grape}
        assert _marked_ids(page) == {fig, fig_reversed, grape}
        assert cids["apple"] not in _selected_ids(page)
    finally:
        page.close()
