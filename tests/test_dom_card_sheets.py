"""Level-3 DOM tests: a notetype's stylesheet reaches the page once and is
shared by every card of that notetype, and by nothing else, wherever card
content is shown.
"""
from __future__ import annotations

import pytest
from aqt.operations import CollectionOp

from conftest import addon_module, deck_node, install_fake_mw, make_tray
from webview_harness import DomPage

RED = "rgb(255, 0, 0)"
BLUE = "rgb(0, 0, 255)"
GREEN = "rgb(0, 128, 0)"
RED_RULE = f".hue-red {{ color: {RED}; }}"
BLUE_RULE = f".hue-blue {{ color: {BLUE}; }}"


def add_notetype(col, name: str, css: str, cls: str, reversed_too: bool = False):
    """A notetype whose sides wrap the Front field in a span of class *cls*."""
    models = col.models
    notetype = models.new(name)
    models.add_field(notetype, models.new_field("Front"))
    for n in range(2 if reversed_too else 1):
        template = models.new_template(f"Card {n + 1}")
        template["qfmt"] = f'<span class="{cls}">{{{{Front}}}} front{n + 1}</span>'
        template["afmt"] = f'<span class="{cls}">{{{{Front}}}} back{n + 1}</span>'
        models.add_template(notetype, template)
    notetype["css"] = css
    models.add(notetype)
    return models.by_name(name)


def add_note(col, notetype, front: str, deck: str = "Styled"):
    note = col.new_note(notetype)
    note["Front"] = front
    col.add_note(note, col.decks.id(deck))
    return note


@pytest.fixture
def styled_col(col, monkeypatch):
    """Deck "Styled": four cards of a red notetype, then three of a blue one."""
    red = add_notetype(col, "Red", RED_RULE, "hue-red")
    blue = add_notetype(col, "Blue", BLUE_RULE, "hue-blue")
    col._red = [add_note(col, red, f"red {i}") for i in range(4)]
    col._blue = [add_note(col, blue, f"blue {i}") for i in range(3)]
    install_fake_mw(col, monkeypatch)
    return col


@pytest.fixture
def styled_tray(qapp, styled_col, fake_webview_cls, monkeypatch):
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.set_deck_tree(deck_node(styled_col, "Styled"), "Styled")
    yield tray
    tray.cleanup()


def record_evals(tray, monkeypatch) -> list[str]:
    """Every eval the tray sends from now on (pump_bridge clears its own log)."""
    sent: list[str] = []
    forward = tray._web.eval

    def eval_(js):
        sent.append(js)
        forward(js)

    monkeypatch.setattr(tray._web, "eval", eval_)
    return sent


def replay_evals(page, tray) -> None:
    for js in tray._web.evals:
        page.run_js(js + "; true")
    tray._web.evals.clear()


def colors(page, selector: str) -> list[str]:
    return page.run_js(
        f"Array.from(document.querySelectorAll({selector!r}))"
        ".map(function(el) { return getComputedStyle(el).color; })"
    )


def sheets_containing(page, text: str) -> int:
    """How many <style> elements on the page hold *text*."""
    return page.run_js(
        "Array.from(document.querySelectorAll('style'))"
        f".filter(function(s) {{ return s.textContent.indexOf({text!r}) >= 0; }})"
        ".length"
    )


def test_lazy_filled_cards_share_one_stylesheet_per_notetype(
    qapp, styled_tray, monkeypatch
):
    sent = record_evals(styled_tray, monkeypatch)
    page = DomPage(styled_tray._web.page_html)
    try:
        page.wait_loaded()
        page.pump_bridge(styled_tray)
        assert colors(page, ".card-content .hue-red") == [RED] * 4
        assert colors(page, ".card-content .hue-blue") == [BLUE] * 3
        assert sheets_containing(page, RED_RULE) == 1
        assert sheets_containing(page, BLUE_RULE) == 1
        assert page.run_js(
            "document.querySelectorAll('.card-frame style').length"
        ) == 0
    finally:
        page.close()

    fills = [js for js in sent if js.startswith("fillCards(")]
    assert sum(js.count("data-cid=") for js in fills) == 7
    assert not any(".hue-red {" in js or ".hue-blue {" in js for js in fills)
    # Each sheet crossed the bridge once, for all the cards that use it.
    assert sum(js.count(".hue-red {") for js in sent) == 1
    assert sum(js.count(".hue-blue {") for js in sent) == 1


