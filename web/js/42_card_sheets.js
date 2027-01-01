/* ── Notetype stylesheets ──
   Card content arrives without its notetype's CSS. The page holds one <style>
   per notetype in #card-sheets, and Python sends a sheet only when the page
   lacks it or the notetype's CSS has changed (tray/page_sheets.py). */
function setCardSheets(sheets) {
    var holder = document.getElementById('card-sheets');
    for (var mid in sheets) {
        var style = holder.querySelector('style[data-notetype="' + mid + '"]');
        if (!style) {
            style = document.createElement('style');
            style.setAttribute('data-notetype', mid);
            /* Notetype-id order, as in the page markup: the sheets are not
               scoped, so their order decides which wins where two disagree. */
            var later = null;
            for (var i = 0; i < holder.children.length && !later; i++) {
                var other = holder.children[i];
                if (Number(other.getAttribute('data-notetype')) > Number(mid)) later = other;
            }
            holder.insertBefore(style, later);
        }
        style.textContent = sheets[mid];
    }
}
