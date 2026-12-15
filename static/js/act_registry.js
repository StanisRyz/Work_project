(() => {
    function initialise(scope) {
        const results = scope.querySelector('[data-act-results]');
        if (!window.qualityFragments.claim(results)) return;
        const dialog = results.querySelector('[data-act-quick]');
        const close = dialog.querySelector('[data-act-quick-close]');
        const content = dialog.querySelector('[data-act-quick-content]');
        const narrow = matchMedia('(max-width: 1120px)');
        const templates = new Map(
            [...results.querySelectorAll('[data-act-preview]')].map(template => [template.dataset.actPreview, template])
        );
        let trigger;
        function position() {
            if (!trigger) return;
            if (dialog.open) dialog.close();
            if (narrow.matches) {
                dialog.showModal();
                close.focus();
            } else {
                dialog.show();
                trigger.focus({ preventScroll: true });
            }
        }
        function dismiss() {
            if (!trigger) return;
            trigger.setAttribute('aria-pressed', 'false');
            trigger.closest('tr').classList.remove('act-row-selected');
            dialog.close();
            results.classList.remove('has-act-preview');
            content.replaceChildren();
            trigger.focus({ preventScroll: true });
            trigger = null;
        }
        function setTasksExpanded(toggle, expanded) {
            toggle.setAttribute('aria-expanded', String(expanded));
            document.getElementById(toggle.getAttribute('aria-controls')).hidden = !expanded;
        }
        for (const toggle of results.querySelectorAll('[data-act-tasks-toggle]')) {
            toggle.hidden = false;
            toggle.addEventListener('click', () => {
                setTasksExpanded(toggle, toggle.getAttribute('aria-expanded') !== 'true');
            });
        }
        for (const toggle of results.querySelectorAll('[data-act-stage-toggle]')) {
            const body = document.getElementById(toggle.getAttribute('aria-controls'));
            toggle.hidden = false;
            toggle.parentElement.querySelector('[data-act-stage-title]').hidden = true;
            toggle.addEventListener('click', () => {
                const expanded = toggle.getAttribute('aria-expanded') === 'true';
                const table = body.closest('table');
                const header = table.tHead;
                const headerTop = header.getBoundingClientRect().top;
                const pinned = expanded && table.closest('.act-registry-group')
                    && headerTop > table.getBoundingClientRect().top + 1;
                if (expanded && body.contains(trigger)) {
                    dismiss();
                    toggle.focus({ preventScroll: true });
                }
                toggle.setAttribute('aria-expanded', String(!expanded));
                for (const row of body.querySelectorAll('[data-act-row]')) row.hidden = expanded;
                if (expanded) {
                    for (const button of body.querySelectorAll('[data-act-tasks-toggle]')) {
                        setTasksExpanded(button, false);
                    }
                }
                if (pinned) window.scrollBy(0, header.getBoundingClientRect().top - headerTop);
            });
        }
        for (const button of results.querySelectorAll('[data-act-preview-button]')) button.hidden = false;
        results.addEventListener('click', event => {
            const button = event.target.closest('[data-act-preview-button]');
            if (!button) return;
            const row = button.closest('[data-act-row]');
            if (trigger === button) {
                dismiss();
                return;
            }
            if (trigger) dismiss();
            trigger = button;
            button.setAttribute('aria-pressed', 'true');
            row.classList.add('act-row-selected');
            content.replaceChildren(templates.get(row.dataset.actRow).content.cloneNode(true));
            results.classList.add('has-act-preview');
            position();
        });
        close.addEventListener('click', dismiss);
        dialog.addEventListener('cancel', event => { event.preventDefault(); dismiss(); });
        dialog.addEventListener('click', event => { if (event.target === dialog && narrow.matches) dismiss(); });
        results.addEventListener('keydown', event => {
            if (event.key !== 'Escape') return;
            const toggle = event.target.closest('[data-act-tasks-toggle]')
                || event.target.closest('.act-tasks-row')?.previousElementSibling.querySelector('[data-act-tasks-toggle]');
            if (toggle?.getAttribute('aria-expanded') === 'true') {
                event.preventDefault();
                setTasksExpanded(toggle, false);
                toggle.focus();
            } else if (trigger) { event.preventDefault(); dismiss(); }
        });
        // A fragment can replace this entire registry. The signal keeps no
        // references to detached panels from earlier refreshes.
        narrow.addEventListener('change', position);
        document.addEventListener('quality:fragment-updated', function release() {
            if (results.isConnected) return;
            narrow.removeEventListener('change', position);
            document.removeEventListener('quality:fragment-updated', release);
        });
    }
    window.qualityFragments.register('actRegistryPreview', initialise);
    document.addEventListener('DOMContentLoaded', () => initialise(document));
})();
