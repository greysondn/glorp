/*
 * Instant navigation.
 *
 * Follows internal links by fetching the page and swapping in its
 * `.site-body` (the navigation, the content and the contents pane), keeping
 * the header, the scripts and the page's state. The next page is fetched when
 * a link is hovered or focused, so a click often finds it already loaded.
 *
 * After each swap it fires `lablattice:pagechange` on the document, and the
 * other features set themselves up again for the new content. Anything that
 * goes wrong falls back to an ordinary page load.
 */
(function () {
    "use strict";

    // Pages already requested, by address, so a hover and a click share one fetch.
    const pages = new Map();

    // Counts navigations, so an answer that arrives late can be ignored.
    let ticket = 0;

    // The address the page's outer parts (header, footer) were rendered for.
    // They are not swapped, so their relative links stay relative to it.
    const shellAddress = window.location.href;

    /**
     * Work out where a link really goes. A relative address is relative to
     * the page its markup came from, which is the current page for what a
     * swap replaced and the first page for everything else, and the browser
     * only knows the current one.
     *
     * @param {Element} anchor the link
     * @returns {URL} the address the link was written for
     */
    function targetOf(anchor) {
        let base = shellAddress;

        if (anchor.closest(".site-body, [data-instant-swap]") !== null) {
            base = window.location.href;
        }

        return new URL(anchor.getAttribute("href"), base);
    }

    /**
     * Find this site's root, from the address the page names.
     *
     * @returns {URL} the root, ending in a slash
     */
    function siteRoot() {
        const body = document.querySelector(".site-body");
        let base = ".";

        if ((body !== null) && (body.dataset.base)) {
            base = body.dataset.base;
        }

        return new URL(base.replace(/\/?$/, "/"), window.location.href);
    }

    /**
     * Tell whether a click on a link should be handled here.
     *
     * @param {Element} anchor the link
     * @param {URL} url where the link goes
     * @param {MouseEvent} event the click, or null when only checking
     * @returns {boolean} true for a plain click on a link to another page of
     *          this site
     */
    function isInstantLink(anchor, url, event) {
        const last = url.pathname.split("/").pop();
        let ret = false;

        // Only pages of this site: a link to another site on the same host
        // (a parent site, another version) has other assets and a layout
        // this script knows nothing about.
        ret = (
            (url.origin === window.location.origin) &&
            (url.pathname.startsWith(siteRoot().pathname)) &&
            (!anchor.hasAttribute("target")) &&
            (!anchor.hasAttribute("download")) &&
            (!anchor.hasAttribute("data-no-instant")) &&
            ((last === "") || (last.endsWith(".html")) || (!last.includes("."))) &&
            ((url.pathname !== window.location.pathname) || (url.search !== window.location.search))
        );

        if ((ret) && (event !== null)) {
            ret = (
                (event.button === 0) &&
                (!event.metaKey) &&
                (!event.ctrlKey) &&
                (!event.shiftKey) &&
                (!event.altKey)
            );
        }

        return ret;
    }

    /**
     * Get a page's HTML, once.
     *
     * @param {string} address the page's address
     * @returns {Promise<string>} its HTML; rejects when it is not a page
     */
    function fetchPage(address) {
        if (!pages.has(address)) {
            pages.set(address, fetch(address).then(function (reply) {
                const type = reply.headers.get("Content-Type") || "";

                if ((!reply.ok) || (!type.includes("text/html"))) {
                    throw new Error("Not a page: " + address);
                }

                return reply.text();
            }));

            // A failure should not stay cached.
            pages.get(address).catch(function () {
                pages.delete(address);
            });
        }

        return pages.get(address);
    }

    // Stylesheets and scripts the page has, by full address. They are noted
    // before the first move, because after it the address of a relative
    // `src` or `href` is worked out against the new page and no longer matches
    // what the new page asks for, so a script already running looked missing.
    const known = new Set();
    let noted = false;

    /**
     * Note the stylesheets and scripts the page was loaded with. It does
     * nothing after the first time.
     */
    function noteAssets() {
        if (!noted) {
            for (const link of document.head.querySelectorAll("link[rel=stylesheet]")) {
                known.add(link.href);
            }

            for (const script of document.querySelectorAll("script[src]")) {
                known.add(script.src);
            }

            noted = true;
        }
    }

    /**
     * Load any stylesheet or script the new page has that this one lacks.
     *
     * @param {Document} next the new page
     * @param {string} address the new page's address, which its relative
     *        addresses are relative to
     */
    function loadMissingAssets(next, address) {
        for (const link of next.head.querySelectorAll("link[rel=stylesheet]")) {
            const href = new URL(link.getAttribute("href"), address).href;

            if (!known.has(href)) {
                const added = document.createElement("link");

                added.rel = "stylesheet";
                added.href = href;
                document.head.appendChild(added);
                known.add(href);
            }
        }

        for (const script of next.querySelectorAll("script[src]")) {
            const src = new URL(script.getAttribute("src"), address).href;

            if (!known.has(src)) {
                const added = document.createElement("script");

                added.src = src;
                document.body.appendChild(added);
                known.add(src);
            }
        }
    }

    /**
     * Take the address off every link in a part of the page that a swap is
     * removing. A press that began on one of them can still end as a click on
     * it after it is gone, and the browser would follow its relative address
     * from the new page (`how/` becomes `how/how/`). Without an address the
     * click does nothing.
     *
     * @param {Element} removed the part being replaced
     */
    function retire(removed) {
        for (const anchor of removed.querySelectorAll("a[href]")) {
            anchor.removeAttribute("href");
        }
    }

    /**
     * Put a fetched page on screen.
     *
     * @param {string} html the new page's HTML
     * @param {string} address the new page's address
     * @returns {boolean} false when the page has no `.site-body`
     */
    function swapIn(html, address) {
        const next = new DOMParser().parseFromString(html, "text/html");
        const body = document.querySelector(".site-body");
        const incoming = next.querySelector(".site-body");
        let ret = false;

        if ((body !== null) && (incoming !== null)) {
            document.title = next.title;
            document.body.className = next.body.className;
            retire(body);
            body.replaceWith(document.adoptNode(incoming));

            // Parts of the page outside `.site-body` that depend on the page
            // (such as which tab is open) mark themselves for a refresh.
            for (const fresh of next.querySelectorAll("[data-instant-swap]")) {
                const old = document.querySelector('[data-instant-swap="' + fresh.dataset.instantSwap + '"]');

                if (old !== null) {
                    retire(old);
                    old.replaceWith(document.adoptNode(fresh));
                }
            }

            loadMissingAssets(next, address);
            ret = true;
        }

        return ret;
    }

    /**
     * Go to a page without reloading.
     *
     * @param {string} address the page to go to
     * @param {boolean} push whether to add a history entry (false for the
     *        back and forward buttons)
     * @param {number} scrollTo where to scroll to for history moves
     */
    function go(address, push, scrollTo) {
        const mine = ++ticket;

        noteAssets();

        fetchPage(address).then(function (html) {
            if (mine === ticket) {
                const url = new URL(address, window.location.href);

                // Remember where the visitor was, then move the address
                // first, so the new content's relative links resolve.
                window.history.replaceState({y: window.scrollY}, "");

                if (push) {
                    window.history.pushState({y: 0}, "", url.href);
                }

                if (swapIn(html, url.href)) {
                    document.dispatchEvent(new CustomEvent("lablattice:pagechange"));
                    scrollAfterSwap(url, scrollTo);
                } else {
                    window.location.assign(url.href);
                }
            }
        }).catch(function () {
            window.location.assign(address);
        });
    }

    /**
     * Put the scroll position where it belongs after a swap.
     *
     * @param {URL} url the new page's address
     * @param {number} scrollTo a position to return to, or 0
     */
    function scrollAfterSwap(url, scrollTo) {
        const target = document.getElementById(decodeURIComponent(url.hash.slice(1)));

        if (scrollTo > 0) {
            window.scrollTo(0, scrollTo);
        } else if ((url.hash !== "") && (target !== null)) {
            target.scrollIntoView();
        } else {
            window.scrollTo(0, 0);
        }
    }

    /**
     * Set up the behavior.
     */
    function main() {
        if ((window.fetch !== undefined) && (window.history.pushState !== undefined)) {
            window.history.scrollRestoration = "manual";

            document.addEventListener("click", function (event) {
                const anchor = event.target.closest("a[href]");

                if (anchor !== null) {
                    const url = targetOf(anchor);

                    if (isInstantLink(anchor, url, event)) {
                        event.preventDefault();
                        go(url.href, true, 0);
                    } else if ((url.href !== anchor.href) && (!anchor.hasAttribute("target")) && (event.button === 0)) {
                        // The browser would resolve the link against the
                        // wrong page, so send it where it was meant to go.
                        event.preventDefault();
                        window.location.assign(url.href);
                    }
                }
            });

            // Start fetching as soon as a link is pointed at.
            const prefetch = function (event) {
                const anchor = event.target.closest("a[href]");

                if (anchor !== null) {
                    const url = targetOf(anchor);

                    if (isInstantLink(anchor, url, null)) {
                        fetchPage(url.href).catch(function () {});
                    }
                }
            };

            document.addEventListener("mouseover", prefetch);
            document.addEventListener("focusin", prefetch);

            window.addEventListener("popstate", function (event) {
                let y = 0;

                if ((event.state !== null) && (event.state.y !== undefined)) {
                    y = event.state.y;
                }

                go(window.location.href, false, y);
            });
        }
    }

    main();
})();
