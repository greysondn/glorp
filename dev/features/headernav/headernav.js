/*
 * Dropdowns in the header menu.
 *
 * The menu opens on hover and on keyboard focus with CSS alone. This adds
 * opening by click or tap, which is what a touch screen needs, and closing
 * when the visitor clicks elsewhere or the page changes.
 */
(function () {
    "use strict";

    /**
     * Close every open dropdown.
     */
    function closeAll() {
        for (const button of document.querySelectorAll(".menu-button[aria-expanded='true']")) {
            button.setAttribute("aria-expanded", "false");
        }
    }

    /**
     * Set up the behavior.
     */
    function main() {
        document.addEventListener("click", function (event) {
            const button = event.target.closest(".menu-button");

            if (button !== null) {
                const wasOpen = button.getAttribute("aria-expanded") === "true";

                closeAll();
                button.setAttribute("aria-expanded", String(!wasOpen));
            } else {
                closeAll();
            }
        });

        document.addEventListener("keydown", function (event) {
            if (event.key === "Escape") {
                closeAll();
            }
        });

        document.addEventListener("lablattice:pagechange", closeAll);
    }

    main();
})();
