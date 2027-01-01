/* ── Chunk upkeep: adding and removing units between Python builds ──
   Python builds every deck's cards as chunks of _chunkUnits units. Units that
   come and go afterwards only touch the chunk they are in: one that grows past
   twice the built size is split in half, one that runs empty is removed. Short
   chunks are not refilled from their neighbours, as that would move cards the
   user did not touch; the next build of the section evens them out. */

/* Put *unit* before *anchor* (a unit in *cards*), or at the end of *cards*
   without one, and lay out the chunks this changed. */
function placeUnit(cards, unit, anchor) {
    var source = unit.closest('.card-chunk');
    var chunk = anchor ? anchor.parentNode
        : cards.lastElementChild || cards.appendChild(_newChunk());
    chunk.insertBefore(unit, anchor);
    var changed = new Set([chunk]);
    if (source && !dropEmptyChunk(source)) changed.add(source);
    if (chunk.childElementCount > 2 * _chunkUnits) changed.add(_splitChunk(chunk));
    /* A unit that moves keeps its measurement: the layout finds nothing to
       measure and reports no change. */
    changed.forEach(chunkChanged);
    changed.forEach(relayoutChunk);
}

/* Remove *chunk* if it holds no units; returns whether it did. */
function dropEmptyChunk(chunk) {
    if (chunk.childElementCount > 0) return false;
    var next = chunk.nextElementSibling;
    chunk.remove();
    if (next) chunkSeamChanged(next);
    return true;
}

function _newChunk() {
    var chunk = document.createElement('div');
    chunk.className = 'card-chunk';
    return chunk;
}

/* Move the second half of *chunk* into a new chunk after it. */
function _splitChunk(chunk) {
    var units = Array.from(chunk.children);
    var rest = _newChunk();
    units.slice(Math.ceil(units.length / 2)).forEach(function(unit) {
        /* Re-attaching an element restarts its animation. */
        unit.classList.remove('card-fade-in');
        rest.appendChild(unit);
    });
    chunk.after(rest);
    return rest;
}
