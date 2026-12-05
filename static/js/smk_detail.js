/* A record keeps its full audit content available with scripting off. On a
 * scripted page only the chosen finding and its linked measures are shown. */
(() => {
    'use strict';
    const master = document.querySelector('[data-smk-detail-master]');
    if (!master) return;

    const rail = master.querySelector('[data-smk-detail-rail]');
    const choices = rail.querySelector('[data-smk-choices]');
    const findingsSection = master.querySelector('[data-smk-detail-findings]');
    const findings = [...findingsSection.querySelectorAll('[data-smk-detail-finding]')];
    const actions = master.querySelector('[data-smk-detail-actions]');
    const measures = [...actions.querySelectorAll('[data-smk-detail-measure]')];
    const count = actions.querySelector('[data-smk-detail-count]');
    const header = actions.querySelector('.smk-measures__head');
    const empty = actions.querySelector('[data-smk-detail-empty]');
    const buttons = new Map();

    function choose(id) {
        const selected = findings.find((row) => row.dataset.smkDetailFinding === id);
        const pending = selected?.querySelector('[data-smk-design-state="pending"]');
        findingsSection.toggleAttribute('data-smk-other', !selected && findings.length > 0);
        findings.forEach((row) => row.toggleAttribute('data-smk-other', row !== selected));
        buttons.forEach((button, key) => button.setAttribute('aria-pressed', String(key === id)));
        let visible = 0;
        measures.forEach((row) => {
            const matches = row.dataset.smkDetailMeasure === id;
            row.toggleAttribute('data-smk-other', !matches);
            if (matches) visible += 1;
        });
        count.textContent = visible;
        header?.toggleAttribute('data-smk-other', visible === 0);
        empty.hidden = visible > 0;
        empty.textContent = pending
            ? 'КМ появится здесь после завершения разработки.'
            : 'Корректирующие мероприятия не назначены.';
    }

    function add(id, title, snippet, status) {
        const button = document.createElement('button');
        const name = document.createElement('strong');
        const excerpt = document.createElement('span');
        const meta = document.createElement('small');
        button.type = 'button';
        button.className = 'smk-master__choice';
        button.setAttribute('aria-controls', 'audit-findings audit-actions');
        name.textContent = title;
        excerpt.className = 'smk-master__snippet';
        excerpt.textContent = snippet.length > 140 ? `${snippet.slice(0, 140)}…` : snippet;
        meta.textContent = status;
        button.append(name, excerpt, meta);
        choices.append(button);
        buttons.set(id, button);
        button.addEventListener('click', () => choose(id));
    }

    const totals = new Map();
    measures.forEach((row) => {
        const id = row.dataset.smkDetailMeasure;
        totals.set(id, (totals.get(id) || 0) + 1);
    });
    findings.forEach((row) => {
        const id = row.dataset.smkDetailFinding;
        const state = row.querySelector('[data-smk-design-state]')?.dataset.smkDesignState;
        const statement = row.querySelector('[data-smk-finding-text]');
        const snippet = statement.textContent.trim();
        if (snippet.length > 280) {
            statement.classList.add('smk-master__long-finding');
            statement.tabIndex = 0;
            statement.setAttribute('role', 'region');
            statement.setAttribute('aria-label', 'Полный текст несоответствия');
        }
        add(
            id,
            `Несоответствие №${row.dataset.smkFindingNumber}`,
            snippet,
            state === 'pending' ? 'КМ в разработке'
                : state === 'ready' ? 'КМ разработано' : `КМ: ${totals.get(id) || 0}`
        );
    });
    if (totals.has('') || !findings.length) {
        add('', 'КМ без привязки', 'Общие для записи', `КМ: ${totals.get('') || 0}`);
    }

    document.querySelector('a[href="#audit-findings"]')?.addEventListener('click', () => {
        if (findingsSection.hasAttribute('data-smk-other')) choose(findings[0].dataset.smkDetailFinding);
    });

    choices.addEventListener('keydown', (event) => {
        const options = [...choices.children];
        const from = options.indexOf(event.target);
        if (from < 0) return;
        let to;
        switch (event.key) {
            case 'ArrowDown': to = Math.min(from + 1, options.length - 1); break;
            case 'ArrowUp': to = Math.max(from - 1, 0); break;
            case 'Home': to = 0; break;
            case 'End': to = options.length - 1; break;
            default: return;
        }
        event.preventDefault();
        options[to].focus();
    });

    master.setAttribute('data-smk-enhanced', '');
    rail.hidden = false;
    findingsSection.querySelector('h2').textContent = 'Описание несоответствия';
    choose(findings[0]?.dataset.smkDetailFinding || '');
})();
