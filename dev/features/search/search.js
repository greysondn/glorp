/*
 * Search behavior.
 *
 *  - On the search page, runs the query in the `q` address parameter through
 *    the search plugin's worker (which holds the lunr index) and lists the
 *    results with the matches marked.
 *  - On every page, marks the terms named in the `h` address parameter, so a
 *    visitor who arrives from a result sees why it matched.
 *  - On every page, "/" jumps to the search field.
 */
(function () {
    "use strict";

    // How much text a result shows around the first match, in characters.
    const SNIPPET_LENGTH = 180;

    // The most results the page lists.
    const MAX_RESULTS = 50;

    /**
     * Read one parameter from the address.
     *
     * @param {string} name the parameter name
     * @returns {string} its value, or an empty string when it is missing
     */
    function readParam(name) {
        const value = new URLSearchParams(window.location.search).get(name);
        let ret = "";

        if (value !== null) {
            ret = value;
        }

        return ret;
    }

    /**
     * Pull the words to mark out of a query, leaving out lunr's operators.
     *
     * @param {string} query what the visitor typed
     * @returns {Array<string>} lower-case words of two letters or more
     */
    function termsOf(query) {
        const ret = [];
        const words = query.toLowerCase().split(/\s+/);

        for (const word of words) {
            const clean = word.replace(/^[+-]/, "").replace(/^\w+:/, "").replace(/[*~^\d]*$/, "");

            if (clean.length >= 2) {
                ret.push(clean);
            }
        }

        return ret;
    }

    /**
     * Make a pattern that matches any of the terms.
     *
     * @param {Array<string>} terms the words to match
     * @returns {RegExp|null} a case-insensitive pattern, or null with no terms
     */
    function patternOf(terms) {
        let ret = null;

        if (terms.length > 0) {
            const escaped = terms.map(function (term) {
                return term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
            });

            ret = new RegExp("(" + escaped.join("|") + ")", "gi");
        }

        return ret;
    }

    /**
     * Fill an element with text, marking every match.
     *
     * @param {Element} element the element to fill
     * @param {string} text the text to show
     * @param {RegExp|null} pattern what to mark
     */
    function fillMarked(element, text, pattern) {
        let last = 0;

        if (pattern !== null) {
            for (const match of text.matchAll(pattern)) {
                const mark = document.createElement("mark");

                element.appendChild(document.createTextNode(text.slice(last, match.index)));
                mark.className = "search-hit";
                mark.textContent = match[0];
                element.appendChild(mark);
                last = match.index + match[0].length;
            }
        }

        element.appendChild(document.createTextNode(text.slice(last)));
    }

    /**
     * Cut a short piece of text around the first match.
     *
     * @param {string} text a page section's text
     * @param {RegExp|null} pattern what to look for
     * @returns {string} the piece, with "..." where text was cut
     */
    function snippetOf(text, pattern) {
        let start = 0;
        let ret = "";

        if (pattern !== null) {
            const found = text.search(pattern);

            if (found > 40) {
                start = found - 40;
            }
        }

        ret = text.slice(start, start + SNIPPET_LENGTH);

        if (start > 0) {
            ret = "..." + ret;
        }

        if ((start + SNIPPET_LENGTH) < text.length) {
            ret = ret + "...";
        }

        return ret;
    }

    /**
     * Mark the terms in the page's content.
     *
     * @param {Array<string>} terms the words to mark
     */
    function markPage(terms) {
        const content = document.querySelector(".site-content");
        const pattern = patternOf(terms);

        if ((content !== null) && (pattern !== null)) {
            const walker = document.createTreeWalker(content, NodeFilter.SHOW_TEXT);
            const nodes = [];

            while (walker.nextNode()) {
                nodes.push(walker.currentNode);
            }

            for (const node of nodes) {
                if (node.parentElement.closest("script, style, mark, button") === null) {
                    if (node.textContent.search(pattern) >= 0) {
                        const holder = document.createElement("span");

                        fillMarked(holder, node.textContent, pattern);
                        node.replaceWith(...holder.childNodes);
                    }
                }
            }
        }
    }

    /**
     * Build one result entry.
     *
     * @param {object} doc a result from the worker: location, title, text
     * @param {string} query what the visitor typed
     * @param {RegExp|null} pattern what to mark
     * @returns {Element} the entry
     */
    function buildResult(doc, query, pattern) {
        const article = document.createElement("article");
        const heading = document.createElement("h2");
        const link = document.createElement("a");
        const snippet = document.createElement("p");
        const parts = doc.location.split("#");
        let path = parts[0];
        let address = "";

        // The home page's location is empty, and an empty path would
        // mean the search page itself.
        if (path === "") {
            path = "./";
        }

        address = path + "?h=" + encodeURIComponent(query);

        if (parts.length > 1) {
            address = address + "#" + parts[1];
        }

        article.className = "search-result";
        link.href = address;
        link.textContent = doc.title;
        heading.appendChild(link);
        fillMarked(snippet, snippetOf(doc.text, pattern), pattern);
        article.appendChild(heading);
        article.appendChild(snippet);

        return article;
    }

    /**
     * Show the results of a search.
     *
     * @param {Array<object>} docs the worker's results
     * @param {string} query what the visitor typed
     */
    function showResults(docs, query) {
        const list = document.getElementById("search-results");
        const status = document.getElementById("search-status");
        const pattern = patternOf(termsOf(query));

        list.replaceChildren();

        if (docs.length === 0) {
            status.textContent = "No results for \u201c" + query + "\u201d.";
        } else {
            status.textContent = docs.length + " result(s) for \u201c" + query + "\u201d.";

            for (const doc of docs.slice(0, MAX_RESULTS)) {
                list.appendChild(buildResult(doc, query, pattern));
            }
        }
    }

    // The worker running the current search page's query, if any.
    let activeWorker = null;

    /**
     * Run the visitor's query on the search page.
     */
    function startSearchPage() {
        const list = document.getElementById("search-results");
        const input = document.getElementById("search-input");
        const status = document.getElementById("search-status");
        const query = readParam("q").trim();
        let minLength = 3;

        input.value = query;

        if (query !== "") {
            const worker = new Worker(list.dataset.worker);

            if (activeWorker !== null) {
                activeWorker.terminate();
            }

            activeWorker = worker;
            status.textContent = "Searching...";
            worker.postMessage({init: true});

            worker.onmessage = function (event) {
                if (event.data.config) {
                    minLength = event.data.config.min_search_length;
                } else if (event.data.allowSearch) {
                    if (query.length < minLength) {
                        status.textContent = "Type at least " + minLength + " characters.";
                    } else {
                        worker.postMessage({query: query});
                    }
                } else if (event.data.results) {
                    showResults(event.data.results, query);
                }
            };

            worker.onerror = function () {
                status.textContent = "That search could not be run.";
            };
        }
    }

    /**
     * Let "/" jump to the search field, unless the visitor is typing.
     */
    function bindShortcut() {
        document.addEventListener("keydown", function (event) {
            const target = event.target;
            const typing = target.closest("input, textarea, select, [contenteditable]");
            const field = document.getElementById("search-input") || document.getElementById("search-field");

            if ((event.key === "/") && (typing === null) && (field !== null)) {
                event.preventDefault();
                field.focus();
            }
        });
    }

    /**
     * Set up whatever the current page needs. Runs for each page, including
     * pages swapped in by the instant navigation feature.
     */
    function onPage() {
        const terms = termsOf(readParam("h"));

        if (terms.length > 0) {
            markPage(terms);

            // Marking changes the page's layout, so return to the section the
            // address names.
            if (window.location.hash !== "") {
                const target = document.getElementById(decodeURIComponent(window.location.hash.slice(1)));

                if (target !== null) {
                    target.scrollIntoView();
                }
            }
        }

        if (document.getElementById("search-results") !== null) {
            startSearchPage();
        }
    }

    bindShortcut();
    onPage();
    document.addEventListener("lablattice:pagechange", onPage);
})();
