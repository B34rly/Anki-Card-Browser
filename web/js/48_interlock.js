/* ── Interlock: a deck's chunks packed as if they were one grid ──
   The browser packs each .card-chunk on its own (50_grid.js), so a chunk
   cannot put a card into a hole the chunk before it left. This file gives the
   dense look of one grid back across the seams: a chunk starts where the
   holes of the chunk before it start, and is packed around invisible spacers
   that stand where the earlier cards are. The browser's own dense packing
   then puts the chunk's first cards into those holes.

   Outline. What a chunk offers the next one is its outline: the cells of its
   grid that are taken, from the row of its highest hole down to its last row,
   with the number of rows that covers (the depth). Taken means a unit of the
   chunk is there, or a spacer of the chunk is: holes of earlier chunks that
   the chunk left open are inside its own grid, so they pass on down the deck.
   A hole under _interlockMinHole rows holds no unit and counts as taken, and
   nothing above _interlockReach rows from the end is offered. The outline is
   read from the laid-out chunk and is only ever as final as the chunk: it
   changes when a unit of the chunk is filled, replaced, resized, added or
   removed, when an image in it arrives, when the chunk's width, the density
   or a font changes its measurements, and when the chunk itself is packed
   around a new outline. The first chunk of a deck follows nothing and the
   last is followed by nothing: decks do not interlock with each other.

   Following. A chunk follows the chunk before it by taking spacers that
   cover the taken runs of that outline, and --interlock-rows, the depth,
   which tray.css turns into the negative top margin. A flat outline has depth
   0 and leaves the chunk exactly as a chunk that follows nothing.

   Both are kept in the chunk's shadow tree (a style rule for the host, the
   spacers, and one slot that the units are shown through), so that the
   chunk's children are its units and nothing else: no code or stylesheet
   that walks, counts or selects a chunk's children sees a spacer. This relies
   on a slot being display: contents, which makes the slotted units grid items
   of the chunk beside the spacers, and on styles reaching slotted elements
   from the page's stylesheet as before. A shadow root is not part of the
   chunk's innerHTML or outerHTML and cannot be removed: a chunk built again
   from markup follows nothing until a pass has compared it.

   The cascade. A chunk is reported with chunkChanged when the browser packs
   it anew: by layoutGrid when it measures a unit of the chunk, and by the
   code that adds, moves or removes a unit, which changes no measurement
   (placeUnit, _removeUnit). A layout that finds nothing to measure reports
   nothing: it is not a change, and the chunk keeps its pins. A chunk that
   lost the chunk before it is reported with chunkSeamChanged. The work runs
   once, in a microtask, after the layout
   calls of the current task: each reported chunk is compared with the outline
   before it, and as long as a chunk was packed anew the one after it is
   compared too. It stops at the first chunk whose predecessor's outline is
   the one it was packed around, at the end of the deck, and at a chunk in
   a section that shows nothing of it (a collapsed one: a body without
   height) or further than _interlockNear from the window, it and the chunk
   before it, whose holes its cards would go into.
   Such a chunk stays as it is, possibly overlapping its predecessor where
   nobody sees it, until an IntersectionObserver reports it near, or shown
   by a section that opens, and the cascade goes on from there. A pass that has run for _interlockBudget ms
   hands the rest to the next animation frame.

   What may move. A chunk's own change packs the whole chunk anew, as it
   always has. A change in another chunk moves only placeholders and cards
   filled in the same task: the filled units that an earlier pass left in a
   chunk are pinned (given grid lines) to the cells they are in when the
   chunk follows a new outline, and the whole group is moved down by the fewest
   rows that clear the new outline, never apart. It is moved up only when it
   is the whole chunk, which then has nothing to fill a gap with: as far as
   it goes before it touches. A group that would have to go down by more than
   the height of the window has lost the holes it sat in and is packed anew
   with the rest. Otherwise its place is
   kept relative to the filled units of the chunk before (seat and drift
   below), so cards in the holes of a chunk stay there while its end changes,
   and a chunk that is pushed down takes the ones after it along. Pins last
   until the chunk's own next change. The exception is a chunk that has no
   arrangement to keep: a new one, and every chunk when all units are
   measured anew (chunksRemeasured: another page width, density or font).
   That drops every interlock at once, as a spacer may name a column that no
   longer exists, and reports every chunk, so the pass of the same task
   builds them again. 50_grid.js calls it with the layout of such a change.
   That layout waits when it is the window's width that changes; the
   interlocks are dropped when the width does (dropInterlocks).
   While a pass changes chunks, the reader's place is held in the window by
   scrolling: the first unit on screen, of the last chunk on screen that has
   one, which an earlier pass left in place, and whose chunk had no change of its
   own in this task. A pass that finds no such unit on screen scrolls nothing.

   Overlap. The boxes of interlocked chunks overlap, the units never do. A
   chunk's box has no background and its units are positioned (.card-frame),
   which puts every unit above every chunk box for painting and for the
   pointer.

   Per chunk this keeps (see _interlockOf) its outline and, of the outline it
   follows, the runs, the depth and the signature. With the chunk's height
   that is all a chunk needs from the one before it, so a chunk can be packed
   while its predecessor's nodes are not in the document, as long as the
   predecessor's outline is kept. */