def test_eagerly_rendered_page_holds_each_stylesheet_once(qapp, styled_tray):
    styled_tray.set_filters(search_text="red")  # four hits: rendered up front
    html = styled_tray._web.page_html
    assert html.count(".hue-red {") == 1
    assert ".hue-blue {" not in html  # no blue card is shown
    page = DomPage(html, connected=False)
    try:
        page.wait_loaded()
        assert colors(page, ".card-content .hue-red") == [RED] * 4
    finally:
        page.close()


def test_detail_overlay_is_styled_before_any_card_is_filled(
    qapp, styled_tray, styled_col
):
    cid = styled_col._red[0].card_ids()[0]
    page = DomPage(styled_tray._web.page_html)
    try:
        page.wait_loaded()
        page.drain_pycmds()  # leave the grid unfilled
        styled_tray._on_bridge_cmd(f"card_detail:{cid}")
        replay_evals(page, styled_tray)
        assert colors(page, "#overlay .detail-q .hue-red") == [RED]
        assert colors(page, "#overlay .detail-a .hue-red") == [RED]
        assert sheets_containing(page, RED_RULE) == 1
        assert page.run_js("document.querySelectorAll('#overlay style').length") == 0
    finally:
        page.close()


def test_card_replaced_in_place_brings_its_stylesheet(
    qapp, styled_tray, styled_col
):
    cid = styled_col._blue[0].card_ids()[0]
    page = DomPage(styled_tray._web.page_html)
    try:
        page.wait_loaded()
        page.drain_pycmds()  # leave the grid unfilled
        # Suspending stamps the card's mod time, which is how the tray finds
        # the one card to replace. Flagging does not: the tray then renders
        # the page again unless the card was also created that same second.
        styled_tray._on_bridge_cmd(f"suspend:{cid}")
        replay_evals(page, styled_tray)
        assert colors(page, f'[data-cid="{cid}"] .hue-blue') == [BLUE]
        assert sheets_containing(page, BLUE_RULE) == 1
    finally:
        page.close()


def test_section_rebuilt_in_place_brings_its_stylesheets(
    qapp, styled_col, fake_webview_cls, monkeypatch
):
    blue = styled_col.models.by_name("Blue")
    add_note(styled_col, blue, "blue in sub", deck="Styled::Sub")
    sub = styled_col.decks.id("Styled::Sub")
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.set_deck_tree(deck_node(styled_col, "Styled"), "Styled")
    page = DomPage(tray._web.page_html)
    try:
        page.wait_loaded()
        page.drain_pycmds()  # leave the grid unfilled
        tray.refresh_section(sub)  # a small section is rebuilt with its cards
        replay_evals(page, tray)
        assert colors(page, f'[data-deck-id="{sub}"] .hue-blue') == [BLUE]
    finally:
        page.close()
        tray.cleanup()


@pytest.fixture
def pair_tray(qapp, col, fake_webview_cls, monkeypatch):
    """Notes mode over one note with two cards. Its group frame shows fields
    only, so nothing on the page needs the notetype's stylesheet yet."""
    pair = add_notetype(col, "Pair", RED_RULE, "hue-red", reversed_too=True)
    col._pair_cids = add_note(col, pair, "both ways").card_ids()
    install_fake_mw(col, monkeypatch)
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.display_mode = "notes"
    tray.set_deck_tree(deck_node(col, "Styled"), "Styled")
    yield tray
    tray.cleanup()


def test_expanded_note_group_cards_are_styled(qapp, pair_tray, col):
    lead, second = col._pair_cids
    page = DomPage(pair_tray._web.page_html)
    try:
        page.wait_loaded()
        page.pump_bridge(pair_tray)
        assert sheets_containing(page, RED_RULE) == 0
        pair_tray._on_bridge_cmd(f"lazy_load_note_cards:{lead},{second}")
        replay_evals(page, pair_tray)
        assert colors(page, f"#note-cards-{lead} .hue-red") == [RED] * 2
        assert sheets_containing(page, RED_RULE) == 1
    finally:
        page.close()


