/* ── Unit order: the ids of every deck's units, in render order ──
   A unit is what one grid cell or table row stands for (a card, a note group
   or an image-occlusion group), named by its lead card id. This file holds,
   for each unit container (a deck's .deck-cards, or the table body), the ids
   of its units in order. These lists, not the nodes, say which units the page
   has and how they follow each other: stepping through the overlay, range and
   select-all, and left/right focus read them, and so work the same for a unit
   whose node is a placeholder or is not in the document at all.

   The contract:
   - Python sends a container's ids with the container, in `data-units`
     (comma-separated). adoptUnitLists() takes them over when the container
     enters the page and empties the attribute, which stays as the mark of a
     unit container. A container that arrives without it (a deferred section)
     has no units until its replacement arrives.
   - After that, membership and order change only through forgetUnit() and
     moveUnitId(). Filling or replacing a unit keeps its id, and chunks
     (55_chunks.js) are layout: neither touches a list.
   - Page order is the containers in document order, each with its list. A
     container inside a collapsed section is not visible.
   - Ids are strings.

   unitEl() and _detailUnits() are for what needs a node (marking one,
   geometry); they only see units that are in the document. A node is found by
   its element id, see shapeEl(). */
var _unitLists = new WeakMap();  /* container element → its unit ids */

/* Take over the ids of the unit containers in *root* (itself included), which
   has just entered the page. */
function adoptUnitLists(root) {
    var containers = Array.from(root.querySelectorAll('[data-units]'));
    if (root.matches && root.matches('[data-units]')) containers.push(root);
    containers.forEach(function(container) {
        var ids = container.getAttribute('data-units');
        _unitLists.set(container, ids ? ids.split(',') : []);
        container.setAttribute('data-units', '');
    });
}
adoptUnitLists(document);

function _unitContainers(visibleOnly) {
    var all = Array.from(document.querySelectorAll('[data-units]'));
    if (!visibleOnly) return all;
    return all.filter(function(container) {
        return !container.closest('.deck-body.collapsed');
    });
}

/* Every unit id in page order; with *visibleOnly*, without the units of
   collapsed sections. */
function unitIds(visibleOnly) {
    return Array.prototype.concat.apply([], _unitContainers(visibleOnly).map(
        function(container) { return _unitLists.get(container); }));
}

function hasUnit(id, visibleOnly) {
    return unitIds(visibleOnly).indexOf(String(id)) !== -1;
}

/* The id *dir* places after (or, negative, before) *id*, or null. */
function unitStep(id, dir, visibleOnly) {
    var ids = unitIds(visibleOnly);
    var at = ids.indexOf(String(id));
    if (at < 0 || at + dir < 0 || at + dir >= ids.length) return null;
    return ids[at + dir];
}

/* The ids from *a* to *b* in page order, both included and in either
   direction, or null when one of them is not a unit. */
function unitRange(a, b) {
    var ids = unitIds(false);
    var from = ids.indexOf(String(a)), to = ids.indexOf(String(b));
    if (from < 0 || to < 0) return null;
    return ids.slice(Math.min(from, to), Math.max(from, to) + 1);
}

/* Drop *id* from the page's units; returns whether it was one. */
function forgetUnit(id) {
    return _unitContainers(false).some(function(container) {
        var ids = _unitLists.get(container);
        var at = ids.indexOf(String(id));
        if (at !== -1) ids.splice(at, 1);
        return at !== -1;
    });
}

/* Move unit *id* into *target* (a unit container), ahead of the first of
   *afterIds* that *target* holds, or to its end. Returns the id it now
   precedes, null at the end, or false, with nothing changed, when *id* is
   not a unit of this page or *target* not one of its containers. */
function moveUnitId(id, target, afterIds) {
    var ids = _unitLists.get(target);
    if (!ids || !forgetUnit(id)) return false;
    var at = -1;
    for (var i = 0; i < afterIds.length && at < 0; i++) {
        at = ids.indexOf(String(afterIds[i]));
    }
    if (at < 0) at = ids.length;
    ids.splice(at, 0, String(id));
    return at + 1 < ids.length ? ids[at + 1] : null;
}

/* ── Units as nodes ── */

var _unitSelector = '.card-frame[data-cid], .note-group[data-group-lead], '
    + '.card-placeholder[data-lazy], .card-row[data-cid]';

function _unitDetailId(el) {
    return el.getAttribute('data-cid') || el.getAttribute('data-group-lead')
        || el.getAttribute('data-lazy');
}

/* The unit nodes in *root* (default: the page), in document order: loaded
   cards/groups and lazy placeholders (whose data-lazy key is the unit id).
   Inner cards of an expanded note group are not units. */
function _detailUnits(root) {
    return Array.prototype.filter.call(
        (root || document).querySelectorAll(_unitSelector),
        function(el) { return !el.closest('.note-cards-body'); }
    );
}

/* The node of *shape* that stands for *id*, or null while there is none.
   Python gives every such node an element id made of the two: "card" for a
   card frame or table row (data-cid), "group" for a note group
   (data-group-lead), "lazy" for a placeholder (data-lazy). The browser keeps
   its own index of element ids, so this is the one way from an id to a node:
   it costs the same on a page of any size, needs no upkeep when nodes are
   filled, replaced, moved or removed, and answers null for a unit that has
   no node. A selector over the document walks every node of the page. */
function shapeEl(shape, id) {
    return document.getElementById(shape + '-' + id);
}

/* The node of unit *id*, or null while it has none. */
function unitEl(id) {
    var el = shapeEl('group', id) || shapeEl('lazy', id) || shapeEl('card', id);
    return el && !el.closest('.note-cards-body') ? el : null;
}

/* Scroll unit *id* to the middle of the view; returns its node, or null
   while it has none. The one way to bring a unit into view by its id: what
   decides whether a unit has a node (chunks, today always in the document)
   only has to make this function give it one. */
function scrollToUnit(id) {
    var el = unitEl(id);
    if (el) el.scrollIntoView({block: 'center'});
    return el;
}
