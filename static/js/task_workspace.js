(() => {
    function initialiseRegistry(container) {
        let selected = null;
        let previousFocus = null;
        let previousScroll = null;
        const collapsed = new Set();
        const desktop = matchMedia('(min-width: 951px)');
        const rowFor = id => container.querySelector(`[data-task-row="${id}"]`);

        function show(id, focusPanel = false) {
            const row = id && rowFor(id);
            const panel = container.querySelector('#task-quick-panel');
            const content = panel?.querySelector('[data-task-quick-content]');
            const template = row && container.querySelector(`[data-task-quick="${id}"]`);

            selected = template && !row.closest('table').hidden ? id : null;
            for (const candidate of container.querySelectorAll('[data-task-row]')) {
                const active = candidate.dataset.taskRow === selected;
                candidate.classList.toggle('task-row-selected', active);
                candidate.querySelector('[data-task-preview]').setAttribute('aria-expanded', String(active));
            }
            container.classList.toggle('has-task-preview', Boolean(selected));
            if (!panel) return;
            panel.hidden = !selected;
            content.replaceChildren(...(selected ? [template.content.cloneNode(true)] : []));
            if (focusPanel && selected) panel.querySelector('[data-task-preview-close]').focus();
        }

        function installFragment() {
            for (const trigger of container.querySelectorAll('[data-task-preview]')) {
                trigger.hidden = false;
                trigger.previousElementSibling.hidden = true;
            }
            for (const button of container.querySelectorAll('[data-task-group]')) {
                button.hidden = false;
                button.previousElementSibling.hidden = true;
                const expanded = !collapsed.has(button.dataset.taskGroup);
                button.setAttribute('aria-expanded', String(expanded));
                document.getElementById(button.getAttribute('aria-controls')).hidden = !expanded;
            }
            show(selected);
            const list = container.querySelector('.task-rows');
            if (list && previousScroll) list.scrollTo(previousScroll);
            previousScroll = null;
            if (previousFocus) {
                const origin = previousFocus.row && rowFor(previousFocus.row);
                const region = previousFocus.panel && selected ? container.querySelector('#task-quick-panel') : origin;
                const control = previousFocus.group
                    ? container.querySelector(`[data-task-group="${previousFocus.group}"]`)
                    : region?.querySelectorAll('a,button,[tabindex]')[previousFocus.index];
                const fallback = container.querySelector('.task-registry-table:not([hidden]) [data-task-preview]');
                (control || fallback)?.focus({ preventScroll: true });
            }
            previousFocus = null;
        }

        function close() {
            const trigger = selected && rowFor(selected)?.querySelector('[data-task-preview]');
            show(null);
            trigger?.focus();
        }

        container.addEventListener('click', event => {
            if (event.target.closest('[data-task-preview-close]')) {
                close();
                return;
            }
            const group = event.target.closest('[data-task-group]');
            if (group) {
                const expanded = group.getAttribute('aria-expanded') === 'true';
                const list = group.closest('.task-rows');
                const heading = group.closest('.task-date-group');
                const headingTop = heading.getBoundingClientRect().top;
                const pinned = expanded && desktop.matches
                    && headingTop > group.closest('.task-date-section').getBoundingClientRect().top + 1;
                if (expanded) collapsed.add(group.dataset.taskGroup);
                else collapsed.delete(group.dataset.taskGroup);
                installFragment();
                if (pinned) list.scrollTop += heading.getBoundingClientRect().top - headingTop;
                return;
            }
            const row = event.target.closest('[data-task-row]');
            if (!row || event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
            const trigger = event.target.closest('[data-task-preview]');
            if (!trigger && (event.target.closest('a,button,input,select,label') || window.getSelection()?.toString().trim())) return;

            // Keep the ordinary row URL for no-JavaScript and modifier clicks.
            // The existing clickable-rows handler runs on document.
            event.stopPropagation();
            if (selected === row.dataset.taskRow) close();
            else show(row.dataset.taskRow, Boolean(trigger && event.detail === 0));
        });
        container.addEventListener('keydown', event => {
            if (event.key === 'Escape' && selected) {
                event.preventDefault();
                close();
            }
        });
        document.addEventListener('quality:task-results-replacing', event => {
            if (event.detail.root !== container) return;
            const list = container.querySelector('.task-rows');
            previousScroll = list && { top: list.scrollTop, left: list.scrollLeft };
            const active = document.activeElement;
            if (!container.contains(active)) return;
            if (active.matches('[data-task-group]')) {
                previousFocus = { group: active.dataset.taskGroup };
                return;
            }
            const row = active.closest('[data-task-row]');
            const panel = active.closest('#task-quick-panel');
            const region = row || panel;
            if (region) {
                previousFocus = { row: row?.dataset.taskRow, panel: Boolean(panel),
                    index: [...region.querySelectorAll('a,button,[tabindex]')].indexOf(active) };
            }
        });
        document.addEventListener('quality:fragment-updated', event => {
            if (event.detail.root === container) installFragment();
        });
        installFragment();
    }

    function initialiseStatement() {
        const text = document.querySelector('[data-task-statement]');
        const toggle = document.querySelector('[data-task-expand]');
        if (!text || !toggle) return;
        const desktop = window.matchMedia('(min-width: 1121px)');
        const otherAssignees = document.querySelector('.task-detail-assignee-toggle');
        let expanded = false;

        function update() {
            const lineHeight = parseFloat(getComputedStyle(text).lineHeight);
            const lengthy = !desktop.matches && text.scrollHeight > Math.ceil(lineHeight * 3);
            toggle.hidden = !lengthy;
            text.classList.toggle('task-statement-preview', lengthy && !expanded);
            text.classList.toggle('task-statement-full', lengthy && expanded);
            const scrollable = expanded && text.scrollHeight > text.clientHeight;
            if (scrollable) text.tabIndex = 0;
            else text.removeAttribute('tabindex');
            toggle.setAttribute('aria-expanded', String(lengthy && expanded));
            toggle.textContent = expanded ? 'Свернуть' : 'Показать полностью';
        }
        function updateLayout() {
            if (otherAssignees) otherAssignees.open = desktop.matches;
            update();
        }
        toggle.addEventListener('click', () => {
            expanded = !expanded;
            update();
            if (!expanded) text.scrollTop = 0;
            if (expanded && text.tabIndex === 0) text.focus({ preventScroll: true });
        });
        new ResizeObserver(update).observe(text);
        desktop.addEventListener('change', updateLayout);
        updateLayout();
    }

    document.addEventListener('DOMContentLoaded', () => {
        const list = document.querySelector('[data-live-task-list]');
        if (list) initialiseRegistry(list);
        initialiseStatement();
    });

    const design = document.querySelector('[data-smk-design-result]');
    if (design) {
        // Keep blank optional employee fields paired with their department rows.
        design.addEventListener('formdata', (event) => {
            event.formData.delete('extra_users');
            design.querySelectorAll('[name="extra_users"]').forEach((select) => {
                event.formData.append('extra_users', select.value);
            });
        });
        design.addEventListener('click', (event) => {
            const remove = event.target.closest('[data-employee-picker-remove]');
            if (!remove) return;
            const row = remove.closest('[data-employee-picker-row]');
            const neighbor = row.nextElementSibling || row.previousElementSibling;
            const next = neighbor?.querySelector('[data-department-select]')
                || design.querySelector('[data-employee-picker-add]');
            queueMicrotask(() => next.focus());
        });
    }
})();