def test_note_detail_card_preview_is_styled(qapp, pair_tray, col):
    lead, second = col._pair_cids
    page = DomPage(pair_tray._web.page_html)
    try:
        page.wait_loaded()
        page.pump_bridge(pair_tray)
        pair_tray._on_bridge_cmd(f"note_detail:{lead}")
        pair_tray._on_bridge_cmd(f"preview_card:{second}")
        replay_evals(page, pair_tray)
        assert colors(page, "#overlay-card-preview .hue-red") == [RED]
    finally:
        page.close()


def test_page_rendered_again_is_sent_its_stylesheets_again(qapp, styled_tray):
    """What the tray remembers of one page must not be taken for the next."""
    for _ in range(2):
        styled_tray.refresh_tree()
        page = DomPage(styled_tray._web.page_html)
        try:
            page.wait_loaded()
            page.pump_bridge(styled_tray)
            assert colors(page, ".card-content .hue-red") == [RED] * 4
        finally:
            page.close()


def test_editing_notetype_css_restyles_the_cards(
    qapp, styled_col, fake_webview_cls, monkeypatch
):
    """A notetype edit is an op the viewer answers by rendering the page
    again; the new page must hold the new sheet, not the one sent before."""
    monkeypatch.setattr(addon_module("tray.tray"), "TrayWebView", fake_webview_cls)
    widget = addon_module("viewer.widget").CardBrowserWidget()
    monkeypatch.setattr(widget, "isVisible", lambda: True)
    monkeypatch.setattr(widget.tray, "isVisible", lambda: True)
    widget._populate_combo()  # normally deferred via QTimer.singleShot
    tray = widget.tray
    try:
        page = DomPage(tray._web.page_html)
        try:
            page.wait_loaded()
            page.pump_bridge(tray)
            assert colors(page, ".card-content .hue-red") == [RED] * 4
        finally:
            page.close()

        def edit_css(col):
            notetype = col.models.by_name("Red")
            notetype["css"] = f".hue-red {{ color: {GREEN}; }}"
            return col.models.update_dict(notetype)

        CollectionOp(widget, edit_css).run_in_background()

        page = DomPage(tray._web.page_html)
        try:
            page.wait_loaded()
            page.pump_bridge(tray)
            assert colors(page, ".card-content .hue-red") == [GREEN] * 4
            assert sheets_containing(page, RED_RULE) == 0
        finally:
            page.close()
    finally:
        widget.cleanup()


def test_changed_stylesheet_replaces_the_one_on_the_page(
    qapp, styled_tray, styled_col
):
    """A sheet that changed without a page render (no op announced it) is
    swapped when the next card of its notetype is pushed, restyling the
    cards already shown."""
    cid = styled_col._red[0].card_ids()[0]
    page = DomPage(styled_tray._web.page_html)
    try:
        page.wait_loaded()
        page.pump_bridge(styled_tray)
        assert colors(page, ".card-content .hue-red") == [RED] * 4

        notetype = styled_col.models.by_name("Red")
        notetype["css"] = f".hue-red {{ color: {GREEN}; }}"
        styled_col.models.update_dict(notetype)
        # Suspended, not flagged: see the in-place replace test above.
        styled_tray._on_bridge_cmd(f"suspend:{cid}")
        replay_evals(page, styled_tray)
        assert colors(page, ".card-content .hue-red") == [GREEN] * 4
        assert sheets_containing(page, RED_RULE) == 0
    finally:
        page.close()


