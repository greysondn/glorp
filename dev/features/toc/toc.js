/*
 * Table of contents behavior.
 *
 * Outlines every heading section that is on screen, as one box around the
 * run of entries, and keeps the contents pane scrolled so that box stays in
 * view. A heading's section runs from that heading to the next heading in
 * the table (or to the end of the page content, for the last one).
 */
(function () {
    "use strict";

    // How far the box keeps from the pane's edge when the pane follows it.
    const FOLLOW_PADDING = 16;

    // The box is drawn slightly outside the entries it surrounds.
    const BOX_MARGIN = 2;

    /**
     * Pair each table entry with the heading it points at.
     *
     * @param {Element} toc the contents pane
     * @returns {Array<{link: Element, heading: Element}>} entries whose
     *          heading exists on the page, in page order
     */
    function collectSections(toc) {
        const ret = [];
        const links = toc.querySelectorAll("a[href^='#']");

        for (const link of links) {
            const id = decodeURIComponent(link.getAttribute("href").slice(1));
            const heading = document.getElementById(id);

            if (heading !== null) {
                ret.push({link: link, heading: heading});
            }
        }

        return ret;
    }

    /**
     * Find which sections overlap the part of the page on screen.
     *
     * @param {Array} sections the pairs from collectSections
     * @param {Element} content the element holding the page content
     * @returns {Array<number>} indexes of the visible sections
     */
    function findVisible(sections, content) {
        const ret = [];
        const viewTop = window.scrollY;
        const viewBottom = viewTop + window.innerHeight;
        const contentBottom = content.getBoundingClientRect().bottom + window.scrollY;

        for (let i = 0; i < sections.length; i++) {
            const top = sections[i].heading.getBoundingClientRect().top + window.scrollY;
            let bottom = contentBottom;

            if ((i + 1) < sections.length) {
                bottom = sections[i + 1].heading.getBoundingClientRect().top + window.scrollY;
            }

            if ((top < viewBottom) && (bottom > viewTop)) {
                ret.push(i);
            }
        }

        return ret;
    }

    /**
     * Draw the box around the visible entries.
     *
     * @param {Element} marker the box element
     * @param {Array} sections the pairs from collectSections
     * @param {Array<number>} visible indexes of the visible sections
     */
    function drawMarker(marker, sections, visible) {
        for (let i = 0; i < sections.length; i++) {
            sections[i].link.classList.toggle("is-visible", visible.includes(i));
        }

        if (visible.length > 0) {
            const first = sections[visible[0]].link;
            const last = sections[visible[visible.length - 1]].link;
            const top = first.offsetTop - BOX_MARGIN;
            const bottom = last.offsetTop + last.offsetHeight + BOX_MARGIN;

            marker.hidden = false;
            marker.style.top = top + "px";
            marker.style.height = (bottom - top) + "px";
        } else {
            marker.hidden = true;
        }
    }

    /**
     * Scroll the contents pane so the box is inside it.
     *
     * @param {Element} toc the contents pane, which scrolls
     * @param {Element} marker the box element
     */
    function followMarker(toc, marker) {
        if (!marker.hidden) {
            const top = marker.offsetTop + marker.offsetParent.offsetTop;
            const bottom = top + marker.offsetHeight;

            if (top < (toc.scrollTop + FOLLOW_PADDING)) {
                toc.scrollTop = top - FOLLOW_PADDING;
            } else if (bottom > (toc.scrollTop + toc.clientHeight - FOLLOW_PADDING)) {
                toc.scrollTop = bottom - toc.clientHeight + FOLLOW_PADDING;
            }
        }
    }

    // Stops the behavior set up for the current page, when there is one.
    let stop = null;

    /**
     * Set up the behavior, if the page has a table of contents. Safe to call
     * again after the page content has been swapped (see the instant
     * navigation feature), which first undoes the earlier setup.
     */
    function init() {
        const toc = document.querySelector(".page-toc");
        let content = null;

        if (stop !== null) {
            stop();
            stop = null;
        }

        // The pane names the page content it follows, so this file doesn't
        // depend on the theme's own markup.
        if (toc !== null) {
            content = document.querySelector(toc.dataset.content);
        }

        if ((toc !== null) && (content !== null)) {
            const marker = toc.querySelector(".toc-marker");
            const sections = collectSections(toc);
            let waiting = false;

            const update = function () {
                waiting = false;

                // On a narrow screen the pane is not displayed, and has no
                // layout to draw in.
                if (toc.getClientRects().length > 0) {
                    const visible = findVisible(sections, content);

                    drawMarker(marker, sections, visible);
                    followMarker(toc, marker);
                }
            };

            // Work once per frame, however many events arrive.
            const schedule = function () {
                if (!waiting) {
                    waiting = true;
                    window.requestAnimationFrame(update);
                }
            };

            window.addEventListener("scroll", schedule, {passive: true});
            window.addEventListener("resize", schedule);
            window.addEventListener("load", schedule);
            stop = function () {
                window.removeEventListener("scroll", schedule);
                window.removeEventListener("resize", schedule);
                window.removeEventListener("load", schedule);
            };
            schedule();
        }
    }

    init();
    document.addEventListener("lablattice:pagechange", init);
})();
