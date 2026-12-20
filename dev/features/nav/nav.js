/*
 * Menu button for a narrow screen.
 *
 * Sets `data-nav` on the root element to "open" or "closed", which nav.css
 * turns into showing or hiding the navigation. The navigation starts closed
 * on every page, so a visitor who followed a link sees the page, not the menu.
 */
(function () {
    "use strict";

    /**
     * Set the menu open or closed.
     *
     * @param {HTMLElement} button the Menu button
     * @param {boolean} open whether the navigation should show
     */
    function setOpen(button, open) {
        let value = "closed";

        if (open) {
            value = "open";
        }

        document.documentElement.dataset.nav = value;
        button.setAttribute("aria-expanded", String(open));
    }

    /**
     * Set up the behavior.
     */
    function main() {
        const button = document.querySelector(".nav-toggle");

        if (button !== null) {
            button.hidden = false;
            setOpen(button, false);

            button.addEventListener("click", function () {
                setOpen(button, document.documentElement.dataset.nav !== "open");
            });

            // A new page was swapped in: show it, not the menu.
            document.addEventListener("lablattice:pagechange", function () {
                setOpen(button, false);
            });
        }
    }

    main();
})();
