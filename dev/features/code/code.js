/*
 * Code block behavior: adds a copy button to every highlighted code block.
 *
 * Works on the markup `pymdownx.highlight` produces (`div.highlight`), and
 * copies only the text of the code, never the line numbers.
 */
(function () {
    "use strict";

    // How long the button shows its result before going back, in ms.
    const RESULT_MS = 2000;

    // The button's icons: two overlapping sheets, and a check mark.
    const ICONS = (
        "<svg class=\"icon-copy\" viewBox=\"0 0 24 24\" aria-hidden=\"true\">" +
        "<rect x=\"9\" y=\"9\" width=\"11\" height=\"11\" rx=\"2\"/>" +
        "<path d=\"M5 15V6a2 2 0 0 1 2-2h9\"/></svg>" +
        "<svg class=\"icon-done\" viewBox=\"0 0 24 24\" aria-hidden=\"true\">" +
        "<path d=\"M5 12.5l4.5 4.5L19 7.5\"/></svg>"
    );

    /**
     * Copy text with the old textarea method, for pages that are not a
     * secure context (where the clipboard API is missing).
     *
     * @param {string} text what to copy
     * @returns {boolean} whether the copy worked
     */
    function copyWithTextarea(text) {
        const area = document.createElement("textarea");
        let ret = false;

        area.value = text;
        area.setAttribute("readonly", "");
        area.style.position = "fixed";
        area.style.opacity = "0";
        document.body.appendChild(area);
        area.select();

        try {
            ret = document.execCommand("copy");
        } catch (error) {
            ret = false;
        }

        document.body.removeChild(area);

        return ret;
    }

    /**
     * Copy text to the clipboard.
     *
     * @param {string} text what to copy
     * @returns {Promise<boolean>} resolves to whether the copy worked
     */
    function copyText(text) {
        let ret = null;

        if ((navigator.clipboard !== undefined) && (window.isSecureContext)) {
            ret = navigator.clipboard.writeText(text).then(
                function () {
                    return true;
                },
                function () {
                    return copyWithTextarea(text);
                }
            );
        } else {
            ret = Promise.resolve(copyWithTextarea(text));
        }

        return ret;
    }

    /**
     * Show the result of a copy on the button for a moment.
     *
     * @param {Element} button the copy button
     * @param {boolean} worked whether the copy worked
     */
    function showResult(button, worked) {
        if (worked) {
            button.classList.add("is-copied");
            button.setAttribute("aria-label", "Copied");
            button.title = "Copied";
        } else {
            button.classList.add("is-failed");
            button.setAttribute("aria-label", "Copy failed");
            button.title = "Copy failed";
        }

        window.setTimeout(function () {
            button.classList.remove("is-copied", "is-failed");
            button.setAttribute("aria-label", "Copy code");
            button.title = "Copy code";
        }, RESULT_MS);
    }

    /**
     * Add a copy button to one highlighted block.
     *
     * @param {Element} block the `div.highlight` element
     */
    function addButton(block) {
        const code = block.querySelector("code");

        if (code !== null) {
            const button = document.createElement("button");

            button.type = "button";
            button.className = "button code-copy";
            button.setAttribute("aria-label", "Copy code");
            button.title = "Copy code";
            button.innerHTML = ICONS;

            button.addEventListener("click", function () {
                copyText(code.textContent).then(function (worked) {
                    showResult(button, worked);
                });
            });

            block.appendChild(button);
        }
    }

    /**
     * Set up every highlighted block on the page.
     */
    function main() {
        const blocks = document.querySelectorAll("div.highlight");

        for (const block of blocks) {
            if (block.querySelector(".code-copy") === null) {
                addButton(block);
            }
        }
    }

    main();

    // Pages swapped in by the instant navigation feature bring new blocks.
    document.addEventListener("lablattice:pagechange", main);
})();
