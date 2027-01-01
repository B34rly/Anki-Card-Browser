/* ── Grid layout: measure cards and set row/column spans ──
   Every .card-chunk is a grid of its own; the functions here take one chunk
   and never touch another.

   A unit (a child of a chunk) is measured once and keeps the result on its
   own element: the spans in its inline style, and in data-measured-width the
   chunk width they were measured at. layoutGrid measures the units that have
   no record for the chunk's current width and leaves the others alone; the
   browser then packs the chunk. No span is wider than the grid, so what a
   unit measures depends on its own content, the chunk width and the density,
   never on its neighbours. A record therefore stops being valid only when:

   - the element is new: anything built from Python's HTML (a filled
     placeholder, a replaced card or group, a rebuilt or mounted section)
     arrives without a record;
   - the content changes size in place: an image finishes loading
     (layoutGridOnImages), a note group shows or hides its cards
     (unitResized);
   - the chunk width changes: a resized window, a unit moved to a chunk of
     another width. The record names the old width, so the chunk's next
     layout measures the unit without being told (a change of the page's
     width lays out every chunk, see the end of this file). A scrollbar that
     comes or goes changes no width: tray.css keeps its room;
   - every card changes size: another density, a web font that arrives late
     (remeasureAllGrids and the font listener below).

   Selection, keyboard focus and edit mode do not change a unit's size, and a
   change of state arrives as a replaced card. A unit moved within or between
   chunks of one width keeps its record. Anything else that resizes a unit in
   place has to call unitResized. */
var _gridColSpan2 = 400;  /* height threshold for 2-column span */
var _gridColSpan3 = 700;  /* height threshold for 3-column span */
var _gridShrinkMin = 0.25; /* card must shrink ≥25% to keep wider span */

var _measuredAttr = 'data-measured-width';

function layoutGrid(chunk) {
    var width = String(chunk.clientWidth);
    var stale = Array.from(chunk.children).filter(function(unit) {
        return unit.getAttribute(_measuredAttr) !== width;
    });
    if (stale.length === 0) return;
    /* Before measuring: the interlock hands its pinned units back. */
    chunkChanged(chunk);
    _measureUnits(chunk, stale);
    stale.forEach(function(unit) {
        unit.setAttribute(_measuredAttr, width);
    });
}

function forgetMeasurement(unit) {
    unit.removeAttribute(_measuredAttr);
}

/* Give each of *units*, all in *chunk*, the spans its content needs: the rows
   for its height in one column, or, if it is tall and gets at least
   _gridShrinkMin shorter across two or three columns, those columns and the
   rows for the height it has there. Heights are read in two rounds with the
   style changes between them, so the browser lays the chunk out twice
   whatever the number of units.

   The row height and the gap are the stylesheet's, and the gap is another in
   each density: n rows are n * row + (n - 1) * gap high, and a unit gets the
   fewest that hold it. */
function _measureUnits(chunk, units) {
    units.forEach(function(unit) {
        unit.style.gridRow = '';
        unit.style.gridColumn = '';
    });
    /* A span wider than the grid would add a column of whatever width is
       left over, and cards would be placed in it. */
    var grid = getComputedStyle(chunk);
    var columns = grid.gridTemplateColumns.split(' ').length;
    var gap = parseFloat(grid.rowGap);
    var pitch = parseFloat(grid.gridAutoRows) + gap;
    var measured = units.map(function(unit) {
        var height = unit.scrollHeight;
        var wanted = height > _gridColSpan3 ? 3 : height > _gridColSpan2 ? 2 : 1;
        return { unit: unit, height: height, columns: Math.min(wanted, columns) };
    });
    var widened = measured.filter(function(m) { return m.columns > 1; });
    widened.forEach(function(m) {
        m.unit.style.gridColumn = 'span ' + m.columns;
    });
    widened.forEach(function(m) {
        m.wideHeight = m.unit.scrollHeight;
    });
    measured.forEach(function(m) {
        var height = m.height;
        if (m.columns > 1) {
            if ((m.height - m.wideHeight) / m.height < _gridShrinkMin) {
                /* Widening didn't help — content is just text-tall, revert */
                m.unit.style.gridColumn = '';
            } else {
                height = m.wideHeight;
            }
        }
        m.unit.style.gridRow = 'span ' + Math.ceil((height + gap) / pitch);
    });
}

function layoutAllGrids() {
    document.querySelectorAll('.card-chunk').forEach(layoutGrid);
}

/* Lay out every chunk after a change that leaves none as it was. */
function _relayoutAllGrids() {
    chunksRemeasured();
    layoutAllGrids();
}

/* Every card changed size. */
function remeasureAllGrids() {
    document.querySelectorAll('.card-chunk > *').forEach(forgetMeasurement);
    _relayoutAllGrids();
}

function _unitOf(el) {
    return el.closest('.card-chunk > *');
}

/* Run layout after images load (they change card height) */
function layoutGridOnImages(container) {
    var imgs = container.querySelectorAll('img');
    if (imgs.length === 0) return;
    var remaining = imgs.length;
    function onLoad(e) {
        var unit = _unitOf(e.target);
        if (unit) forgetMeasurement(unit);
        remaining--;
        if (remaining <= 0) layoutGrid(container);
    }
    imgs.forEach(function(img) {
        if (img.complete) { remaining--; }
        else { img.addEventListener('load', onLoad); img.addEventListener('error', onLoad); }
    });
    if (remaining <= 0) return; /* all already loaded */
}

function relayoutChunk(chunk) {
    layoutGrid(chunk);
    layoutGridOnImages(chunk);
}

/* Something inside a unit (*el*) changed the unit's height. */
function unitResized(el) {
    var unit = _unitOf(el);
    if (!unit) return;
    forgetMeasurement(unit);
    relayoutChunk(unit.parentNode);
}

/* Initial layout */
layoutAllGrids();
document.querySelectorAll('.card-chunk').forEach(layoutGridOnImages);

/* Every chunk's width follows the page's, and that follows the window alone:
   the page keeps the room of its scrollbar (tray.css), so one that comes or
   goes changes no width. Measuring every card is too much for each step of a
   window being dragged, and waits until the width has been still for
   _widthSettle ms; spacers for columns that are gone cannot wait, and the
   interlocks are dropped at once. A window that only changes height changes
   no chunk, and nothing happens. */
var _widthSettle = 100;  /* ms */
var _pageWidth = document.documentElement.offsetWidth;
var _widthTimer = null;
window.addEventListener('resize', function() {
    var width = document.documentElement.offsetWidth;
    if (width === _pageWidth) return;
    _pageWidth = width;
    dropInterlocks();
    clearTimeout(_widthTimer);
    _widthTimer = setTimeout(_relayoutAllGrids, _widthSettle);
});
/* A card's own styling can name a font file, which arrives after the card was
   measured in the fallback font. Placeholders show no card text, and a large
   deck has tens of thousands of them. */
document.fonts.addEventListener('loadingdone', function() {
    document.querySelectorAll('.card-chunk > :not(.card-placeholder)').forEach(forgetMeasurement);
    _relayoutAllGrids();
});
