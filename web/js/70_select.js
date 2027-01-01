/* ── Multiselect: Ctrl/Cmd-click to select units, bulk actions on the bar ──
   Selection holds unit ids (data-cid or data-group-lead) as strings. While a
   selection exists, plain clicks toggle membership instead of opening the
   detail overlay; Shift-click selects the range from the last toggled unit.
   Ranges and select-all come from the page's unit order (35_units.js), so
   they cover units whatever state their nodes are in.
   Bulk actions send `bulk:<action>:<leads>` — Python expands group leads to
   their members, applies the action, refreshes the units, and calls
   clearSelection(). */
var _selected = new Set();
var _selectAnchor = null;

function _selId(el) {
    /* data-lazy last: a placeholder's key is its unit's lead cid, so
       not-yet-loaded units participate in selection like loaded ones. */
    return el.getAttribute('data-cid') || el.getAttribute('data-group-lead')
        || el.getAttribute('data-lazy');
}

/* Called from expandCard/expandNoteGroup with the click event; returns true
   when the click was consumed as a selection gesture. */
function maybeSelect(ev, el) {
    if (!_editMode) return false;
    if (ev && ev.shiftKey && _selectAnchor !== null) {
        _selectRangeTo(el);
        return true;
    }
    if ((ev && (ev.ctrlKey || ev.metaKey)) || _selected.size > 0) {
        toggleSelect(el);
        return true;
    }
    return false;
}

function toggleSelect(el) {
    var id = _selId(el);
    if (!id) return;
    if (_selected.has(id)) {
        _selected.delete(id);
        el.classList.remove('selected');
    } else {
        _selected.add(id);
        el.classList.add('selected');
    }
    _selectAnchor = id;
    updateSelectionBar();
}

function _selectRangeTo(el) {
    var range = unitRange(_selectAnchor, _selId(el));
    if (!range) { toggleSelect(el); return; }
    range.forEach(function(id) { _selected.add(id); });
    _reapplySelection(document);
    _selectAnchor = _selId(el);
    updateSelectionBar();
}

/* Ctrl/Cmd+A selects every visible unit: filtered-out cards are not units of
   the page, and units inside a collapsed section are skipped so "select all"
   matches what the user can actually see. (.collapsed covers persisted
   collapse, mid-animation collapse, and initial height:0 renders alike.) */
function selectAll() {
    if (!_editMode) return;
    unitIds(true).forEach(function(id) { _selected.add(id); });
    _reapplySelection(document);
    updateSelectionBar();
}
/* Ctrl/Cmd+A is bound in web/js/75_keyboard.js. */

/* Swap selected and unselected among the visible units (the same reach as
   selectAll). With nothing selected this selects them all, as in Anki. */
function invertSelection() {
    if (!_editMode) return;
    _setSelection(unitIds(true).filter(function(id) { return !_selected.has(id); }));
}

/* Ask Python for every card of the selected units' notes; it answers with
   selectUnits(). */
function selectNotes() {
    if (!_editMode || _selected.size === 0) return;
    pycmd('select_notes:' + Array.from(_selected).join(','));
}

/* Add to the selection those of *ids* that are visible units of this page. */
function selectUnits(ids) {
    var visible = new Set(unitIds(true));
    _setSelection(Array.from(_selected).concat(ids.filter(function(id) {
        return visible.has(id);
    })));
}

/* Make *ids* the selection, and the nodes show it. */
function _setSelection(ids) {
    _selected = new Set(ids);
    if (_selectAnchor !== null && !_selected.has(_selectAnchor)) _selectAnchor = null;
    document.querySelectorAll('.selected').forEach(function(el) {
        el.classList.remove('selected');
    });
    _reapplySelection(document);
    updateSelectionBar();
}

function clearSelection() {
    if (!_selected || _selected.size === 0) { updateSelectionBar(); return; }
    _selected.clear();
    _selectAnchor = null;
    document.querySelectorAll('.selected').forEach(function(el) {
        el.classList.remove('selected');
    });
    updateSelectionBar();
}

/* Mark the nodes of selected units inside *root*: after the selection grew
   by ids (a range, select-all), and after a targeted DOM rebuild
   (replaceSection, mountSection), whose fresh nodes arrive unmarked.
   Placeholders count too (a rebuild may collapse a selected card into one). */
function _reapplySelection(root) {
    if (_selected.size === 0) return;
    _detailUnits(root).forEach(function(el) {
        if (_selected.has(_selId(el))) el.classList.add('selected');
    });
}

function updateSelectionBar() {
    var bar = document.getElementById('selection-bar');
    if (!bar) return;
    var n = _selected ? _selected.size : 0;
    bar.classList.toggle('open', n > 0);
    var count = document.getElementById('selection-count');
    if (count) count.textContent = n + ' selected';
    /* Reserve space below the grid so the bar can't cover the last row: the
       bar's height, with its gap to the window's edge on both sides. */
    var gap = parseFloat(getComputedStyle(bar).bottom);
    document.body.style.setProperty(
        '--selection-bar-space', (bar.offsetHeight + 2 * gap) + 'px');
    document.body.classList.toggle('selection-open', n > 0);
}
/* The bar wraps differently at another width. */
window.addEventListener('resize', updateSelectionBar);

function selectionAction(e, action) {
    e.stopPropagation();
    if (!_editMode || _selected.size === 0) return;
    pycmd('bulk:' + action + ':' + Array.from(_selected).join(','));
}
