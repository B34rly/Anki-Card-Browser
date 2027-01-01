"""Measures what opening and scrolling a very large deck costs.

    python tests/load_benchmark.py [collection.anki2] [--cards N] [--json FILE]

Drives the real CardTray and its real page in an offscreen web engine, and
prints a markdown table. Without a path it generates a collection (see
synthetic_deck.py). A collection given by path is copied first and only the
copy is opened.

Everything is measured from outside the add-on: Python functions are wrapped
for the run, and a probe script placed ahead of the page's own records long
main-thread tasks and the page's interval callbacks.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import pytest
from anki.buildinfo import version as anki_version
from anki.collection import Collection
from PyQt6.QtWebEngineCore import qWebEngineChromiumVersion

from conftest import (
    addon_module,
    install_fake_mw,
    make_fake_webview_cls,
    make_tray,
    start_qapp,
)
from synthetic_deck import DEFAULT_CARDS, generate_collection
from webview_harness import DomPage

SCROLL_JUMPS = 5
_ROUNDS_PER_STOP = 3

# Result key → (table label, format), in table order.
ROWS = {
    "python_blocked_ms": ("Python before anything is shown (`set_deck_tree`)", "{:,.0f} ms"),
    "placeholders_ms": ("- of which building placeholders", "{:,.0f} ms"),
    "tags_ms": ("Reading the deck's tags, once the tag filter is opened", "{:,.0f} ms"),
    "page_bytes": ("Page size", "{:,} bytes"),
    "page_load_ms": ("Page load, including the initial `layoutAllGrids()`", "{:,.0f} ms"),
    "dom_nodes": ("DOM nodes", "{:,}"),
    "page_height_px": ("Page height", "{:,} px"),
    "layout_pass_ms": ("Measuring every unit of the largest grid, nothing filled", "{:,.0f} ms"),
    "rescue_sweep_ms": ("One rescue sweep", "{:,.1f} ms"),
    "first_cards_ms": ("Opening the deck until first cards are visible", "{:,.0f} ms"),
    "longest_block_ms": (
        "Longest main-thread block after load, while filling and scrolling",
        "{:,.0f} ms",
    ),
    "scroll_jumps": (f"Scroll jumps done in that time (of {SCROLL_JUMPS})", "{:,}"),
}

_SWEEP_RUNS = 5
# Filling one batch of cards can block a 35k-card page for minutes: calls must
# be allowed to take that long, but no new work starts after the second limit.
_TIMEOUT_MS = 1_800_000
_SCROLL_UNTIL_MS = 600_000

# The browser reports main-thread tasks of 50 ms and up as "longtask" entries.
# A frame callback runs before its frame is painted, so cards seen in one are
# on screen by the next.
PROBE = """<script>
window._bench = {intervals: [], longest: 0, firstCardsAt: null};
(function() {
    var realSetInterval = window.setInterval;
    window.setInterval = function(fn) {
        _bench.intervals.push(fn);
        return realSetInterval.apply(window, arguments);
    };
    function note(entries) {
        entries.forEach(function(e) {
            _bench.longest = Math.max(_bench.longest, e.duration);
        });
    }
    var observer = new PerformanceObserver(function(list) { note(list.getEntries()); });
    observer.observe({type: 'longtask'});
    _bench.takeLongest = function() {
        note(observer.takeRecords());
        var longest = _bench.longest;
        _bench.longest = 0;
        return longest;
    };
    function filledCardInView() {
        var card = document.querySelector('.card-frame:not(.card-placeholder)');
        if (!card) return false;
        var r = card.getBoundingClientRect();
        return r.bottom > 0 && r.top < window.innerHeight;
    }
    function watchForCards() {
        requestAnimationFrame(filledCardInView()
            ? function() { _bench.firstCardsAt = Date.now(); }
            : watchForCards);
    }
    window.addEventListener('load', watchForCards);
})();
</script>"""

_TIME_JS = "(function(){{var t = performance.now(); {}; return performance.now() - t;}})()"
_LARGEST_GRID_JS = (
    "Array.from(document.querySelectorAll('.card-chunk')).reduce("
    "function(a, b) { return b.childElementCount > a.childElementCount ? b : a; })"
)


def run_benchmark(col, media_dir: Path) -> dict:
    """Open the collection's largest deck and return every ROWS measurement."""
    start_qapp()
    _warm_up_engine()
    with pytest.MonkeyPatch.context() as monkeypatch:
        install_fake_mw(col, monkeypatch)
        tray = make_tray(make_fake_webview_cls(), monkeypatch)
        try:
            return _measure(col, media_dir, tray, monkeypatch)
        finally:
            tray.cleanup()


def _measure(col, media_dir: Path, tray, monkeypatch) -> dict:
    results: dict = {}
    _accumulate_time(
        monkeypatch, addon_module("tray.builder").PageBuilder, "build_items",
        results, "placeholders_ms",
    )
    deck = _largest_deck_node(col)

    opened = time.time()
    tray.set_deck_tree(deck, deck.name)
    results["python_blocked_ms"] = _ms_since(opened)
    asked = time.time()
    tray.deck_tags()
    results["tags_ms"] = _ms_since(asked)
    html = tray._web.page_html
    results["page_bytes"] = len(html.encode())

    # As the user meets it: the page loads, fills, and is scrolled.
    with _open_page(html, media_dir) as page:
        page.run_js("_bench.takeLongest()")  # drop the load's own block
        results["first_cards_ms"] = _wait_for_first_cards(page, tray, opened)
        results["scroll_jumps"] = _scroll(page, tray, opened)
        results["longest_block_ms"] = page.run_js("_bench.takeLongest()")
    # The single steps, on a second load that stays unfilled so that they
    # neither delay the first cards nor depend on how much was filled.
    with _open_page(html, media_dir) as page:
        _measure_unfilled(page, results)
    return results


