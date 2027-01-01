"""The synthetic deck and the load benchmark, at a size that runs in seconds."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import load_benchmark
from conftest import install_fake_mw, make_fake_webview_cls, make_tray
from synthetic_deck import DECK, SUBDECK, generate_collection
from webview_harness import DomPage

CARDS = 60


@pytest.fixture
def synthetic_col(tmp_path):
    col = generate_collection(tmp_path / "collection.anki2", CARDS)
    yield col
    col.close()


# ── The generated collection ──


def test_nearly_every_card_is_in_one_deck(synthetic_col):
    col = synthetic_col
    own_cards = {
        d.name: len(col.decks.cids(d.id, children=False))
        for d in col.decks.all_names_and_ids()
    }
    assert own_cards[DECK] == CARDS - 1
    assert own_cards[SUBDECK] == 1


def test_notes_use_two_notetypes_and_all_have_tags(synthetic_col):
    db = synthetic_col.db
    assert db.scalar("SELECT count(DISTINCT mid) FROM notes") == 2
    assert db.scalar("SELECT count() FROM notes WHERE trim(tags) = ''") == 0


def test_content_depends_only_on_the_seed(tmp_path):
    def content(name: str, seed: int):
        (tmp_path / name).mkdir()
        col = generate_collection(tmp_path / name / "collection.anki2", CARDS, seed)
        try:
            return col.db.all("SELECT flds, tags FROM notes ORDER BY id")
        finally:
            col.close()

    first = content("first", seed=1)
    assert content("again", seed=1) == first
    assert content("other", seed=2) != first


def test_filled_deck_has_spanning_cards_and_working_images(
    qapp, synthetic_col, monkeypatch
):
    """The two costly layout paths: column spans and relayout on image load."""
    col = synthetic_col
    install_fake_mw(col, monkeypatch)
    tray = make_tray(make_fake_webview_cls(), monkeypatch)
    deck = col.decks.find_deck_in_tree(col.decks.deck_tree(), col.decks.id(DECK))
    tray.set_deck_tree(deck, DECK)
    page = DomPage(tray._web.page_html, media_dir=Path(col.media.dir()))
    try:
        page.wait_loaded()
        page.pump_bridge(tray)
        assert page.run_js(
            "Array.from(document.querySelectorAll('.card-frame:not(.card-placeholder)'))"
            ".filter(function(c) { return c.style.gridColumn.indexOf('span') === 0; }).length"
        ) > 0
        widths = page.run_js(
            "Array.from(document.images).map(function(i) { return i.naturalWidth; })"
        )
        assert widths and min(widths) > 0
    finally:
        page.close()
        tray.cleanup()


# ── The benchmark ──


def test_benchmark_reports_every_row_and_leaves_the_collection_alone(
    qapp, tmp_path, capsys, monkeypatch
):
    monkeypatch.setattr(load_benchmark, "_TIMEOUT_MS", 30_000)
    source = tmp_path / "collection.anki2"
    generate_collection(source, CARDS).close()
    before = source.read_bytes()

    load_benchmark.main([str(source), "--json", str(tmp_path / "report.json")])

    report = json.loads((tmp_path / "report.json").read_text())
    results = report["results"]
    assert report["cards"] == CARDS
    assert set(results) == set(load_benchmark.ROWS)
    assert 0 < results["tags_ms"] < results["python_blocked_ms"]
    assert 0 < results["placeholders_ms"] < results["python_blocked_ms"]
    assert results["first_cards_ms"] > results["python_blocked_ms"]
    assert results["page_load_ms"] > 0
    assert results["layout_pass_ms"] > 0
    assert results["dom_nodes"] > 5 * CARDS
    assert results["page_height_px"] > 800  # taller than the window
    assert results["scroll_jumps"] == load_benchmark.SCROLL_JUMPS
    table = capsys.readouterr().out
    assert f"| DOM nodes | {results['dom_nodes']:,} |" in table
    assert source.read_bytes() == before


def test_probe_reports_long_tasks_once(qapp):
    page = DomPage(load_benchmark.PROBE)
    try:
        page.wait_loaded()
        page.run_js("_bench.takeLongest()")
        page.run_js("var end = performance.now() + 200; while (performance.now() < end); true")
        assert page.run_js("_bench.takeLongest()") >= 200
        assert page.run_js("_bench.takeLongest()") == 0
    finally:
        page.close()


def test_probe_collects_the_pages_intervals(qapp):
    page = DomPage(
        load_benchmark.PROBE
        + "<script>setInterval(function() { window.swept = true; }, 1e6);</script>"
    )
    try:
        page.wait_loaded()
        page.run_js("_bench.intervals.forEach(function(f) { f(); })")
        assert page.run_js("window.swept") is True
    finally:
        page.close()
