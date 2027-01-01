/* ── Notetype stylesheets ──
   Card content arrives without its notetype's CSS. The page holds one <style>
   per notetype in #card-sheets, and Python sends a sheet only when the page
   lacks it or the notetype's CSS has changed (tray/page_sheets.py).

   A sheet is confined to its notetype's card sides, the .card-side elements
   that rendering/card_sheets.py marks with the notetype id. Each of those
   sets --cb-notetype, and the sheet's rules sit in a container style query
   for that value. Selectors are left as written, so they keep their
   specificity and may still name an ancestor outside the card, such as
   .nightMode on <body>. */
function setCardSheets(sheets) {
    var holder = document.getElementById('card-sheets');
    for (var mid in sheets) {
        var style = holder.querySelector('style[data-notetype="' + mid + '"]');
        if (!style) {
            style = document.createElement('style');
            style.setAttribute('data-notetype', mid);
            /* Notetype-id order, whichever cards were shown first: @font-face
               and @keyframes stay global, so order still decides which sheet
               wins where two define one name. */
            var later = null;
            for (var i = 0; i < holder.children.length && !later; i++) {
                var other = holder.children[i];
                if (Number(other.getAttribute('data-notetype')) > Number(mid)) later = other;
            }
            holder.insertBefore(style, later);
        }
        style.textContent = scopedSheetText(mid, sheets[mid]);
    }
}

/* Cheap first test for a rule that styles the page itself; a selector that
   only looks like one yields a page rule that matches nothing. */
var _PAGE_SELECTOR = /\b(html|body|root)\b/i;

/* The notetype's CSS, rebuilt to apply inside its own card sides only.

   The text is not wrapped as it stands: a stray "}" would close the wrapper
   and leave the rest of the sheet global, and @import is only valid at the
   top. The browser parses it in a document that is never shown, and the
   result is put together from the rules it found, each written out whole. */
function scopedSheetText(mid, css) {
    var parsed = document.implementation.createHTMLDocument('');
    var raw = parsed.createElement('style');
    raw.textContent = css;
    parsed.head.appendChild(raw);

    var side = '.card-side[data-notetype="' + mid + '"]';
    var first = [], page = [], scoped = [];
    Array.from(raw.sheet.cssRules).forEach(function(rule) {
        if (rule instanceof CSSImportRule || rule instanceof CSSNamespaceRule) {
            first.push(rule.cssText);
            return;
        }
        scoped.push(rule.cssText);
        /* A rule for <html> or <body> has no page of its own to style here.
           It is given to the card side instead, which has no box: what the
           side inherits (fonts, colours, custom properties) reaches the
           content as it would from the page, and the rest has no effect.
           :where() keeps it weaker than any rule for the content itself. */
        if (rule instanceof CSSStyleRule && _PAGE_SELECTOR.test(rule.selectorText)) {
            page.push(':where(:is(html, body):is(' + rule.selectorText + ') ' + side + ')'
                + ' { ' + rule.style.cssText + ' }');
        }
    });
    return first.concat(
        side + ' { --cb-notetype: ' + mid + '; }',
        page,
        '@container style(--cb-notetype: ' + mid + ') {',
        scoped,
        '}'
    ).join('\n');
}

if (window._cardSheets) setCardSheets(_cardSheets);
