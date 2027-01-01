/* ── Keyboard input: the one place every key binding lives ──

   A single document-level keydown listener dispatches through KEYMAP, a
   declarative table of bindings. Each binding names the contexts it is
   active in, and the `?` cheat-sheet renders straight from the same table,
   so the sheet can never drift from the real bindings.

   Contexts (exactly one active per event, resolved in this order):
     typing  — focus is in an input/textarea/select/contenteditable
     help    — the `?` cheat-sheet is open (swallows everything unbound)
     overlay — the detail overlay is open
     grid    — the default: navigating the card grid

   The grid's focus ring (_kbFocusId) is also owned here: arrows move it,
   Enter/Space/single-key actions act on it, and mouse gestures (opening a
   unit, toggling selection, opening a card menu) keep it in step so the
   two input styles hand off cleanly. Python's menu/bar key-hint badges
   (rendering/frames.py) mirror the single-key bindings below. */

function _keyContext() {
    var t = document.activeElement;
    if (t && (/^(input|textarea|select)$/i.test(t.tagName) || t.isContentEditable)) {
        return 'typing';
    }
    var help = document.getElementById('kb-help');
    if (help && help.classList.contains('open')) return 'help';
    var overlay = document.getElementById('overlay');
    if (overlay && overlay.classList.contains('open')) return 'overlay';
    return 'grid';
}

function _cmd(s) {
    if (typeof pycmd === 'function') pycmd(s);
}

/* Plain single-key match: no Ctrl/Cmd/Alt (Shift is allowed — capitals and
   `?` still count), so browser shortcuts like Ctrl+S stay untouched. */
function _plain(e, keys) {
    if (e.ctrlKey || e.metaKey || e.altKey) return false;
    return keys.indexOf(e.key.length === 1 ? e.key.toLowerCase() : e.key) !== -1;
}

/* Ctrl/Cmd+Alt+letter, as in Anki's browser. Alt can turn e.key into a dead
   key or a symbol (Option+E on a Mac), so the key's position counts too. */
function _ctrlAlt(e, letter) {
    return (e.ctrlKey || e.metaKey) && e.altKey
        && (e.key.toLowerCase() === letter || e.code === 'Key' + letter.toUpperCase());
}

/* Ctrl/Cmd+Shift+letter, as in Anki's browser. */
function _ctrlShift(e, letter) {
    return (e.ctrlKey || e.metaKey) && e.shiftKey && !e.altKey
        && e.key.toLowerCase() === letter;
}

function _escapeAction() {
    /* One cascade, nearest layer first: help sheet → step out of an edit
       field → close the overlay → clear the focus ring and selection. */
    var help = document.getElementById('kb-help');
    if (help && help.classList.contains('open')) {
        toggleKbHelp(false);
        return;
    }
    var overlay = document.getElementById('overlay');
    var overlayOpen = overlay && overlay.classList.contains('open');
    var focused = document.activeElement;
    if (overlayOpen && focused && focused.classList
            && focused.classList.contains('edit-field')) {
        focused.blur();  /* second Esc closes */
        return;
    }
    if (overlayOpen) {
        closeOverlay();
        return;
    }
    _kbSetFocus(null);
    clearSelection();
}

function _kbBulk(action) {
    /* Single-key actions route through the bulk bridge path so Python
       expands group leads, exactly like the selection bar. An active
       selection is the target (the focused unit is just the toggle cue);
       otherwise the focused unit alone. */
    var el = _kbFocusedEl();
    if (!el) return;
    var ids = (typeof _selected !== 'undefined' && _selected.size > 0)
        ? Array.from(_selected).join(',')
        : _unitDetailId(el);
    if (action === 'suspend') {
        action = el.classList.contains('suspended') ? 'unsuspend' : 'suspend';
    } else if (action === 'bury') {
        action = el.classList.contains('buried') ? 'unbury' : 'bury';
    }
    _cmd('bulk:' + action + ':' + ids);
}

/* Binding fields:
     hint     display string for the cheat-sheet (and doc for badge hints)
     desc     cheat-sheet description; omit to hide a row
     ctx      contexts the binding is active in
     edit     true → edit mode only (silently swallowed in view mode)
     match(e) key predicate
     prevent  call e.preventDefault() before running
     run(e)   the action */