var _interlockMinHole = 5;     /* rows: the shortest card; a placeholder is 4 */
var _interlockReach = 3000;    /* rows */
var _interlockNear = 2000;     /* px beyond the window */
var _interlockBudget = 50;     /* ms of one pass */

var _interlockState = new WeakMap();  /* chunk → see _interlockOf */
var _interlockChanged = new Set();    /* chunks packed anew since the last pass */
var _interlockOwn = new Set();        /* those of them the current pass began with */
var _interlockWoken = new Set();      /* chunks to compare with their predecessor */
var _interlockPlaced = new WeakSet(); /* filled units a pass has left in place */
var _interlockQueued = false;
var _interlockHeld = null;            /* the unit held in place during a pass */

var _interlockObserver = new IntersectionObserver(function(entries) {
    entries.forEach(function(entry) {
        if (entry.isIntersecting) _interlockWoken.add(entry.target);
    });
    if (_interlockWoken.size > 0) _interlockRun();
}, { rootMargin: _interlockNear + 'px' });

/* The units of *chunk* or their sizes changed: the browser packs it anew.
   Called before the chunk is measured, which needs its units unpinned. */
function chunkChanged(chunk) {
    _interlockUnpin(chunk);
    _interlockChanged.add(chunk);
    _interlockQueue();
}

/* *chunk* follows another chunk than before, or none. */
function chunkSeamChanged(chunk) {
    _interlockWoken.add(chunk);
    _interlockQueue();
}

function _interlockQueue() {
    if (_interlockQueued) return;
    _interlockQueued = true;
    queueMicrotask(_interlockRun);
}

function _interlockOf(chunk) {
    var state = _interlockState.get(chunk);
    if (!state) {
        state = {
            outline: null,   /* this chunk's outline; null: read it again */
            packed: '',      /* signature of the outline it follows */
            taken: [],       /* that outline's runs: what its spacers cover */
            depth: 0,        /* rows it overlaps the chunk before */
            lead: null,      /* the chunk it followed */
            seat: 0,         /* where its first row was, see _interlockFollow */
            drift: 0,        /* rows its filled units were moved as a group */
            loose: true,     /* has no arrangement to keep, see chunksRemeasured */
            watched: false
        };
        _interlockState.set(chunk, state);
    }
    return state;
}

function _interlockRun() {
    _interlockQueued = false;
    var started = performance.now();
    var origins = [];
    _interlockOwn = new Set(_interlockChanged);
    _interlockChanged.forEach(function(chunk) {
        if (!chunk.isConnected) return;
        var state = _interlockOf(chunk);
        state.outline = null;
        if (!state.watched) {
            _interlockObserver.observe(chunk);
            state.watched = true;
        }
        _interlockWoken.add(chunk);
    });
    _interlockChanged.clear();
    _interlockWoken.forEach(function(chunk) {
        if (chunk.isConnected) origins.push(chunk);
    });
    _interlockWoken.clear();
    origins.sort(function(a, b) {
        return a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1;
    });
    var done = new Set();
    var inTime = true;
    for (var i = 0; i < origins.length && inTime; i++) {
        var origin = origins[i];
        for (var chunk = origin; chunk; chunk = chunk.nextElementSibling) {
            inTime = performance.now() - started <= _interlockBudget;
            if (!inTime) {
                origins.slice(i + 1).concat(chunk).forEach(function(rest) {
                    _interlockWoken.add(rest);
                });
                requestAnimationFrame(_interlockRun);
                break;
            }
            var followed = _interlockIsNear(chunk) && _interlockFollow(chunk);
            /* An origin's own outline may be new even when the chunk did
               not follow; past it, an unchanged chunk ends the cascade. */
            if (chunk !== origin && !followed) break;
            done.add(chunk);
        }
    }
    done.forEach(function(chunk) {
        chunk.querySelectorAll(':scope > :not(.card-placeholder)').forEach(
            function(unit) { _interlockPlaced.add(unit); });
    });
    _interlockRelease();
}

