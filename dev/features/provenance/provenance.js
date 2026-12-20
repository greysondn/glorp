/*
 * Provenance: who wrote each block of a page.
 *
 * The `provenance` plugin puts a `<!--prov:N-->` comment before each block and
 * a JSON script after the content. Here the comments are turned into marks on
 * the blocks that follow them. One icon moves to whichever block the pointer
 * is over; hovering the icon shows the details.
 */
(function () {
    "use strict";

    // The gutter is 32px wide and the icon 24px, so the icon sits 4px in.
    const MARGIN = 28;

    // How long the icon stays after the pointer leaves, so it can be reached.
    const GRACE = 250;

    /**
     * Make an icon's content: text, or an image if the value is an address.
     *
     * @param {HTMLElement} target - where to put it
     * @param {string} value - the setting
     */
    function setIcon(target, value) {
        target.textContent = "";

        if (value.includes("/") || value.startsWith("data:")) {
            const image = document.createElement("img");

            image.src = value;
            image.alt = "";
            target.appendChild(image);
        } else {
            target.textContent = value;
        }
    }

    /**
     * Add a paragraph to the details.
     *
     * @param {HTMLElement} box - the details
     * @param {string} text - what to say
     * @param {string} className - an optional class
     */
    function line(box, text, className) {
        const paragraph = document.createElement("p");

        paragraph.textContent = text;

        if (className !== "") {
            paragraph.className = className;
        }

        box.appendChild(paragraph);
    }

    /**
     * Fill the details for a block.
     *
     * @param {HTMLElement} box - the details
     * @param {object} info - the block's data
     */
    function describe(box, info) {
        box.textContent = "";

        for (const who of info.by) {
            line(box, who.label + " \u2014 " + who.lines + (who.lines === 1 ? " line" : " lines"), "");
        }

        if (info.locked) {
            let text = "Locked: models must not change this.";

            if (info.reason !== "") {
                text = text + " " + info.reason;
            }

            line(box, text, "prov-lock");
        }
    }

    /**
     * Set up the margin icon for the blocks of a page.
     */
    function initMargin() {
        const content = document.querySelector(".site-content");
        const script = document.querySelector("script.provenance-data");

        if ((content === null) || (script === null)) {
            return;
        }

        const data = JSON.parse(script.textContent);
        const walker = document.createTreeWalker(content, NodeFilter.SHOW_COMMENT);
        const comments = [];

        while (walker.nextNode()) {
            comments.push(walker.currentNode);
        }

        for (const comment of comments) {
            const match = /^prov:(\d+)$/.exec(comment.nodeValue);
            let block = comment.nextSibling;

            while ((block !== null) && (block.nodeType !== Node.ELEMENT_NODE)) {
                block = block.nextSibling;
            }

            if ((match !== null) && (block !== null)) {
                block.dataset.prov = match[1];
            }
        }

        const icon = document.createElement("button");
        const glyph = document.createElement("span");
        const lockmark = document.createElement("span");
        const box = document.createElement("div");

        icon.type = "button";
        icon.className = "prov-icon";
        glyph.className = "prov-glyph";
        lockmark.className = "prov-lockmark";
        box.className = "prov-details";
        icon.append(glyph, lockmark, box);
        content.appendChild(icon);

        let current = null;

        content.addEventListener("mouseover", function (event) {
            const block = event.target.closest("[data-prov]");

            if ((block !== null) && (block !== current) && content.contains(block)) {
                const info = data.blocks[Number(block.dataset.prov)];

                current = block;
                setIcon(glyph, data.icons[info.kind]);
                setIcon(lockmark, data.icons.locked);
                icon.dataset.kind = info.kind;

                if (info.person === "") {
                    delete icon.dataset.person;
                } else {
                    icon.dataset.person = info.person;
                }

                icon.dataset.locked = String(info.locked);
                icon.dataset.visible = "true";
                icon.style.top = (block.offsetTop + 2) + "px";
                icon.style.left = (block.offsetLeft - MARGIN) + "px";
                icon.setAttribute("aria-label", info.by.map(function (who) {
                    return who.label;
                }).join(", "));
                describe(box, info);
            }
        });

        let timer = null;

        /**
         * Hide the icon after a short wait.
         */
        function later() {
            clearTimeout(timer);
            timer = setTimeout(function () {
                icon.dataset.visible = "false";
                current = null;
            }, GRACE);
        }

        content.addEventListener("mouseleave", later);
        icon.addEventListener("mouseenter", function () {
            clearTimeout(timer);
        });
        icon.addEventListener("mouseleave", later);
        content.addEventListener("mouseover", function () {
            clearTimeout(timer);
        });
    }

    /**
     * Put an icon after each heading of an API page, saying who wrote the
     * code under it. A symbol can span many lines, so the details list every
     * contributor.
     */
    function initHeadings() {
        const script = document.querySelector("script.api-provenance");

        if (script === null) {
            return;
        }

        const data = JSON.parse(script.textContent);

        for (const [path, info] of Object.entries(data.entries)) {
            const heading = document.getElementById(path);

            if ((heading !== null) && (heading.querySelector(".prov-inline") === null)) {
                const mark = document.createElement("span");
                const glyph = document.createElement("span");
                const box = document.createElement("div");

                mark.className = "prov-icon prov-inline";
                mark.dataset.kind = info.kind;
                mark.setAttribute("aria-label", info.by.map(function (who) {
                    return who.label;
                }).join(", "));

                if (info.person !== "") {
                    mark.dataset.person = info.person;
                }

                glyph.className = "prov-glyph";
                box.className = "prov-details";
                setIcon(glyph, data.icons[info.kind]);
                describe(box, info);
                mark.append(glyph, box);
                heading.appendChild(mark);
            }
        }
    }

    /**
     * Set up everything on the page.
     */
    function init() {
        initMargin();
        initHeadings();
    }

    init();
    document.addEventListener("lablattice:pagechange", init);
})();
