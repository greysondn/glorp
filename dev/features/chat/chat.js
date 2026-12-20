/*
 * Chat threads after a page swap.
 *
 * `mkdocs-robust-chat` sets itself up when the page loads. After each
 * instant-navigation swap, ask it to set up the new content by calling its
 * `enhance` (which every version has; 0.2.0 also answers a
 * `robustchat:refresh` event). It is safe to ask twice, and does nothing when
 * the plugin is not on the page.
 */
(function () {
    "use strict";

    document.addEventListener("lablattice:pagechange", function () {
        if ((window.robustChat !== undefined) && (typeof window.robustChat.enhance === "function")) {
            window.robustChat.enhance(document);
        }
    });
})();