/* Whether *chunk* is within _interlockNear of the window, or will be once
   it follows: its cards can go anywhere in the box of the chunk before, and
   have to be there before the reader is. */
function _interlockIsNear(chunk) {
    if (_interlockIsHidden(chunk)) return false;
    var box = chunk.getBoundingClientRect();
    var lead = chunk.previousElementSibling;
    var top = lead ? Math.min(box.top, lead.getBoundingClientRect().top) : box.top;
    return box.bottom > -_interlockNear && top < window.innerHeight + _interlockNear;
}

/* Whether *chunk* is in a section that shows nothing of it: one that is
   collapsed, or inside one. That is read from the section bodies' height and
   not from their state, which 30_sections.js changes in steps: the observer
   reports a chunk of a section that opens as soon as the body has a height,
   once, and the chunk has to count as shown from then on, however the
   section was opened. */
function _interlockIsHidden(chunk) {
    for (var body = chunk.closest('.deck-body'); body;
            body = body.parentNode.closest('.deck-body')) {
        if (body.clientHeight === 0) return true;
    }
    return false;
}

/* Pack *chunk* around the outline of the chunk before it, if that is not
   the outline it is packed around already; returns whether it did. */
function _interlockFollow(chunk) {
    var state = _interlockOf(chunk);
    var lead = chunk.previousElementSibling;
    var outline = lead ? _interlockOutline(lead) : null;
    var linked = outline !== null && outline.depth > 0;
    var signature = linked ? outline.signature : '';
    if (state.packed === signature) return false;
    _interlockHold();

    var depth = linked ? outline.depth : 0;
    /* The seat is the chunk's first row counted from the filled units of
       the chunk before: that chunk's rows above it, less the rows those
       units were moved down as a group. Where the seat went up or down, the
       chunk's own units take the opposite step in the chunk's rows and so
       stay where they are on the page. A chunk new to its predecessor keeps
       its distance from that chunk's end. */
    var seat = lead ? outline.rows - depth - _interlockOf(lead).drift : 0;
    var step = state.lead === lead ? state.seat - seat : depth - state.depth;
    var grid = _interlockGrid(chunk);
    var pins = lead && !state.loose ? _interlockCells(chunk, grid, true) : [];
    if (pins.length > 0) {
        var free = _interlockFreeTest(outline.runs, outline.cols, depth);
        var clear = function(by) {
            return pins.every(function(cell) { return free(cell, by); });
        };
        var asked = step;
        while (!clear(step)) step++;
        /* A group that would have to go down by more than a window sat in
           holes that are gone (the chunk before was packed anew above them,
           as when it is filled from its end upward): it could only hang
           below them all and leave a blank screen, so it is packed anew
           instead. */
        if ((step - asked) * grid.rowStep > window.innerHeight) pins = [];
        /* A chunk that is all group has nothing to fill a gap above it
           with, and goes up until it touches, as a chunk packed apart
           follows the end of the one before. */
        if (pins.length === chunk.childElementCount) {
            while (clear(step - 1)) step--;
        }
    }

    _interlockSpacers(chunk, linked ? outline.runs : [], depth);
    _interlockUnpin(chunk);
    pins.forEach(function(cell) {
        var style = cell.unit.style;
        style.setProperty('--pin-row', cell.row + step + 1);
        style.setProperty('--pin-rows', cell.rows);
        style.setProperty('--pin-column', cell.col + 1);
        style.setProperty('--pin-columns', cell.cols);
        cell.unit.classList.add('interlock-pinned');
    });
    state.loose = false;
    state.packed = signature;
    state.taken = linked ? outline.runs : [];
    state.lead = lead;
    state.seat = seat;
    /* Unpinned units are packed from the chunk's first row: they go down
       with the rows the chunk gains there, not by the step asked for. */
    state.drift += pins.length > 0 ? step : depth - state.depth;
    state.depth = depth;
    state.outline = null;
    return true;
}

/* A test for whether a cell, moved down *step* rows, is clear of the taken
   *runs* of an outline *depth* rows deep. Below the outline all is free. */
