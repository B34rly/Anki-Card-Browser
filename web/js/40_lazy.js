/* ── Lazy loading via IntersectionObserver ── */
var _lazyPending = new Set();
var _lazySentAt = {};  /* key → epoch-ms of last request (rescue dedup) */
var _lazyAsked = new Set();  /* placeholders asked for and not yet seen gone */
var _lazyTimer = null;
var _lazyObserver = new IntersectionObserver(function(entries) {
    entries.forEach(function(entry) {
        if (entry.isIntersecting) {
            var el = entry.target;
            var key = el.getAttribute('data-lazy');
            if (key) _lazyPending.add(key);
            _lazyAsked.add(el);
            _lazyObserver.unobserve(el);
        }
    });
    if (_lazyPending.size > 0 && !_lazyTimer) {
        _lazyTimer = setTimeout(_flushLazy, 16);
    }
}, { rootMargin: '400px' });

function _flushLazy() {
    _lazyTimer = null;
    if (_lazyPending.size === 0) return;
    /* The Python bridge (pycmd) is connected asynchronously by a QWebChannel
       handshake after page load. A placeholder can scroll into view before
       that — sending would throw and the batch (already unobserved) would
       stay blank forever. Keep the keys and retry instead. */
    if (typeof pycmd !== 'function') {
        _lazyTimer = setTimeout(_flushLazy, 100);
        return;
    }
    var batch = Array.from(_lazyPending).slice(0, 20);
    var now = Date.now();
    batch.forEach(function(k) { _lazyPending.delete(k); _lazySentAt[k] = now; });
    pycmd('lazy_load:' + batch.join(','));
    /* If more remain, schedule next batch */
    if (_lazyPending.size > 0) {
        _lazyTimer = setTimeout(_flushLazy, 50);
    }
}

/* Safety net: re-queue any placeholder that was asked for and is still
   unfilled near the viewport. A lazy_load request or its fillCards response
   can be lost when a re-render races the bridge (e.g. typing in the search box
   replaces the page while a batch is in flight); without this sweep those
   cards stayed blank until a manual refresh. Only the placeholders the
   observer asked for can have lost a request, so the sweep looks at those and
   not at every placeholder of the page. Collapsed sections are skipped — their
   contents are clipped, not visible. Requests are idempotent, so a duplicate
   is harmless. */
setInterval(function() {
    if (typeof pycmd !== 'function') return;
    var queued = false;
    var now = Date.now();
    _lazyAsked.forEach(function(el) {
        /* Filled, removed, or gone with a rebuilt section. */
        if (!el.isConnected) { _lazyAsked.delete(el); return; }
        if (el.closest('.deck-body.collapsed')) return;
        var key = el.getAttribute('data-lazy');
        /* A recent request may legitimately still be in flight — don't
           re-send it (Python answers every request with fillCards or
           removeCard, so anything older really was lost). */
        if (!key || now - (_lazySentAt[key] || 0) < 5000) return;
        var r = el.getBoundingClientRect();
        if (r.bottom > -400 && r.top < window.innerHeight + 400) {
            _lazyPending.add(key);
            queued = true;
        }
    });
    if (queued && !_lazyTimer) _lazyTimer = setTimeout(_flushLazy, 16);
}, 1500);

function fillCards(data) {
    var affectedChunks = new Set();
    for (var key in data) {
        var el = shapeEl('lazy', key);
        if (el) {
            var tmp = document.createElement('div');
            tmp.innerHTML = data[key].trim();
            var card = tmp.firstElementChild;
            if (card) {
                /* Soften the placeholder → content pop (a one-shot CSS
                   animation; the class is inert once it has run). */
                card.classList.add('card-fade-in');
                /* A selected placeholder fills into a selected unit (the
                   data-lazy key IS the unit id). */
                if (typeof _selected !== 'undefined' && _selected.has(key)) {
                    card.classList.add('selected');
                }
                highlightMatches(card);
                _reapplyKbFocus(card);
                el.parentNode.replaceChild(card, el);
                var chunk = card.closest('.card-chunk');
                if (chunk) affectedChunks.add(chunk);
            }
        }
    }
    affectedChunks.forEach(relayoutChunk);
    keepRevealed();
}

function fillNoteCards(gk, html) {
    var body = document.getElementById('note-cards-' + gk);
    if (body) {
        body.innerHTML = html;
        highlightMatches(body);
        unitResized(body);
    }
}

function initLazy() {
    document.querySelectorAll('.card-placeholder[data-lazy]').forEach(function(el) {
        _lazyObserver.observe(el);
    });
}
initLazy();

/* ── Deferred section bodies (huge trees) ──
   Above SECTION_DEFER_LIMIT cards, Python ships every deck's card container
   empty (.deck-cards.deferred, data-mount). When one nears the viewport we
   request the container that replaces it; the mounted cards are the usual
   placeholders, so they lazy-fill through the machinery above. Python keeps
   track of the sections it mounted, and sends a mounted one again when its
   cards changed in a way that no update of single units covers. */
var _mountObserver = new IntersectionObserver(function(entries) {
    entries.forEach(function(entry) {
        if (!entry.isIntersecting) return;
        /* A collapsed body has height 0 but its position can still intersect
           the root margin. Stay observed (don't mount yet) — expanding the
           section changes the target's box and re-fires this callback, so it
           mounts only when actually revealed. Otherwise a heavily-collapsed
           "All decks" tree would mount most sections at once, defeating the
           defer. */
        if (entry.target.closest('.deck-body.collapsed')) return;
        _mountObserver.unobserve(entry.target);
        _requestMount(entry.target);
    });
}, { rootMargin: '600px' });

function _requestMount(el) {
    if (typeof pycmd !== 'function') {  /* bridge still connecting — retry */
        setTimeout(function() { _requestMount(el); }, 150);
        return;
    }
    pycmd('mount_section:' + el.getAttribute('data-mount'));
}

/* The container of deck *did*'s own cards, mounted or not; null for a deck
   without a section on this page. */
function sectionCards(did) {
    var sec = document.querySelector('[data-deck-id="' + did + '"]');
    return sec ? sec.querySelector(':scope > .deck-body > .deck-cards') : null;
}

function mountSection(did, html) {
    var old = sectionCards(did);
    if (!old) return;
    var tmp = document.createElement('div');
    tmp.innerHTML = html;
    var el = tmp.firstElementChild;
    old.replaceWith(el);
    adoptUnitLists(el);
    el.querySelectorAll('.card-chunk').forEach(relayoutChunk);
    highlightMatches(el);
    _reapplySelection(el);
    _reapplyKbFocus(el);
    initLazy();  /* observe the fresh placeholders (re-observing is a no-op) */
    _revealMounted(did);
}

function initSectionMount() {
    document.querySelectorAll('.deck-cards.deferred[data-mount]').forEach(function(el) {
        _mountObserver.observe(el);
    });
}
initSectionMount();
