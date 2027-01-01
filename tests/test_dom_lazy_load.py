"""Level-3 DOM tests: the real tray page in a real (offscreen) web engine.

These exercise the JS side of lazy loading end-to-end, including the
bridge-race regression that left search results blank.
"""
from __future__ import annotations

import pytest

from conftest import addon_module
from webview_harness import DomPage, spin

builder_mod = addon_module("tray.builder")


@pytest.fixture
def filtered_page_html(tray, fake_mw, monkeypatch):
    """Page HTML for a search render forced onto the lazy-placeholder path."""
    monkeypatch.setattr(builder_mod, "EAGER_RENDER_LIMIT", 0)
    tray.set_filters(search_text="banana")
    return tray._web.page_html


def test_lazy_load_round_trip_fills_placeholder(qapp, tray, fake_mw, filtered_page_html):
    page = DomPage(filtered_page_html, connected=True)
    try:
        page.wait_loaded()
        assert page.run_js("document.querySelectorAll('.card-placeholder[data-lazy]').length") == 1
        page.pump_bridge(tray)
        assert page.run_js("document.querySelectorAll('.card-placeholder[data-lazy]').length") == 0
        assert page.run_js("document.body.textContent.indexOf('banana bread') >= 0")
    finally:
        page.close()


def test_lazy_filled_card_fades_in(qapp, tray, fake_mw, filtered_page_html):
    page = DomPage(filtered_page_html, connected=True)
    try:
        page.wait_loaded()
        assert page.run_js("document.querySelectorAll('.card-fade-in').length") == 0
        page.pump_bridge(tray)
        assert page.run_js("document.querySelectorAll('.card-frame.card-fade-in').length") == 1
    finally:
        page.close()


def test_lazy_load_survives_late_bridge(qapp, tray, fake_mw, filtered_page_html):
    """Regression: pycmd connects *after* the IntersectionObserver flush.

    Before the fix, _flushLazy dropped the batch keys when pycmd wasn't
    callable yet, and the placeholders stayed blank forever."""
    page = DomPage(filtered_page_html, connected=False)
    try:
        page.wait_loaded()
        # Observer has fired and tried to flush while disconnected.
        page.connect_bridge()
        page.pump_bridge(tray)
        assert page.run_js("document.querySelectorAll('.card-placeholder[data-lazy]').length") == 0
        assert page.run_js("document.body.textContent.indexOf('banana bread') >= 0")
    finally:
        page.close()


def _lazy_requests(page) -> list[str]:
    return [c for c in page.drain_pycmds() if c.startswith("lazy_load:")]


def _age_requests(page) -> None:
    """Move the page's clock past the time a request may take to be answered."""
    page.run_js(
        "(function() { var real = Date.now;"
        " Date.now = function() { return real() + 6000; }; })(); true"
    )


def test_request_without_an_answer_is_sent_again(qapp, tray, fake_mw, filtered_page_html):
    """The rescue sweep: a card asked for and never filled is asked for again,
    once its request is too old to still be on its way."""
    page = DomPage(filtered_page_html, connected=True)
    try:
        page.wait_loaded()
        spin(300)
        first = _lazy_requests(page)
        assert len(first) == 1
        spin(1800)  # at least one sweep
        assert _lazy_requests(page) == []
        _age_requests(page)
        spin(1800)
        assert _lazy_requests(page) == first
    finally:
        page.close()


def test_filled_card_is_not_asked_for_again(qapp, tray, fake_mw, filtered_page_html):
    page = DomPage(filtered_page_html, connected=True)
    try:
        page.wait_loaded()
        assert len([c for c in page.pump_bridge(tray) if c.startswith("lazy_load:")]) == 1
        assert page.run_js("document.querySelectorAll('.card-placeholder[data-lazy]').length") == 0
        _age_requests(page)
        spin(1800)  # at least one sweep
        assert _lazy_requests(page) == []
    finally:
        page.close()


def test_rescue_sweep_does_not_search_the_document(qapp, tray, fake_mw):
    """The sweep runs every 1.5 s for as long as the page is open: it must not
    visit every node of the page each time."""
    page = DomPage(tray._web.page_html, connected=True)
    try:
        page.wait_loaded()
        page.pump_bridge(tray)
        page.run_js(
            """window._searches = [];
            ['querySelector', 'querySelectorAll'].forEach(function(name) {
                var real = Document.prototype[name];
                Document.prototype[name] = function(selector) {
                    _searches.push(selector);
                    return real.apply(this, arguments);
                };
            }); true"""
        )
        spin(3200)  # two sweeps
        assert page.run_js("_searches") == []
    finally:
        page.close()


def test_eager_search_page_needs_no_bridge(qapp, tray, fake_mw):
    """Search mode: results are fully rendered even if the bridge never
    connects — nothing left to lazy-load."""
    tray.set_filters(search_text="banana")
    page = DomPage(tray._web.page_html, connected=False)
    try:
        page.wait_loaded()
        assert page.run_js("document.querySelectorAll('.card-placeholder[data-lazy]').length") == 0
        assert page.run_js("document.body.textContent.indexOf('banana bread') >= 0")
    finally:
        page.close()


def test_filling_and_replacing_cards_does_not_search_the_document(qapp, tray, fake_mw):
    """Finding a card's node must not cost more on a larger page: a selector
    run on the document visits every node, once per card."""
    cids = fake_mw.col._test_cids
    filled = [cids["apple"], cids["banana"], cids["elder"]]
    placeholders = "document.querySelectorAll('.card-placeholder[data-lazy]').length"
    page = DomPage(tray._web.page_html, connected=False)
    try:
        page.wait_loaded()
        before = page.run_js(placeholders)
        tray._web.evals.clear()
        tray._on_bridge_cmd("lazy_load:" + ",".join(str(c) for c in filled))
        fill = tray._web.evals_matching("fillCards(")[0]
        tray._on_bridge_cmd(f"bulk:suspend:{filled[0]}")
        replace = tray._web.evals_matching(f"replaceCard({filled[0]}")[0]
        searches = page.run_js(
            """(function() {
                var searches = [];
                var real = {};
                ['querySelector', 'querySelectorAll'].forEach(function(name) {
                    real[name] = Document.prototype[name];
                    Document.prototype[name] = function(selector) {
                        searches.push(selector);
                        return real[name].apply(this, arguments);
                    };
                });
                %s; %s;
                Object.assign(Document.prototype, real);
                return searches;
            })()""" % (fill, replace)
        )
        assert page.run_js(placeholders) == before - len(filled)
        assert page.run_js(
            f"document.querySelectorAll('.card-frame.suspended[data-cid=\"{filled[0]}\"]').length"
        ) == 1
        assert searches == []
    finally:
        page.close()
