/* ── Search-term highlighting + keyboard access to the search box ──
   _searchPatterns is baked into the page by Python: one regex source per
   plain-text term of the search (core/search.py::highlight_patterns), none
   for a search without any. The terms say where to look, not what Anki
   matched: Anki searches the fields as stored, so a hit inside markup, in a
   field the card does not show or under "ignore accents" gets no mark.
   Highlighting wraps matches in text nodes with <mark class="search-hit">,
   so card markup is never re-parsed or broken; call sites re-run it for
   HTML that arrives after load (lazy fills, targeted replaces). */

var _searchRegex = window._searchPatterns && _searchPatterns.length
    ? new RegExp(_searchPatterns.join('|'), 'gi') : null;

function highlightMatches(root) {
    /* Every caller passes a wrapper (body, a unit frame, a section, a
       note-cards container) — .card-content is always a descendant. */
    if (!_searchRegex || !root) return;
    root.querySelectorAll('.card-content').forEach(_highlightIn);
}

function _highlightIn(container) {
    /* Collect first, then mutate — splitting while walking skips nodes. */
    var walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT, null);
    var nodes = [];
    var n;
    while ((n = walker.nextNode())) nodes.push(n);
    nodes.forEach(function(node) {
        var parent = node.parentNode;
        if (!parent) return;
        /* Already-marked text (re-run after a targeted replace) stays as is. */
        if (parent.classList && parent.classList.contains('search-hit')) return;
        var text = node.nodeValue;
        var frag = null;
        var pos = 0, hit;
        _searchRegex.lastIndex = 0;
        /* Every pattern holds a literal character, so no match is empty. */
        while ((hit = _searchRegex.exec(text))) {
            frag = frag || document.createDocumentFragment();
            if (hit.index > pos) {
                frag.appendChild(document.createTextNode(text.slice(pos, hit.index)));
            }
            var mark = document.createElement('mark');
            mark.className = 'search-hit';
            mark.textContent = hit[0];
            frag.appendChild(mark);
            pos = hit.index + hit[0].length;
        }
        if (!frag) return;
        if (pos < text.length) frag.appendChild(document.createTextNode(text.slice(pos)));
        parent.replaceChild(frag, node);
    });
}

/* Ctrl/Cmd+F and / (bound in web/js/75_keyboard.js) send focus_search: so
   the Qt toolbar focuses the search box; the viewer widget owns the
   matching QShortcut for when Qt has focus. */

/* Initial pass over everything the full render mounted (search mode renders
   matches eagerly, so this covers the common case in one go). */
highlightMatches(document.body);
