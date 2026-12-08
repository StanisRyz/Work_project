/* The disclosure controls an in-table sibling row. The shared clickable-row
 * handler already leaves native buttons and links alone. */
(() => {
    'use strict';

    const toggleSelector = '[data-smk-tasks-toggle]';

    function setExpanded(toggle, expanded) {
        const tasks = document.getElementById(toggle.getAttribute('aria-controls'));
        if (tasks) {
            toggle.setAttribute('aria-expanded', String(expanded));
            tasks.hidden = !expanded;
        }
    }

    document.addEventListener('click', (event) => {
        const toggle = event.target.closest?.(toggleSelector);
        if (toggle) {
            setExpanded(toggle, toggle.getAttribute('aria-expanded') !== 'true');
        }
    });

    document.addEventListener('keydown', (event) => {
        if (event.key !== 'Escape' || event.defaultPrevented) {
            return;
        }
        const tasks = event.target.closest?.('.smk-tasks-row');
        const toggle = event.target.closest?.(toggleSelector)
            || tasks?.previousElementSibling?.querySelector(toggleSelector);
        if (toggle?.getAttribute('aria-expanded') === 'true') {
            event.preventDefault();
            setExpanded(toggle, false);
            toggle.focus();
        }
    });

    document.querySelectorAll(toggleSelector).forEach((toggle) => { toggle.hidden = false; });
})();