def test_clashing_notetypes_each_keep_their_own_look(
    qapp, col, fake_webview_cls, monkeypatch
):
    """Two notetypes that style one selector differently each keep their own
    colour, whichever of them had its cards filled first."""
    older = add_notetype(col, "Older", f".hue {{ color: {RED}; }}", "hue")
    newer = add_notetype(col, "Newer", f".hue {{ color: {BLUE}; }}", "hue")
    for i in range(3):
        add_note(col, older, f"older {i}")
        add_note(col, newer, f"newer {i}")
    install_fake_mw(col, monkeypatch)
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.set_deck_tree(deck_node(col, "Styled"), "Styled")
    seen = []
    try:
        for reverse in (False, True):
            tray.set_filters(sort_key="created", sort_reverse=reverse)
            page = DomPage(tray._web.page_html)
            try:
                page.wait_loaded()
                page.pump_bridge(tray)
                seen.append(page.run_js(
                    "Array.from(document.querySelectorAll('.card-content .hue'))"
                    ".map(function(el) {"
                    " return [el.textContent.split(' ')[0], getComputedStyle(el).color];"
                    "})"
                ))
            finally:
                page.close()
    finally:
        tray.cleanup()
    forward, backward = seen
    assert forward == list(reversed(backward))  # the fill order did flip
    assert sorted(forward) == [["newer", BLUE]] * 3 + [["older", RED]] * 3


def test_hostile_notetype_css_cannot_leave_its_style_element(
    qapp, col, fake_webview_cls, monkeypatch
):
    """The sheet is data in the page's script on an eager render and set as
    text on a fill; neither may let it close a style element and add markup."""
    hostile = add_notetype(
        col, "Hostile",
        RED_RULE + "</style><img src=x onerror=\"window._pwned = 1\"><style>",
        "hue-red",
    )
    add_note(col, hostile, "payload")
    install_fake_mw(col, monkeypatch)
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.set_deck_tree(deck_node(col, "Styled"), "Styled")
    lazy_html = tray._web.page_html
    tray.set_filters(search_text="payload")
    eager_html = tray._web.page_html
    try:
        for html, fill in ((eager_html, False), (lazy_html, True)):
            page = DomPage(html)
            try:
                page.wait_loaded()
                if fill:
                    tray.set_filters()
                    tray._web.evals.clear()
                    page.pump_bridge(tray)
                assert colors(page, ".card-content .hue-red") == [RED]
                assert page.run_js("document.querySelectorAll('img').length") == 0
                assert page.run_js("typeof window._pwned") == "undefined"
            finally:
                page.close()
    finally:
        tray.cleanup()


# ── Scoping: a notetype's sheet styles its own card sides and nothing else ──

# Rules a real notetype may carry that also match the tray's own elements.
CHROME_RULES = (
    "* { letter-spacing: 9px; }"
    f" body {{ background-color: {RED}; }}"
    " .card-top-bar, .deck-header, .card-state-badge, #selection-bar,"
    " #overlay-close, .detail-actions { display: none; }"
    f" .card-frame, #overlay-card {{ outline: 5px solid {RED}; }}"
    " img, svg, button { opacity: 0.25; }"
)
CHROME = (
    "body", ".deck-header", ".card-frame", ".card-top-bar",
    ".card-state-badge", ".card-menu-btn", ".card-menu-btn svg",
    ".card-content", "#selection-bar", "#overlay-card", "#overlay-close",
    ".detail-actions", ".detail-actions button",
)
LOOK_JS = (
    "(function(sels) { return sels.map(function(sel) {"
    " var s = getComputedStyle(document.querySelector(sel));"
    " return [sel, s.letterSpacing, s.backgroundColor, s.display,"
    "         s.outlineStyle, s.opacity]; }); })"
)


