/*
 * Anchors: a link beside each heading that has an id.
 *
 * Clicking it sets the address to the heading and copies the address, so it
 * can be pasted. Added with script, so it needs no support from the Markdown
 * and works on every page, and run again after instant navigation.
 */
(function () {
    "use strict";

    const LEVELS = "h2[id], h3[id], h4[id]";

    // The "link" icon from Material Design Icons, on a 24 by 24 grid.
    const CHAIN = "M3.9 12c0-1.71 1.39-3.1 3.1-3.1h4V7H7a5 5 0 0 0-5 5 5 5 0 0 0 5 5h4v-1.9H7c-1.71 0-3.1-1.39-3.1-3.1M8 13h8v-2H8zm9-6h-4v1.9h4c1.71 0 3.1 1.39 3.1 3.1s-1.39 3.1-3.1 3.1h-4V17h4a5 5 0 0 0 5-5 5 5 0 0 0-5-5";

    /**
     * Make the link for a heading.
     *
     * @param {HTMLElement} heading - a heading with an id
     * @returns {HTMLAnchorElement} the link
     */
    function makeLink(heading) {
        const link = document.createElement("a");
        const namespace = "http://www.w3.org/2000/svg";
        const icon = document.createElementNS(namespace, "svg");
        const path = document.createElementNS(namespace, "path");

        link.className = "anchor-link";
        link.href = "#" + heading.id;
        link.title = "Link to this heading";
        link.setAttribute("aria-label", "Link to this heading");
        link.setAttribute("data-no-instant", "");
        icon.setAttribute("viewBox", "0 0 24 24");
        icon.setAttribute("aria-hidden", "true");
        path.setAttribute("d", CHAIN);
        icon.appendChild(path);
        link.appendChild(icon);

        link.addEventListener("click", function () {
            const address = location.origin + location.pathname + location.search + "#" + heading.id;

            if (navigator.clipboard) {
                navigator.clipboard.writeText(address).then(function () {
                    link.dataset.copied = "true";
                    link.title = "Copied";
                    setTimeout(function () {
                        delete link.dataset.copied;
                        link.title = "Link to this heading";
                    }, 1500);
                }, function () {});
            }
        });

        return link;
    }

    /**
     * Add the links to the page.
     */
    function init() {
        const content = document.querySelector(".site-content");

        if (content === null) {
            return;
        }

        for (const heading of content.querySelectorAll(LEVELS)) {
            if (heading.querySelector(".anchor-link") === null) {
                // Before any provenance icon, so the chain comes first.
                heading.insertBefore(makeLink(heading), heading.querySelector(".prov-inline"));
            }
        }
    }

    init();
    document.addEventListener("lablattice:pagechange", init);
})();
