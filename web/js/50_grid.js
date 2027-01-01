/* ── Grid layout: measure cards and set row/column spans ──
   Every .card-chunk is a grid of its own; the functions here take one chunk
   and never touch another. */
var _gridRowH = 10;   /* matches grid-auto-rows */
var _gridGap  = 14;   /* matches gap */
var _gridColSpan2 = 400;  /* height threshold for 2-column span */
var _gridColSpan3 = 700;  /* height threshold for 3-column span */
var _gridShrinkMin = 0.25; /* card must shrink ≥25% to keep wider span */

function layoutGrid(chunk) {
    _measureUnits(chunk, Array.from(chunk.children));
}

/* Give each of *units*, all in *chunk*, the spans its content needs: the rows
   for its height in one column, or, if it is tall and gets at least
   _gridShrinkMin shorter across two or three columns, those columns and the
   rows for the height it has there. Heights are read in two rounds with the
   style changes between them, so the browser lays the chunk out twice
   whatever the number of units. */
function _measureUnits(chunk, units) {
    units.forEach(function(unit) {
        unit.style.gridRow = '';
        unit.style.gridColumn = '';
    });
    /* A span wider than the grid would add a column of whatever width is
       left over, and cards would be placed in it. */
    var columns = getComputedStyle(chunk).gridTemplateColumns.split(' ').length;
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
        m.unit.style.gridRow = 'span ' + Math.ceil((height + _gridGap) / (_gridRowH + _gridGap));
    });
}

function layoutAllGrids() {
    document.querySelectorAll('.card-chunk').forEach(layoutGrid);
}

/* Run layout after images load (they change card height) */
function layoutGridOnImages(container) {
    var imgs = container.querySelectorAll('img');
    if (imgs.length === 0) return;
    var remaining = imgs.length;
    function onLoad() {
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
    var chunk = el.closest('.card-chunk');
    if (chunk) relayoutChunk(chunk);
}

/* Initial layout + resize handler */
layoutAllGrids();
document.querySelectorAll('.card-chunk').forEach(layoutGridOnImages);
var _resizeTimer = null;
window.addEventListener('resize', function() {
    clearTimeout(_resizeTimer);
    _resizeTimer = setTimeout(layoutAllGrids, 100);
});