def chrome_look(col, css: str, fake_webview_cls, monkeypatch):
    """How the tray's own elements look around one card whose notetype has
    *css*, grid filled and detail overlay open; and the card text's spacing."""
    notetype = col.models.by_name("Chrome") or add_notetype(col, "Chrome", "", "hue")
    notetype["css"] = css
    col.models.update_dict(notetype)
    if not col.find_cards("note:Chrome"):
        # In a subdeck, so that the page has a deck header too.
        add_note(col, notetype, "text <img src='x.png'>", deck="Styled::Sub")
    cid = col.find_cards("note:Chrome")[0]
    install_fake_mw(col, monkeypatch)
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.set_deck_tree(deck_node(col, "Styled"), "Styled")
    page = DomPage(tray._web.page_html)
    try:
        page.wait_loaded()
        page.pump_bridge(tray)
        tray._on_bridge_cmd(f"card_detail:{cid}")
        replay_evals(page, tray)
        return page.run_js(f"{LOOK_JS}({list(CHROME)!r})"), page.run_js(
            "['.card-content .hue', '.detail-a .hue', '.card-content img']"
            ".map(function(sel) {"
            " var s = getComputedStyle(document.querySelector(sel));"
            " return s.opacity === '0.25' ? 'faint' : s.letterSpacing; })"
        )
    finally:
        page.close()
        tray.cleanup()


def test_notetype_rules_leave_the_trays_own_elements_alone(
    qapp, col, fake_webview_cls, monkeypatch
):
    plain_chrome, plain_content = chrome_look(col, "", fake_webview_cls, monkeypatch)
    chrome, content = chrome_look(col, CHROME_RULES, fake_webview_cls, monkeypatch)
    assert content == ["9px", "9px", "faint"]  # the sheet is at work
    assert plain_content == ["normal", "normal", "normal"]
    assert [row[0] for row in chrome] == list(CHROME)  # every one was found
    assert chrome == plain_chrome


PAGE_RULES = (
    f":root {{ --tone: {GREEN}; }}"
    " .hue { background-color: var(--tone); }"
    " body { font-style: italic; }"
    " html { text-transform: uppercase; }"
    f" .nightMode .hue {{ color: {BLUE}; }}"
    f" body.nightMode .hue {{ text-decoration-color: {RED}; }}"
)


def test_page_and_night_mode_rules_reach_the_card_but_not_the_page(
    qapp, col, fake_webview_cls, monkeypatch
):
    """Templates written for the reviewer style <html> and <body> and hang
    night mode on a <body> class. Here that styles the card, not the tray."""
    paged = add_notetype(col, "Paged", PAGE_RULES, "hue")
    add_note(col, paged, "text", deck="Styled::Sub")  # a page with a deck header
    install_fake_mw(col, monkeypatch)
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.set_deck_tree(deck_node(col, "Styled"), "Styled")
    page = DomPage(tray._web.page_html)
    try:
        page.wait_loaded()
        page.run_js("document.body.classList.add('nightMode'); true")  # as Anki does
        page.pump_bridge(tray)
        look = (
            "(function(sel) { var s = getComputedStyle(document.querySelector(sel));"
            " return [s.fontStyle, s.textTransform]; })"
        )
        hue = "getComputedStyle(document.querySelector('.card-content .hue'))"
        assert page.run_js(f"{look}('.card-content .hue')") == ["italic", "uppercase"]
        assert page.run_js(f"{hue}.backgroundColor") == GREEN
        assert page.run_js(f"{hue}.color") == BLUE
        assert page.run_js(f"{hue}.textDecorationColor") == RED
        for chrome in ("body", ".card-top-bar", ".deck-header"):
            assert page.run_js(f"{look}({chrome!r})") == ["normal", "none"]
    finally:
        page.close()
        tray.cleanup()


def test_detail_overlay_and_card_preview_keep_their_notetypes_look(
    qapp, pair_tray, col
):
    """The overlay shows a card of one notetype while the grid behind it has
    filled a card of another that styles the same selector."""
    lead, second = col._pair_cids
    newer = add_notetype(col, "Newer", f".hue-red {{ color: {BLUE}; }}", "hue-red")
    other = add_note(col, newer, "single").card_ids()[0]
    pair_tray.refresh_tree()
    page = DomPage(pair_tray._web.page_html)
    try:
        page.wait_loaded()
        page.pump_bridge(pair_tray)
        assert colors(page, f'[data-cid="{other}"] .hue-red') == [BLUE]
        pair_tray._on_bridge_cmd(f"note_detail:{lead}")
        pair_tray._on_bridge_cmd(f"preview_card:{second}")
        replay_evals(page, pair_tray)
        assert colors(page, "#overlay-card-preview .hue-red") == [RED]
        pair_tray._on_bridge_cmd(f"card_detail:{other}")
        replay_evals(page, pair_tray)
        assert colors(page, "#overlay .detail-q .hue-red") == [BLUE]
        assert colors(page, "#overlay .detail-a .hue-red") == [BLUE]
        pair_tray._on_bridge_cmd(f"card_detail:{second}")
        replay_evals(page, pair_tray)
        assert colors(page, "#overlay .detail-q .hue-red") == [RED]
        assert colors(page, "#overlay .detail-a .hue-red") == [RED]
    finally:
        page.close()