function _interlockFreeTest(runs, cols, depth) {
    /* count[c][r]: the taken rows of column c above row r */
    var count = [];
    for (var c = 0; c < cols; c++) count.push(new Int32Array(depth + 1));
    runs.forEach(function(run) {
        for (var r = run[1]; r < run[1] + run[2]; r++) count[run[0]][r + 1] = 1;
    });
    count.forEach(function(column) {
        for (var r = 1; r <= depth; r++) column[r] += column[r - 1];
    });
    return function(cell, step) {
        var top = cell.row + step;
        if (top < 0) return false;
        if (top >= depth) return true;
        var end = Math.min(top + cell.rows, depth);
        for (var c = cell.col; c < cell.col + cell.cols && c < cols; c++) {
            if (count[c][end] > count[c][top]) return false;
        }
        return true;
    };
}

/* The column and row tracks of *chunk* as laid out. Here and for the cells,
   boxes are read as laid out (offset*), not as drawn: a unit under the
   pointer is drawn scaled, and would be counted a row too tall. A chunk is
   not positioned, so it and its units are offset from the same ancestor. */
function _interlockGrid(chunk) {
    var style = getComputedStyle(chunk);
    var cols = style.gridTemplateColumns.split(' ').length;
    var rowGap = parseFloat(style.rowGap), colGap = parseFloat(style.columnGap);
    var rowStep = parseFloat(style.gridAutoRows) + rowGap;
    return {
        left: chunk.offsetLeft, top: chunk.offsetTop, cols: cols,
        rowGap: rowGap, colGap: colGap,
        rowStep: rowStep, colStep: (chunk.offsetWidth + colGap) / cols,
        rows: Math.round((chunk.offsetHeight + rowGap) / rowStep)
    };
}

/* The cells each unit of *chunk* covers; with *placedOnly*, of the filled
   units an earlier pass left where they are. */
function _interlockCells(chunk, grid, placedOnly) {
    var cells = [];
    for (var unit = chunk.firstElementChild; unit; unit = unit.nextElementSibling) {
        if (placedOnly && !_interlockPlaced.has(unit)) continue;
        cells.push({
            unit: unit,
            col: Math.round((unit.offsetLeft - grid.left) / grid.colStep),
            row: Math.round((unit.offsetTop - grid.top) / grid.rowStep),
            cols: Math.max(1, Math.round((unit.offsetWidth + grid.colGap) / grid.colStep)),
            rows: Math.max(1, Math.round((unit.offsetHeight + grid.rowGap) / grid.rowStep))
        });
    }
    return cells;
}

function _interlockOutline(chunk) {
    var state = _interlockOf(chunk);
    if (state.outline) return state.outline;
    var grid = _interlockGrid(chunk);
    /* Rows are counted from *first*, the highest row that is offered. */
    var first = Math.max(0, grid.rows - _interlockReach);
    var height = grid.rows - first;
    var taken = [];
    for (var c = 0; c < grid.cols; c++) taken.push(new Uint8Array(height));
    function take(col, row, cols, rows) {
        var from = Math.max(0, row - first), to = Math.min(height, row + rows - first);
        for (var c = col; c < col + cols && c < grid.cols; c++) {
            if (to > from) taken[c].fill(1, from, to);
        }
    }
    state.taken.forEach(function(run) { take(run[0], run[1], 1, run[2]); });
    _interlockCells(chunk, grid, false).forEach(function(cell) {
        take(cell.col, cell.row, cell.cols, cell.rows);
    });

    var top = height;
    taken.forEach(function(column) {
        var end = height;
        while (end > 0 && !column[end - 1]) end--;
        top = Math.min(top, end);
        for (var a = 0; a < end; a++) {
            if (column[a]) continue;
            var b = a;
            while (!column[b]) b++;
            if (b - a >= _interlockMinHole) top = Math.min(top, a);
            else column.fill(1, a, b);
            a = b;
        }
    });
    var runs = [];
    taken.forEach(function(column, c) {
        for (var a = top; a < height; a++) {
            if (!column[a]) continue;
            var b = a;
            while (b < height && column[b]) b++;
            runs.push([c, a - top, b - a]);
            a = b;
        }
    });
    state.outline = {
        cols: grid.cols, rows: grid.rows, depth: height - top, runs: runs,
        signature: grid.cols + '/' + (height - top) + '/' + runs.join(' ')
    };
    return state.outline;
}

