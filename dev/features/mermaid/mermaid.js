/*
 * Mermaid diagrams.
 *
 * Draws every `pre.mermaid` on the page in the current palette, and again
 * when the palette changes or a new page is swapped in. The library file is
 * loaded the first time a page needs it.
 */
(function () {
    "use strict";

    // Where this script's own element says the library is, as a full address.
    // The attribute is relative to the page this script first loaded on. Once
    // instant navigation has moved to a page at another depth, a relative
    // address would point at the wrong folder.
    const LIBRARY = new URL(document.currentScript.dataset.library, document.baseURI).href;

    // The library's load, shared by every page.
    let loading = null;

    // Counts drawings, so diagram ids stay unique.
    let counter = 0;

    /**
     * Turn a CSS color into the form Mermaid understands. The page's colors
     * are `lab()` values, which Mermaid cannot read, so the browser converts
     * them through a canvas.
     *
     * @param {string} value a CSS color
     * @returns {string} the color as `#rrggbb`
     */
    function toHex(value) {
        const canvas = document.createElement("canvas");
        const context = canvas.getContext("2d");
        let ret = "#000000";

        canvas.width = 1;
        canvas.height = 1;
        context.fillStyle = "#000000";
        context.fillStyle = value;
        context.fillRect(0, 0, 1, 1);

        const data = context.getImageData(0, 0, 1, 1).data;

        ret = "#" + Array.from(data.slice(0, 3)).map(function (channel) {
            return channel.toString(16).padStart(2, "0");
        }).join("");

        return ret;
    }

    /**
     * Read the palette as Mermaid theme variables.
     *
     * @returns {object} variables for Mermaid's `base` theme
     */
    function themeVariables() {
        const style = getComputedStyle(document.documentElement);
        const color = function (name) {
            return toHex(style.getPropertyValue(name).trim());
        };

        return {
            background: color("--surface-0"),
            primaryColor: color("--surface-2"),
            primaryTextColor: color("--ink"),
            primaryBorderColor: color("--outline-5"),
            secondaryColor: color("--surface-3"),
            tertiaryColor: color("--surface-1"),
            lineColor: color("--ink-muted"),
            textColor: color("--ink"),
            noteBkgColor: color("--surface-3"),
            noteTextColor: color("--ink"),
            fontFamily: style.getPropertyValue("--font-body").trim(),

            // Railroad diagrams: nonterminals are boxes, terminals are the
            // literal text, so they get the info and success roles' fills.
            railroadLineColor: color("--ink-muted"),
            railroadMarkerFill: color("--ink-muted"),
            railroadRuleNameColor: color("--ink"),
            railroadNonTerminalFill: color("--surface-3"),
            railroadNonTerminalStroke: color("--outline-5"),
            railroadNonTerminalTextColor: color("--ink"),
            railroadTerminalFill: color("--info-fill"),
            railroadTerminalStroke: color("--info-accent"),
            railroadTerminalTextColor: color("--ink"),
            railroadSpecialFill: color("--warning-fill"),
            railroadSpecialStroke: color("--warning-accent")
        };
    }

    /**
     * Load the library, once.
     *
     * @returns {Promise<object>} resolves to Mermaid
     */
    function loadLibrary() {
        if (loading === null) {
            loading = new Promise(function (resolve, reject) {
                const script = document.createElement("script");

                script.src = LIBRARY;
                script.onload = function () {
                    resolve(window.mermaid);
                };
                script.onerror = function () {
                    reject(new Error("Could not load " + LIBRARY));
                };
                document.head.appendChild(script);
            });
        }

        return loading;
    }

    /**
     * Draw all the diagrams on the page.
     */
    function draw() {
        const nodes = document.querySelectorAll("pre.mermaid");

        if (nodes.length > 0) {
            // Mermaid draws every `.mermaid` element by itself when it loads
            // into a page that has already finished loading, which is the
            // case after an instant-navigation swap, and it would take the
            // markup for the diagram. It skips elements marked as processed,
            // so keep the source and mark them before it loads.
            for (const node of nodes) {
                if (node.dataset.source === undefined) {
                    node.dataset.source = node.textContent;
                }

                node.dataset.processed = "true";
            }

            loadLibrary().then(function (mermaid) {
                mermaid.initialize({
                    startOnLoad: false,
                    theme: "base",
                    themeVariables: themeVariables()
                });

                for (const node of nodes) {
                    render(mermaid, node);
                }
            }).catch(function (error) {
                console.error(error);
            });
        }
    }

    /**
     * Draw one diagram, keeping its source for the next time.
     *
     * @param {object} mermaid the library
     * @param {Element} node the `pre` to draw in
     */
    async function render(mermaid, node) {
        counter = counter + 1;

        if (node.dataset.source === undefined) {
            node.dataset.source = node.textContent;
        }

        try {
            const result = await mermaid.render("mermaid-" + counter, node.dataset.source);

            node.innerHTML = result.svg;
            node.classList.add("is-drawn");
        } catch (error) {
            // Leave the source visible, and say what is wrong with it.
            node.textContent = node.dataset.source;
            console.error(error);
        }
    }

    /**
     * Set up the behavior.
     */
    function main() {
        draw();

        // A palette change sets `data-theme` on the root element.
        new MutationObserver(draw).observe(document.documentElement, {
            attributes: true,
            attributeFilter: ["data-theme"]
        });

        document.addEventListener("lablattice:pagechange", draw);
    }

    main();
})();
