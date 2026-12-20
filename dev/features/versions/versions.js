/*
 * Version selector.
 *
 * Sites deployed with `mike` keep every version in a sibling folder of the
 * current one, and list them in `versions.json` next to those folders. This
 * reads that list and fills the selector. Choosing a version goes to the same
 * page there if it exists, and to that version's home page if not.
 *
 * The selector stays hidden if the list can't be read.
 */
(function () {
    "use strict";

    /**
     * Find this version's root folder, from the address the page names.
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
     * Label for one entry: its title, and its aliases in brackets.
     *
     * @param {object} entry an item of versions.json
     * @returns {string} the label
     */
    function labelOf(entry) {
        let ret = entry.title || entry.version;

        if ((entry.aliases) && (entry.aliases.length > 0)) {
            ret = ret + " (" + entry.aliases.join(", ") + ")";
        }

        return ret;
    }

    /**
     * Go to the chosen version, on the same page if it exists.
     *
     * @param {string} version the version to go to
     */
    function choose(version) {
        const root = siteRoot();
        const here = window.location.pathname.slice(root.pathname.length);
        const target = new URL("../" + version + "/", root);
        const same = new URL(here + window.location.search + window.location.hash, target);

        fetch(same.href, {method: "HEAD"}).then(function (reply) {
            if (reply.ok) {
                window.location.assign(same.href);
            } else {
                window.location.assign(target.href);
            }
        }).catch(function () {
            window.location.assign(target.href);
        });
    }

    /**
     * Fill the selector from the list.
     *
     * @param {Element} select the selector
     * @param {Array<object>} entries versions.json's content
     */
    function fill(select, entries) {
        const current = siteRoot().pathname.split("/").filter(Boolean).pop();

        for (const entry of entries) {
            const option = document.createElement("option");
            const names = [entry.version].concat(entry.aliases || []);

            option.value = entry.version;
            option.textContent = labelOf(entry);
            option.selected = names.includes(current);
            select.appendChild(option);
        }

        select.addEventListener("change", function () {
            choose(select.value);
        });
        select.hidden = false;
    }

    /**
     * Set up the behavior.
     */
    function main() {
        const select = document.getElementById("version-select");

        if (select !== null) {
            fetch(new URL("../versions.json", siteRoot()).href).then(function (reply) {
                return reply.json();
            }).then(function (entries) {
                if ((Array.isArray(entries)) && (entries.length > 0)) {
                    fill(select, entries);
                }
            }).catch(function () {});
        }
    }

    main();
})();