/* Give *chunk* spacers that cover *runs* and a start *depth* rows up, in
   place of what it has. Both live in the chunk's shadow tree.
   Blink does not try every row for a card that does not fit: it goes on at
   the row where the nearest of the items crossing the current row ends. A
   spacer that runs past the end of a shorter one would so hide the hole
   under that one, and each run is cut wherever any run ends. */
function _interlockSpacers(chunk, runs, depth) {
    var root = chunk.shadowRoot;
    if (!root) {
        if (runs.length === 0) return;
        root = chunk.attachShadow({ mode: 'open' });
        root.appendChild(document.createElement('slot'));
    }
    var ends = Array.from(new Set(runs.map(function(run) {
        return run[1] + run[2];
    }))).sort(function(a, b) { return a - b; });
    var html = '<style>:host { --interlock-rows: ' + depth + '; }</style>';
    runs.forEach(function(run) {
        var from = run[1], end = run[1] + run[2];
        ends.forEach(function(cut) {
            if (cut <= from || cut > end) return;
            html += '<div style="grid-column:' + (run[0] + 1) + ';grid-row:'
                + (from + 1) + ' / ' + (cut + 1) + '"></div>';
            from = cut;
        });
    });
    var slot = root.lastChild;
    while (root.firstChild !== slot) root.firstChild.remove();
    slot.insertAdjacentHTML('beforebegin', html);
}

/* Hand the pinned units of *chunk* back to the browser's packing. A pinned
   unit that is moved arrives in a chunk that is reported as changed. */
function _interlockUnpin(chunk) {
    chunk.querySelectorAll(':scope > .interlock-pinned').forEach(function(unit) {
        unit.classList.remove('interlock-pinned');
        ['--pin-row', '--pin-rows', '--pin-column', '--pin-columns'].forEach(
            function(name) { unit.style.removeProperty(name); });
    });
}

/* Before the first change of a pass: note where the reader's place is. That
   is a unit an earlier pass left in place: what the pass itself does to
   such a unit (its chunk pushed down, its group moved, or its chunk packed
   anew) is what the reader would otherwise see as a jump. A unit filled in this task is packed
   anywhere by the pass, and is nobody's place yet. Nor is a unit of a chunk
   with a change of its own in this task: that change packs the chunk anew,
   and the page would be scrolled after a card although nothing above the
   reader grew. */
function _interlockHold() {
    if (_interlockHeld) return;
    var unit = null;
    var chunks = document.querySelectorAll('.card-chunk');
    for (var i = chunks.length - 1; i >= 0 && !unit; i--) {
        var box = chunks[i].getBoundingClientRect();
        if (box.bottom <= 0 || box.top >= window.innerHeight) continue;
        if (_interlockIsHidden(chunks[i]) || _interlockOwn.has(chunks[i])) continue;
        unit = Array.prototype.find.call(chunks[i].children, function(el) {
            if (!_interlockPlaced.has(el)) return false;
            var b = el.getBoundingClientRect();
            return b.bottom > 0 && b.top < window.innerHeight;
        }) || null;
    }
    _interlockHeld = unit ? { unit: unit, top: unit.getBoundingClientRect().top } : {};
}

function _interlockRelease() {
    var held = _interlockHeld;
    _interlockHeld = null;
    if (!held || !held.unit || !held.unit.isConnected) return;
    var moved = held.unit.getBoundingClientRect().top - held.top;
    if (Math.abs(moved) >= 1) window.scrollBy(0, moved);
}

/* Every unit of the page is measured anew (another page width, density or
   font), in this task: no chunk has an arrangement to keep. The pass of the
   task compares every chunk, also one the layout finds nothing to measure
   in. */
function chunksRemeasured() {
    dropInterlocks();
    document.querySelectorAll('.card-chunk').forEach(function(chunk) {
        _interlockChanged.add(chunk);
    });
    _interlockQueue();
}

/* All chunks follow nothing, and are packed apart, until chunksRemeasured:
   the page has another width, and a spacer or a pin may name a column that
   is gone. */
function dropInterlocks() {
    document.querySelectorAll('.card-chunk').forEach(function(chunk) {
        var state = _interlockOf(chunk);
        _interlockSpacers(chunk, [], 0);
        _interlockUnpin(chunk);
        state.packed = '';
        state.taken = [];
        state.depth = 0;
        state.loose = true;
        state.outline = null;
    });
}