def test_sheet_wide_rules_survive_the_scoping(qapp, col, fake_webview_cls, monkeypatch):
    """@import must stay first to count, and fonts and animations are named
    for the whole page; the rest of the sheet still reaches the card."""
    css = (
        '@import url("_shared.css");'
        ' @font-face { font-family: DeckFace; src: local("serif"); }'
        " @keyframes pulse { from { opacity: 1; } to { opacity: 1; } }"
        " .hue { animation: pulse 9s infinite; }"
        f" @media (min-width: 1px) {{ .hue {{ color: {RED}; }} }}"
        f" .hue::before {{ content: 'x'; color: {BLUE}; }}"
    )
    add_note(col, add_notetype(col, "Wide", css, "hue"), "text")
    install_fake_mw(col, monkeypatch)
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.set_deck_tree(deck_node(col, "Styled"), "Styled")
    page = DomPage(tray._web.page_html)
    try:
        page.wait_loaded()
        page.pump_bridge(tray)
        assert page.run_js(
            "document.querySelector('#card-sheets style').sheet.cssRules[0].href"
        ) == "_shared.css"
        assert page.run_js(
            "Array.from(document.fonts).map(function(f) { return f.family; })"
        ) == ["DeckFace"]
        hue = "document.querySelector('.card-content .hue')"
        assert page.run_js(f"{hue}.getAnimations().length") == 1
        assert page.run_js(f"getComputedStyle({hue}).color") == RED
        assert page.run_js(f"getComputedStyle({hue}, '::before').color") == BLUE
    finally:
        page.close()
        tray.cleanup()


# Each tries to end whatever confines the sheet and style the page after it.
ESCAPES = (
    "} body, .card-top-bar { letter-spacing: 9px; }",
    "} } } body, .card-top-bar { letter-spacing: 9px; } @media all {",
    ".x { content: '}'; } } body, .card-top-bar { letter-spacing: 9px; }",
    "</script><script>window._pwned = 1;"
    " document.body.style.letterSpacing = '9px'</script>",
    "<!--<script>",
)


@pytest.mark.parametrize("escape", ESCAPES)
def test_hostile_notetype_css_cannot_style_outside_its_cards(
    qapp, col, fake_webview_cls, monkeypatch, escape
):
    """The sheet is data in the page's script on an eager render and an eval
    on a fill; in both the browser decides where each of its rules ends."""
    hostile = add_notetype(
        col, "Hostile", f"{RED_RULE} {escape} {BLUE_RULE}", "hue-red"
    )
    add_note(col, hostile, "payload")
    install_fake_mw(col, monkeypatch)
    tray = make_tray(fake_webview_cls, monkeypatch)
    tray.set_deck_tree(deck_node(col, "Styled"), "Styled")
    lazy_html = tray._web.page_html
    tray.set_filters(search_text="payload")
    eager_html = tray._web.page_html
    try:
        for html, fill in ((eager_html, False), (lazy_html, True)):
            page = DomPage(html)
            try:
                page.wait_loaded()
                if fill:
                    tray.set_filters()
                    tray._web.evals.clear()
                    page.pump_bridge(tray)
                assert colors(page, ".card-content .hue-red") == [RED]
                assert page.run_js(
                    "['body', '.card-top-bar'].map(function(sel) { return"
                    " getComputedStyle(document.querySelector(sel)).letterSpacing; })"
                ) == ["normal", "normal"]
                assert page.run_js("typeof window._pwned") == "undefined"
            finally:
                page.close()
    finally:
        tray.cleanup()
