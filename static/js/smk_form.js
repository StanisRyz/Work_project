/**
 * The СМК record form's local behaviour.
 *
 * Two repeatable blocks (несоответствия and мероприятия), each a
 * `[data-block]` section with a `[data-row-list]`, a `<template>` prototype and
 * a `TOTAL_FORMS` counter; a мероприятие additionally holds repeatable
 * assignee rows. This file only clones, removes and renumbers rows, filters the
 * employee selectors by the chosen department, and keeps each measure's
 * «Связано с несоответствием» list in step with the findings above it.
 *
 * Deliberately the same row mechanics `protocol_editor.js` uses, minus what
 * only a protocol has (participants, speakers and the approval hint). The
 * «Разбить задачу по исполнителям» option is kept in step exactly as the
 * protocol editor keeps its own. It additionally holds back the submit and
 * shows the confirmation dialog, filled from the form as it stands.
 *
 * No business rule lives here, and the dialog is not the guarantee: the server
 * re-parses and re-validates everything — required fields, duplicate
 * исполнители, the department an employee really belongs to — and writes
 * nothing at all until a POST arrives carrying the confirmation flag. This
 * only spares the user a round trip.
 */
(() => {
    'use strict';

    const form = document.querySelector('[data-smk-form]');
    if (!form) return;

    const blocks = [...form.querySelectorAll('[data-block]')];

    const rowsOf = (block) => [...block.querySelector('[data-row-list]').children];

    /** Renumber one block's field names and refresh its `TOTAL_FORMS`. */
    const renumber = (block) => {
        const name = block.dataset.block;
        const rows = rowsOf(block);
        block.querySelector('[data-total]').value = rows.length;
        const badge = block.querySelector('[data-section-count]');
        if (badge) badge.textContent = rows.length;
        const pattern = new RegExp(`^${name}-\\d+`);
        rows.forEach((row, index) => {
            row.querySelectorAll('[name]').forEach((field) => {
                field.name = field.name.replace(pattern, `${name}-${index}`);
            });
        });
    };

    /**
     * Employee options are filtered by the department chosen next to them —
     * the shared `employee_picker.js`, which never clears a selection that is
     * already there and warns on the row instead, exactly as in the protocol
     * editor.
     */
    const { syncPair } = window.qualityEmployeePicker;

    /**
     * Rebuild every «Связано с несоответствием» selector from the findings
     * currently on screen.
     *
     * The value is a finding's *row index*, because the findings do not exist
     * in the database yet; the server maps that index onto the rows it kept,
     * so a link can never survive the row it pointed at being emptied. A row
     * with no text is not offered — there would be nothing to point at.
     *
     * A selection already made is preserved whenever its row is still offered,
     * including the one the server rendered into `data-selected` after a failed
     * or unconfirmed submission.
     */
    const syncNonConformityOptions = () => {
        const options = [];
        const delegated = new Set();
        form.querySelectorAll(
            '[data-block="nonconformities"] [data-row] textarea[name$="-text"]',
        ).forEach((field, index) => {
            const text = field.value.trim();
            if (!text) return;
            const row = field.closest('[data-row]');
            if (row.hasAttribute('data-design-locked') || row.querySelector('[data-design-toggle]')?.checked) {
                delegated.add(String(index));
                return;
            }
            const short = text.length > 60 ? `${text.slice(0, 60)}…` : text;
            options.push({ value: String(index), label: `№${index + 1} — ${short}` });
        });
        form.querySelectorAll('[data-non-conformity-select]').forEach((select) => {
            // `data-selected` is the server's answer and is only consulted
            // while the field has not been rebuilt yet; afterwards the live
            // value wins, so a user's own choice is never overwritten.
            const current = 'selected' in select.dataset
                ? select.dataset.selected
                : select.value;
            select.textContent = '';
            select.append(new Option('Не указано', ''));
            options.forEach((item) => select.append(new Option(item.label, item.value)));
            if (delegated.has(current)) {
                select.append(new Option('Для выбранного несоответствия поручена разработка КМ', current));
            }
            select.value = options.some((item) => item.value === current) || delegated.has(current)
                ? current : '';
            select.setCustomValidity(delegated.has(select.value)
                ? 'Выберите другое несоответствие или уберите связь.' : '');
            // Consulted once. Kept any longer, it would bring the server's
            // answer back on every keystroke in a finding — and a link the
            // author had deliberately set to «Не указано» could never be
            // removed.
            delete select.dataset.selected;
        });
    };

    /**
     * «Разбить задачу по исполнителям» is only offered from two исполнителя up.
     *
     * Presentation only: `SmkSourceForm` normalizes the flag off for a single
     * исполнитель, and the server is the authority. This just keeps the row
     * from offering a choice that would be normalized away — which would also
     * make an unchanged мероприятие look changed to `update_smk_source()`.
     */
    const syncSplitOption = (action) => {
        const toggle = action.querySelector('[data-split-checkbox]');
        if (!toggle) return;
        const named = [...action.querySelectorAll('[data-assignee-row] [data-employee-select]')]
            .filter((select) => select.value).length;
        const offered = named > 1;
        toggle.disabled = !offered;
        if (!offered) toggle.checked = false;
        const off = action.querySelector('[data-split-hint-off]');
        const on = action.querySelector('[data-split-hint-on]');
        if (off) off.hidden = toggle.checked;
        if (on) on.hidden = !toggle.checked;
    };

    const isDelegated = () => Boolean(form.querySelector('[data-design-toggle]:checked, [data-design-locked]'));

    const syncManualRows = () => {
        const delegated = isDelegated();
        const findings = [...form.querySelectorAll('[data-block="nonconformities"] [data-row]')]
            .filter((row) => row.querySelector('textarea').value.trim());
        const allDelegated = delegated && findings.length && findings.every((row) =>
            row.hasAttribute('data-design-locked') || row.querySelector('[data-design-toggle]')?.checked
        );
        form.querySelector('[data-design-manual-note]').hidden = !delegated;
        const actionBlock = form.querySelector('[data-block="actions"]');
        actionBlock.querySelectorAll('[data-row]').forEach((row) => {
            const filled = [...row.querySelectorAll('textarea, select, input[type="date"], input[name$="-id"]')]
                .some((field) => field.value.trim());
            row.hidden = Boolean(allDelegated && !filled && !row.hasAttribute('data-manual-open'));
            row.querySelectorAll('[data-manual-required]').forEach((field) => {
                field.required = !delegated || filled;
            });
        });
        actionBlock.querySelector('[data-section-count]').textContent =
            actionBlock.querySelectorAll('[data-row]:not([hidden])').length;
    };

    const syncAllPairs = () => {
        form.querySelectorAll('[data-design-toggle]').forEach((toggle) => {
            const author = toggle.closest('[data-row]').querySelector('[data-design-author]');
            author.hidden = !toggle.checked;
            author.querySelectorAll('select').forEach((select) => {
                select.disabled = !toggle.checked;
                select.required = toggle.checked;
            });
        });
        form.querySelectorAll('[data-employee-pair]').forEach((pair) => {
            if (!pair.closest('[hidden]')) syncPair(pair);
        });
        form.querySelectorAll('[data-block="actions"] [data-row]').forEach(syncSplitOption);
        syncManualRows();
    };

    form.addEventListener('click', (event) => {
        const target = event.target;
        if (target.matches('[data-add-row]')) {
            const block = target.closest('[data-block]');
            const list = block.querySelector('[data-row-list]');
            let added = block.dataset.block === 'actions' ? list.querySelector('[data-row][hidden]') : null;
            if (!added) {
                list.append(block.querySelector('[data-row-template]').content.cloneNode(true));
                added = list.lastElementChild;
            }
            if (block.dataset.block === 'actions') added.setAttribute('data-manual-open', '');
            renumber(block);
            syncAllPairs();
            syncNonConformityOptions();
            added.querySelector('textarea').focus();
            return;
        }
        if (target.matches('[data-remove-row]')) {
            const block = target.closest('[data-block]');
            const list = block.querySelector('[data-row-list]');
            // The server requires at least one row in both blocks, so the last
            // one stays and is simply cleared.
            const rows = rowsOf(block);
            const row = target.closest('[data-row]');
            if (rows.length > 1) {
                if (block.dataset.block === 'nonconformities') {
                    const removed = rows.indexOf(row);
                    // Keep each link attached to its finding when row indices shift.
                    form.querySelectorAll('[data-non-conformity-select]').forEach((select) => {
                        if (!select.value) return;
                        const position = Number(select.value);
                        select.dataset.selected = position === removed
                            ? '' : String(position - (position > removed ? 1 : 0));
                    });
                }
                row.remove();
                block.querySelector('[data-add-row]').focus();
            } else {
                row.removeAttribute('data-manual-open');
                // Cleared, not removed — and the hidden identity goes with the
                // content: what is left is a new empty row, not the measure
                // that used to be there.
                list.querySelectorAll(
                    'textarea, input[type="date"], input[type="hidden"], select',
                ).forEach((field) => { field.value = ''; });
                list.querySelectorAll('input[type="checkbox"]').forEach((field) => {
                    field.checked = false;
                });
                // A cleared мероприятие keeps one empty исполнитель row, as a
                // new one starts with — not the whole list of the old one.
                list.querySelectorAll('[data-assignee-list]').forEach((assignees) => {
                    [...assignees.querySelectorAll('[data-assignee-row]')]
                        .slice(1)
                        .forEach((row) => row.remove());
                });
            }
            renumber(block);
            syncAllPairs();
            syncNonConformityOptions();
            return;
        }
        if (target.matches('[data-add-assignee]')) {
            const action = target.closest('[data-row]');
            const template = form.querySelector('[data-assignee-template]');
            const list = action.querySelector('[data-assignee-list]');
            list.append(template.content.cloneNode(true));
            renumber(target.closest('[data-block]'));
            syncAllPairs();
            list.lastElementChild.querySelector('[data-department-select]').focus();
            return;
        }
        if (target.matches('[data-remove-assignee]')) {
            const list = target.closest('[data-assignee-list]');
            if (list.querySelectorAll('[data-assignee-row]').length > 1) {
                target.closest('[data-assignee-row]').remove();
            } else {
                list.querySelectorAll('select').forEach((select) => { select.value = ''; });
            }
            syncAllPairs();
        }
    });

    form.addEventListener('change', (event) => {
        if (event.target.matches('[data-design-toggle]')) {
            syncAllPairs();
            syncNonConformityOptions();
            return;
        }
        if (event.target.matches('[data-non-conformity-select]')) syncNonConformityOptions();
        syncManualRows();
        if (event.target.matches('[data-split-checkbox]')) {
            // Only the hint under it changes; nothing else in the editor
            // depends on how a measure will be executed.
            syncSplitOption(event.target.closest('[data-row]'));
            return;
        }
        const pair = event.target.closest('[data-employee-pair]');
        if (pair) {
            syncPair(pair);
            // Naming a second исполнитель is what makes splitting meaningful;
            // without this the option stayed disabled until yet another row
            // was added.
            const action = pair.closest('[data-block="actions"] [data-row]');
            if (action) syncSplitOption(action);
        }
    });

    // Typing a finding changes what the measures below may point at. `input`
    // rather than `change`, so the list follows the text as it is written.
    form.addEventListener('input', (event) => {
        if (event.target.matches('[data-block="nonconformities"] textarea')) {
            syncNonConformityOptions();
        }
        if (event.target.matches('[data-block] textarea')) syncManualRows();
    });

    // ------------------------------------------------------------ confirmation

    const dialog = form.querySelector('[data-smk-confirm]');

    /**
     * Fill the dialog from the form as it stands right now.
     *
     * Counts a row only if it carries text, and an исполнитель only if one is
     * named — the same rows the server would keep — so the summary cannot
     * promise more than would actually be created. Names are read from the
     * selected `<option>`, deduplicated in the order they appear.
     */
    const fillSummary = () => {
        // Scoped by block, so «несоответствия» and «мероприятия» are counted
        // apart even though both name their text field `…-text`.
        const filled = (block) => [...form.querySelectorAll(
            `[data-block="${block}"] [data-row] textarea[name$="-text"]`,
        )].filter((field) => field.value.trim()).length;

        const origin = form.querySelector('[name="origin"]');
        const originLabel = origin && origin.selectedIndex > 0
            ? origin.options[origin.selectedIndex].textContent.trim()
            : '—';

        const assignees = [];
        form.querySelectorAll('[data-assignee-row] [data-employee-select]').forEach((select) => {
            if (!select.value) return;
            const label = select.options[select.selectedIndex].textContent.trim();
            if (label && !assignees.includes(label)) assignees.push(label);
        });

        const set = (selector, text) => {
            const node = dialog.querySelector(selector);
            if (node) node.textContent = text;
        };
        const auditDate = form.querySelector('[name="audit_date"]');
        const department = form.querySelector('[name="department"]');
        const departmentLabel = department && department.selectedIndex > 0
            ? department.options[department.selectedIndex].textContent.trim()
            : '—';
        set('[data-smk-confirm-origin]', originLabel);
        set('[data-smk-confirm-department]', departmentLabel);
        set('[data-smk-confirm-date]', auditDate && auditDate.value
            ? auditDate.value.split('-').reverse().join('.')
            : '—');
        set('[data-smk-confirm-nonconformities]', String(filled('nonconformities')));
        set('[data-smk-confirm-actions]', String(filled('actions')));
        const authors = [...form.querySelectorAll('[data-design-toggle]:checked')]
            .map((toggle) => toggle.closest('[data-row]').querySelector('[data-employee-select]'))
            .filter((select) => select.value)
            .map((select) => select.selectedOptions[0].textContent.trim());
        set('[data-smk-confirm-design]', authors.length ? authors.join(', ') : '—');
        set('[data-smk-confirm-assignees]', assignees.length ? assignees.join(', ') : '—');
    };

    if (dialog && typeof dialog.showModal === 'function') {
        // The server renders the dialog with a plain `open` attribute so the
        // step works without JavaScript; re-open it modally so both paths look
        // and behave the same once scripting is available.
        if (dialog.open) {
            dialog.close();
            dialog.showModal();
        }

        form.addEventListener('submit', (event) => {
            // The dialog's own «Создать» is a submit button carrying the
            // confirmation flag as its value — letting it through is exactly
            // how the confirmed POST is made.
            if (event.submitter && event.submitter.hasAttribute('data-smk-confirm-accept')) {
                return;
            }
            event.preventDefault();
            // A dialog makes the page behind it inert, so the browser must
            // point at a missing required field first.
            if (typeof form.reportValidity === 'function' && !form.reportValidity()) return;
            fillSummary();
            dialog.showModal();
        });

        dialog.querySelector('[data-smk-confirm-cancel]').addEventListener('click', () => {
            dialog.close();
        });
    }

    blocks.forEach(renumber);
    syncAllPairs();
    syncNonConformityOptions();
})();