def _measure_unfilled(page: DomPage, results: dict) -> None:
    results["page_load_ms"] = page.run_js(
        "performance.getEntriesByType('navigation')[0].loadEventEnd"
    )
    nodes, height = page.run_js(
        "[document.querySelectorAll('*').length, document.documentElement.scrollHeight]"
    )
    results["dom_nodes"], results["page_height_px"] = int(nodes), int(height)
    # Units keep their measurement, so a pass over an unchanged grid is empty.
    results["layout_pass_ms"] = page.run_js(_TIME_JS.format(
        f"var grid = {_LARGEST_GRID_JS};"
        " Array.from(grid.children).forEach(forgetMeasurement); layoutGrid(grid)"
    ))
    results["rescue_sweep_ms"] = statistics.median(
        page.run_js(_TIME_JS.format("_bench.intervals.forEach(function(f) { f(); })"))
        for _ in range(_SWEEP_RUNS)
    )


@contextmanager
def _open_page(html: str, media_dir: Path):
    page = DomPage(PROBE + html, media_dir=media_dir, timeout_ms=_TIMEOUT_MS)
    try:
        page.wait_loaded()
        yield page
    finally:
        page.close()


def _warm_up_engine() -> None:
    """Start Chromium beforehand: in Anki it is running long before a deck opens."""
    page = DomPage("")
    page.wait_loaded()
    page.close()


def _accumulate_time(monkeypatch, owner, name: str, results: dict, key: str) -> None:
    """Add the time spent in ``owner.name`` to ``results[key]``."""
    original = getattr(owner, name)
    results[key] = 0.0

    def timed(*args, **kwargs):
        start = time.time()
        try:
            return original(*args, **kwargs)
        finally:
            results[key] += _ms_since(start)

    monkeypatch.setattr(owner, name, timed)


def _ms_since(start: float) -> float:
    return (time.time() - start) * 1000


def _largest_deck_node(col):
    own_cards = dict(col.db.all("SELECT did, count() FROM cards GROUP BY did"))
    return col.decks.find_deck_in_tree(
        col.decks.deck_tree(), max(own_cards, key=own_cards.get)
    )


def _wait_for_first_cards(page: DomPage, tray, opened: float) -> float:
    """Answer the page's requests until it has painted a filled card."""
    while (shown_at := page.run_js("_bench.firstCardsAt")) is None:
        if _ms_since(opened) > _TIMEOUT_MS:
            raise TimeoutError("no card was filled")
        page.pump_bridge(tray, rounds=1, settle_ms=5)
    return shown_at - opened * 1000


def _scroll(page: DomPage, tray, opened: float) -> int:
    """Drag the scrollbar down the page in jumps, answering what the page asks
    for at each stop; returns how many jumps the time limit allowed.

    A stop ends after a fixed number of exchanges, not when the page goes
    quiet: fills move the cards below them, which can bring new placeholders
    into view and keep the page filling for as long as it is answered.
    """
    page.pump_bridge(tray, rounds=_ROUNDS_PER_STOP)
    jumps = 0
    while jumps < SCROLL_JUMPS and _ms_since(opened) < _SCROLL_UNTIL_MS:
        jumps += 1
        page.run_js(
            "window.scrollTo(0, document.body.scrollHeight * "
            f"{jumps / (SCROLL_JUMPS + 1)}); true"
        )
        page.pump_bridge(tray, rounds=_ROUNDS_PER_STOP)
    return jumps


def format_table(results: dict) -> str:
    lines = ["| Step | Cost |", "|---|---|"]
    lines += [
        f"| {label} | {fmt.format(results[key])} |"
        for key, (label, fmt) in ROWS.items()
    ]
    return "\n".join(lines)


def copy_collection(source: Path, folder: Path) -> Path:
    """Copy a collection (and any unmerged write-ahead log) into *folder*."""
    copy = folder / "collection.anki2"
    shutil.copyfile(source, copy)
    log = source.with_name(source.name + "-wal")
    if log.exists():
        shutil.copyfile(log, folder / "collection.anki2-wal")
    return copy


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Benchmark opening a large deck.")
    parser.add_argument("collection", nargs="?", type=Path,
                        help="a collection.anki2 to copy and measure "
                             "(default: generate one)")
    parser.add_argument("--cards", type=int, default=DEFAULT_CARDS,
                        help="size of the generated collection")
    parser.add_argument("--json", type=Path, help="also write the results here")
    args = parser.parse_args(argv)

    with tempfile.TemporaryDirectory() as tmp:
        if args.collection:
            source = args.collection.resolve()
            media_dir = source.with_suffix(".media")
            col = Collection(str(copy_collection(source, Path(tmp))))
        else:
            col = generate_collection(Path(tmp) / "collection.anki2", args.cards)
            media_dir = Path(col.media.dir())
        report = {
            "cards": col.card_count(),
            "anki": anki_version,
            "chromium": qWebEngineChromiumVersion(),
            "results": run_benchmark(col, media_dir),
        }
        col.close()

    print(f"{report['cards']:,} cards, Anki {report['anki']}, "
          f"Chromium {report['chromium']}\n")
    print(format_table(report["results"]))
    if args.json:
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
    # QtWebEngine can crash while the interpreter shuts down (see conftest).
    sys.stdout.flush()
    os._exit(0)