var KEYMAP = [
    {hint: 'Esc', desc: 'Close / clear', ctx: ['typing', 'help', 'overlay', 'grid'],
     match: function(e) { return e.key === 'Escape'; },
     run: _escapeAction},

    {hint: 'Ctrl+F or /', desc: 'Search', ctx: ['grid', 'overlay'],
     match: function(e) {
         return ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'f')
             || _plain(e, ['/']);
     },
     prevent: true,
     run: function() { _cmd('focus_search:1'); }},

    /* The search is the Qt toolbar's, so the viewer opens the dialog; with
       Alt the search becomes the deck's second filter, as in Anki. */
    {hint: 'Ctrl+G', desc: 'Filtered deck from the search (+Alt: as its second filter)', ctx: ['grid'],
     match: function(e) {
         return (e.ctrlKey || e.metaKey) && !e.shiftKey
             && (e.key.toLowerCase() === 'g' || e.code === 'KeyG');
     },
     prevent: true,
     run: function(e) { _cmd('filtered_deck:' + (e.altKey ? 2 : 1)); }},

    {hint: '← → ↑ ↓', desc: 'Move focus', ctx: ['grid'],
     match: function(e) {
         return _plain(e, ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown']);
     },
     prevent: true,
     run: function(e) {
         if (e.key === 'ArrowLeft') _kbMove(-1, 0);
         else if (e.key === 'ArrowRight') _kbMove(1, 0);
         else if (e.key === 'ArrowUp') _kbMove(0, -1);
         else _kbMove(0, 1);
     }},

    {hint: 'Enter', desc: 'Open detail', ctx: ['grid'],
     match: function(e) { return _plain(e, ['Enter']); },
     run: function(e) {
         var id = _kbFocused();
         if (id === null) return;
         e.preventDefault();
         /* Python shows the detail kind the id stands for: a note group's
            lead gets the note detail. */
         _cmd('card_detail:' + id);
     }},

    {hint: 'Space', desc: 'Select / deselect', ctx: ['grid'], edit: true,
     match: function(e) { return _plain(e, [' ']); },
     run: function(e) {
         var el = _kbFocusedEl();
         if (!el) return;
         e.preventDefault();
         toggleSelect(el);
     }},

    {hint: 'Ctrl+A', desc: 'Select all visible', ctx: ['grid'], edit: true,
     match: function(e) {
         return (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'a';
     },
     prevent: true,
     run: function() { selectAll(); }},

    {hint: 'Ctrl+Alt+S', desc: 'Invert selection', ctx: ['grid'], edit: true,
     match: function(e) { return _ctrlAlt(e, 's'); },
     prevent: true,
     run: function() { invertSelection(); }},

    {hint: 'S · B', desc: 'Suspend · bury (toggles)', ctx: ['grid'], edit: true,
     match: function(e) { return _plain(e, ['s', 'b']); },
     run: function(e) { _kbBulk(e.key.toLowerCase() === 's' ? 'suspend' : 'bury'); }},

    {hint: '1–7 · 0', desc: 'Flag · clear flag', ctx: ['grid'], edit: true,
     match: function(e) { return _plain(e, ['0', '1', '2', '3', '4', '5', '6', '7']); },
     run: function(e) { _kbBulk('flag_' + e.key); }},

    {hint: 'Ctrl+K', desc: 'Toggle mark', ctx: ['grid'], edit: true,
     match: function(e) {
         return (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k';
     },
     prevent: true,
     run: function() { _kbBulk('toggle_mark'); }},

    {hint: 'Ctrl+Shift+G', desc: 'Grade now', ctx: ['grid'], edit: true,
     match: function(e) { return _ctrlShift(e, 'g'); },
     prevent: true,
     run: function() { _kbBulk('grade_now'); }},

    {hint: 'E', desc: 'Edit card', ctx: ['grid'], edit: true,
     match: function(e) { return _plain(e, ['e']); },
     run: function() {
         var id = _kbFocused();
         if (id !== null) _cmd('edit_card:' + id);
     }},

    {hint: 'Ctrl+Alt+E', desc: 'Create copy of note', ctx: ['grid'], edit: true,
     match: function(e) { return _ctrlAlt(e, 'e'); },
     prevent: true,
     run: function() {
         var id = _kbFocused();
         if (id !== null) _cmd('create_copy:' + id);
     }},

    {hint: 'Ctrl+Shift+E', desc: 'Export notes', ctx: ['grid'], edit: true,
     match: function(e) { return _ctrlShift(e, 'e'); },
     prevent: true,
     run: function() { _kbBulk('export_notes'); }},

    {hint: 'Del', desc: 'Delete', ctx: ['grid'], edit: true,
     match: function(e) { return _plain(e, ['Delete']); },
     run: function() { _kbBulk('delete'); }},

    {hint: '?', desc: 'This help', ctx: ['grid', 'help'],
     match: function(e) { return _plain(e, ['?']); },
     prevent: true,
     run: function() { toggleKbHelp(); }},

    {hint: '← / →', desc: 'Previous / next card (in detail)', ctx: ['overlay'],
     match: function(e) { return _plain(e, ['ArrowLeft', 'ArrowRight']); },
     run: function(e) { overlayNav(e.key === 'ArrowLeft' ? -1 : 1); }},

    {hint: 'Ctrl+Enter', desc: 'Save fields (in detail)', ctx: ['typing', 'overlay'],
     match: function(e) { return (e.ctrlKey || e.metaKey) && e.key === 'Enter'; },
     run: function(e) {
         var overlay = document.getElementById('overlay');
         if (!overlay || !overlay.classList.contains('open') || !_fieldsDirty()) return;
         e.preventDefault();
         saveNoteEdit();
     }},
];

document.addEventListener('keydown', function(e) {
    var ctx = _keyContext();
    for (var i = 0; i < KEYMAP.length; i++) {
        var b = KEYMAP[i];
        if (b.ctx.indexOf(ctx) === -1) continue;
        if (!b.match(e)) continue;
        if (b.edit && !_editMode) return;  /* bound key, read-only mode */
        if (b.prevent) e.preventDefault();
        b.run(e);
        return;
    }
});

/* ── Grid focus ring ── */
var _kbFocusId = null;

/* The focused unit's id while the user can still reach it, else null:
   filtered-out cards are not units of the page, and units inside a collapsed
   section aren't navigable (the same rule as selectAll). */
function _kbFocused() {
    return _kbFocusId !== null && hasUnit(_kbFocusId, true) ? _kbFocusId : null;
}

/* Its node, for the actions that read or mark it. */
function _kbFocusedEl() {
    var id = _kbFocused();
    return id === null ? null : unitEl(id);
}

/* The nodes the ring can be moved to by position. */
function _kbUnits() {
    return _detailUnits().filter(function(el) {
        return !el.closest('.deck-body.collapsed');
    });
}

/* The ring on *el*, or on nothing; the page stays where it is. */
function _kbMark(el) {
    document.querySelectorAll('.kb-focus').forEach(function(f) {
        f.classList.remove('kb-focus');
    });
    _kbFocusId = el ? _unitDetailId(el) : null;
    if (el) el.classList.add('kb-focus');
}
/* The ring moved to *el* by the keyboard, which can be off screen. */
function _kbSetFocus(el) {
    _kbMark(el);
    if (el) el.scrollIntoView({block: 'nearest'});
}

/* ── Reveal: one unit brought into view with the ring on it (Python, when
   the browser opens at a card) ──
   *unitId* is the unit *cardId* belongs to, as far as Python knows it. For a
   deck whose cards are not mounted yet Python cannot know: a card's group is
   worked out when its section is built. The reveal then mounts the section
   and asks again. */
var _revealPending = null;  /* {deck, card} waiting for the deck's cards */
/* The revealed unit, until the user takes over. Cards fill after the page is
   shown and are taller than their placeholders, so the ones above the unit
   push it out of view again; it is put back after each fill. */
var _revealHeld = null;
['wheel', 'mousedown', 'keydown', 'touchstart'].forEach(function(type) {
    document.addEventListener(type, function() { _revealHeld = null; },
        {capture: true, passive: true});
});

/* Called by fillCards, once the filled cards have their size. */
function keepRevealed() {
    if (_revealHeld !== null && !scrollToUnit(_revealHeld)) _revealHeld = null;
}

function revealUnit(deckId, unitId, cardId) {
    var body = document.getElementById('body-' + deckId);
    if (body) expandSectionPath(body);
    var deferred = document.querySelector(
        '.deck-cards.deferred[data-mount="' + deckId + '"]');
    if (deferred) {
        _revealPending = {deck: String(deckId), card: String(cardId)};
        _mountObserver.unobserve(deferred);  /* one request, this one */
        _requestMount(deferred);
        return;
    }
    var el = scrollToUnit(unitId);
    if (!el) return;
    _kbSetFocus(el);
    _revealHeld = String(unitId);
}

/* Called by mountSection: *deckId*'s cards are in the page now. */
function _revealMounted(deckId) {
    if (!_revealPending || _revealPending.deck !== String(deckId)) return;
    var card = _revealPending.card;
    _revealPending = null;
    _cmd('reveal_card:' + card);
}

/* Mouse gestures keep the ring in step so keyboard actions always target
   the unit the user last touched: called from expandCard/expandNoteGroup,
   toggleSelect and toggleMenu. Inner cards of a note group aren't units.
   The unit is under the pointer, so the page must not move: a unit partly
   off screen would be scrolled away from the click. */
function _kbFollowGesture(el) {
    var unit = el && el.closest
        ? el.closest(_unitSelector) : null;
    if (unit && unit.closest('.note-cards-body')) {
        /* An inner card of an expanded note group isn't a unit — focus the
           enclosing group instead. */
        unit = unit.closest('.note-group[data-group-lead]');
    }
    if (unit) _kbMark(unit);
}

/* After a targeted DOM rebuild the focused element is a fresh node — re-mark
   it (mirrors _reapplySelection; called from fillCards/_swapUnit/
   replaceSection). *root* may itself be the focused unit. */
function _reapplyKbFocus(root) {
    if (_kbFocusId === null || !root || !root.querySelectorAll) return;
    var els = [root].concat(Array.prototype.slice.call(
        root.querySelectorAll('[data-cid], [data-group-lead], [data-lazy]')));
    els.forEach(function(el) {
        if (!el.closest || el.closest('.note-cards-body')) return;
        if (_unitDetailId(el) == _kbFocusId) el.classList.add('kb-focus');
    });
}

function _kbMove(dx, dy) {
    var focused = _kbFocused();
    if (focused !== null && dx) {
        /* Left/right follow the unit order. The ring and the scroll need the
           neighbour's node. */
        var next = unitStep(focused, dx, true);
        var nextEl = next === null ? null : unitEl(next);
        if (nextEl) _kbSetFocus(nextEl);
        return;
    }
    /* The rest goes by position on screen, which only nodes have. */
    var units = _kbUnits();
    if (!units.length) return;
    var cur = focused === null ? null : unitEl(focused);
    if (!cur) {
        /* No ring yet (or its unit vanished): start at the first unit in or
           below the viewport. */
        for (var i = 0; i < units.length; i++) {
            if (units[i].getBoundingClientRect().bottom > 0) {
                _kbSetFocus(units[i]);
                return;
            }
        }
        _kbSetFocus(units[0]);
        return;
    }
    /* Vertical: nearest unit whose centre lies in the travel direction —
       the variable-width grid has no fixed columns to index into, so use
       geometry (horizontal drift is penalised so the ring tracks the same
       visual column where one exists). */
    var r = cur.getBoundingClientRect();
    var cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    var best = null, bestScore = Infinity;
    units.forEach(function(el) {
        if (el === cur) return;
        var b = el.getBoundingClientRect();
        var ex = b.left + b.width / 2, ey = b.top + b.height / 2;
        var vy = (ey - cy) * dy;  /* progress along the travel direction */
        if (vy <= 1) return;
        var score = vy * vy + (ex - cx) * (ex - cx) * 4;
        if (score < bestScore) { bestScore = score; best = el; }
    });
    if (best) _kbSetFocus(best);
}

/* ── Shortcut cheat-sheet (?) — rendered from KEYMAP ── */
function toggleKbHelp(show) {
    var el = document.getElementById('kb-help');
    if (!el) {
        el = document.createElement('div');
        el.id = 'kb-help';
        var rows = KEYMAP.filter(function(b) { return b.desc; }).map(function(b) {
            return '<tr><td><kbd>' + b.hint + '</kbd></td><td>' + b.desc + '</td></tr>';
        }).join('');
        el.innerHTML = '<div class="kb-card"><h3>Keyboard shortcuts</h3>' +
            '<table>' + rows + '</table></div>';
        el.addEventListener('click', function() { toggleKbHelp(false); });
        document.body.appendChild(el);
    }
    var on = (typeof show === 'boolean') ? show : !el.classList.contains('open');
    el.classList.toggle('open', on);
}
