(() => {
    const registry = document.querySelector('[data-live-protocol-registry]');
    if (registry) {
        const panel = registry.querySelector('#protocol-preview');
        const closeButton = panel.querySelector('[data-protocol-preview-close]');
        const rowFor = id => registry.querySelector(`[data-protocol-row="${id}"]`);
        let selected = null;
        let focusedRow = null;

        function show(row) {
            selected = row?.dataset.protocolRow ?? null;
            for (const candidate of registry.querySelectorAll('[data-protocol-row]')) {
                const active = candidate === row;
                candidate.classList.toggle('protocol-row-selected', active);
                candidate.querySelector('[data-protocol-preview]').setAttribute('aria-expanded', String(active));
            }
            registry.classList.toggle('has-protocol-preview', Boolean(row));
            panel.hidden = !row;
            if (!row) return;

            const source = field => row.querySelector(`[data-protocol-${field}]`);
            const target = field => panel.querySelector(`[data-preview-${field}]`);
            const copy = field => { target(field).textContent = source(field)?.textContent.trim() ?? ''; };
            target('identity').textContent = `${source('number').textContent.trim()} · ${source('type').textContent.trim()}`;
            target('status').replaceChildren(source('status').cloneNode(true));
            target('pending').replaceChildren(...(source('pending') ? [source('pending').content.cloneNode(true)] : []));
            for (const field of ['subject', 'author', 'date', 'progress']) copy(field);
            target('approval').hidden = target('progress').hidden = !source('progress');
            target('awaiting').hidden = target('pending').hidden = !source('pending');
            target('link').href = source('number').href;
            const subject = target('subject');
            subject.scrollTop = 0;
            if (subject.scrollHeight > subject.clientHeight) subject.tabIndex = 0;
            else subject.removeAttribute('tabindex');
        }

        function installRows() {
            const panelHadFocus = panel.contains(document.activeElement);
            const row = selected && rowFor(selected);
            const firstPreview = registry.querySelector('[data-protocol-preview]');
            for (const trigger of registry.querySelectorAll('[data-protocol-preview]')) trigger.hidden = false;
            show(row || null);
            if (focusedRow) {
                const trigger = rowFor(focusedRow)?.querySelector('[data-protocol-preview]');
                (trigger || firstPreview)?.focus({ preventScroll: true });
                focusedRow = null;
            } else if (panelHadFocus && !row) {
                firstPreview?.focus({ preventScroll: true });
            }
        }

        function close() {
            const trigger = selected && rowFor(selected)?.querySelector('[data-protocol-preview]');
            show(null);
            trigger?.focus();
        }

        registry.addEventListener('click', event => {
            if (event.target.closest('[data-protocol-preview-close]')) {
                close();
                return;
            }
            const row = event.target.closest('[data-protocol-row]');
            if (!row || event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
            const trigger = event.target.closest('[data-protocol-preview]');
            if (!trigger && (event.target.closest('a,button,input,select,label') || window.getSelection()?.toString().trim())) return;
            event.stopPropagation();
            if (selected === row.dataset.protocolRow) close();
            else {
                show(row);
                if (trigger && event.detail === 0) closeButton.focus();
            }
        });
        registry.addEventListener('keydown', event => {
            if (event.key === 'Escape' && selected) {
                event.preventDefault();
                close();
            }
        });
        registry.addEventListener('quality:protocol-results-replacing', () => {
            if (!registry.contains(document.activeElement)) return;
            focusedRow = document.activeElement.closest('[data-protocol-row]')?.dataset.protocolRow ?? null;
        });
        document.addEventListener('quality:fragment-updated', event => {
            if (event.detail.root === registry.querySelector('[data-live-protocol-registry-results]')) installRows();
        });
        installRows();
    }

    document.addEventListener('click', event => {
        const link = event.target.closest('[data-protocol-jumps] a');
        if (!link || event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        const section = document.getElementById(link.hash.slice(1));
        if (section) section.open = true;
    });
})();
