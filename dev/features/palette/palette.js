/*
 * The lights switch: flips between the dark and light palettes, remembers
 * the choice, and keeps the button's label true. The palette is first chosen
 * by the inline script in head.html.
 */
(function () {
    "use strict";

    const KEY = "lab-lattice.palette";

    /**
     * Make the button's label say what a click would do.
     *
     * @param {Element} button the lights switch
     */
    function updateLabel(button) {
        let label = "Turn on the lights";

        if (document.documentElement.dataset.theme === "light") {
            label = "Turn off the lights";
        }

        button.setAttribute("aria-label", label);
        button.title = label;
    }

    /**
     * Switch palette, and remember it.
     *
     * @param {Element} button the lights switch
     */
    function toggle(button) {
        const root = document.documentElement;
        let next = "light";

        if (root.dataset.theme === "light") {
            next = "dark";
        }

        root.dataset.theme = next;

        try {
            window.localStorage.setItem(KEY, next);
        } catch (error) {
            // Storage is unavailable; the choice just lasts for this page.
        }

        updateLabel(button);
    }

    /**
     * Set up the button, if the page has one.
     */
    function main() {
        const button = document.querySelector(".palette-toggle");

        if (button !== null) {
            updateLabel(button);
            button.addEventListener("click", function () {
                toggle(button);
            });
        }
    }

    main();
})();
