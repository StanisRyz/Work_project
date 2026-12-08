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
        const options = new Map();
        rowsOf(findingsBlock).forEach((row, index) => {
            const text = findingText(row);
            if (!text) return;
            const short = text.length > 60 ? `${text.slice(0, 60)}…` : text;
            options.set(String(index), `№${index + 1} — ${short}`);
        });
        form.querySelectorAll('select[data-non-conformity-select]').forEach((select) => {
            const current = select.dataset.selected ?? select.value;
            const missing = current !== '' && !options.has(current);
            select.replaceChildren(new Option('Не указано', ''));
            options.forEach((label, value) => select.append(new Option(label, value)));
            if (missing) select.append(new Option('Выбранное несоответствие не заполнено', current));
            select.value = current;
            select.setCustomValidity(missing ? 'Заполните или выберите другое несоответствие.' : '');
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
        if (!toggle || wantsDesign(action)) return;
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

    const master = form.querySelector('[data-smk-editor-master]');
    const findingsBlock = form.querySelector('[data-block="nonconformities"]');
    const actionsBlock = form.querySelector('[data-block="actions"]');
    const rail = master.querySelector('[data-smk-editor-rail]');
    const choices = rail.querySelector('[data-smk-choices]');
    const addAction = actionsBlock.querySelector('[data-add-row]');
    const addFinding = rail.querySelector('[data-add-row]');
    const actionLimit = Number(actionsBlock.dataset.rowLimit);
    const findingLimit = Number(findingsBlock.dataset.rowLimit);
    const emptyNote = actionsBlock.querySelector('[data-smk-group-empty]');
    const buttons = new WeakMap();
    let activeFinding;
    let groupChoice;

    const findingText = (row) => row.querySelector('textarea').value.trim();
    const actionLink = (row) => row.querySelector('[data-non-conformity-select]').value;
    const wantsDesign = (row) => Boolean(row.querySelector('[data-design-toggle]')?.checked);
    const rowFilled = (row) => row.hasAttribute('data-saved-design') || wantsDesign(row) ||
        [...row.querySelectorAll('textarea, select, input[type="date"], input[name$="-id"]')]
            .some((field) => !field.disabled && !field.matches('[data-non-conformity-select]') && field.value.trim());

    const chosenFinding = (row, findings = rowsOf(findingsBlock)) => {
        if (actionLink(row) === '') return null;
        return findings[Number(actionLink(row))] || null;
    };

    const choiceButton = (row) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'smk-master__choice';
        button.setAttribute('aria-controls', 'smk-findings smk-measures');
        const title = document.createElement('strong');
        const snippet = document.createElement('span');
        snippet.className = 'smk-master__snippet';
        button.append(title, snippet, document.createElement('small'));
        button.addEventListener('click', () => {
            activeFinding = row;
            syncMaster();
        });
        return button;
    };

    const syncMaster = () => {
        const findings = rowsOf(findingsBlock);
        const actions = rowsOf(actionsBlock);
        const grouped = new Map();
        actions.filter((row) => !row.hidden).forEach((row) => {
            const finding = chosenFinding(row, findings);
            if (!grouped.has(finding)) grouped.set(finding, []);
            grouped.get(finding).push(row);
        });
        if (activeFinding === undefined || (activeFinding && !findings.includes(activeFinding))) {
            activeFinding = findings[0] || null;
        }
        const desired = findings.map((row, index) => {
            if (!buttons.has(row)) buttons.set(row, choiceButton(row));
            const button = buttons.get(row);
            const linked = grouped.get(row) || [];
            const error = row.querySelector('.field-error') ||
                linked.some((action) => action.querySelector('.field-error'));
            button.children[0].textContent = `Несоответствие №${index + 1}`;
            const excerpt = findingText(row);
            button.children[1].textContent = excerpt.length > 140 ? `${excerpt.slice(0, 140)}…`
                : excerpt || 'Текст пока не введён';
            button.children[2].textContent = error ? 'Проверьте поля' : `КМ: ${linked.length}`;
            button.setAttribute('aria-pressed', String(row === activeFinding));
            button.toggleAttribute('data-smk-error', Boolean(error));
            row.toggleAttribute('data-smk-other', row !== activeFinding);
            row.querySelector('.protocol-line__number').dataset.smkNumber = index + 1;
            return button;
        });
        groupChoice ||= choiceButton(null);
        groupChoice.children[0].textContent = 'КМ без привязки';
        groupChoice.children[1].textContent = 'Общие для записи';
        const general = grouped.get(null) || [];
        const generalError = general.some((row) => row.querySelector('.field-error'));
        groupChoice.children[2].textContent = generalError ? 'Проверьте поля' : `КМ: ${general.length}`;
        groupChoice.toggleAttribute('data-smk-error', generalError);
        groupChoice.setAttribute('aria-pressed', String(activeFinding === null));
        desired.push(groupChoice);
        [...choices.children].filter((button) => !desired.includes(button)).forEach((button) => button.remove());
        desired.forEach((button, index) => {
            if (choices.children[index] !== button) choices.insertBefore(button, choices.children[index] || null);
        });

        findingsBlock.toggleAttribute('data-smk-other', activeFinding === null);
        let visible = 0;
        actions.forEach((row, index) => {
            const matches = chosenFinding(row, findings) === activeFinding;
            row.toggleAttribute('data-smk-other', !matches);
            row.querySelector('.protocol-line__number').dataset.smkNumber = index + 1;
            if (matches && !row.hidden) visible += 1;
        });
        actionsBlock.querySelector('[data-section-count]').textContent = visible;
        emptyNote.hidden = visible > 0;
        emptyNote.textContent = activeFinding
            ? findingText(activeFinding)
                ? 'По этому несоответствию ещё нет мероприятий.'
                : 'Сначала опишите несоответствие, затем добавьте мероприятия.'
            : 'Общих мероприятий без привязки нет.';
        addAction.disabled = actions.length >= actionLimit && !actions.some((row) => row.hidden);
        addFinding.disabled = findings.length >= findingLimit;
    };

    form.querySelector('a[href="#smk-findings"]')?.addEventListener('click', () => {
        if (activeFinding === null) {
            activeFinding = rowsOf(findingsBlock)[0] || null;
            syncMaster();
        }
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

    const revealRow = (field) => {
        const row = field.closest('[data-row]');
        if (!row) return false;
        const block = row.closest('[data-block]');
        activeFinding = block === findingsBlock ? row : chosenFinding(row);
        syncMaster();
        return true;
    };
    let invalidBatch = false;
    form.addEventListener('invalid', (event) => {
        // Reveal the first invalid control before the native browser validator
        // tries to focus it. Other controls in this same pass must not move us.
        if (invalidBatch) return;
        invalidBatch = true;
        queueMicrotask(() => { invalidBatch = false; });
        revealRow(event.target);
    }, true);

    const syncActionRows = () => {
        rowsOf(actionsBlock).forEach((row) => {
            const filled = rowFilled(row);
            row.hidden = !filled && !row.hasAttribute('data-row-open') && !row.querySelector('.field-error');
            row.querySelectorAll('[data-manual-required], [data-assignee-row] select').forEach((field) => {
                field.required = filled && !field.disabled;
            });
        });
        syncMaster();
    };

    const syncActionMode = (row) => {
        const manual = row.querySelector('[data-manual-fields]');
        if (!manual) return;
        const delegated = wantsDesign(row);
        const author = row.querySelector('[data-design-author]');
        if (author) {
            author.hidden = !delegated;
            author.querySelectorAll('select').forEach((select) => {
                select.disabled = !delegated;
                select.required = delegated;
            });
        }
        manual.hidden = delegated;
        manual.querySelectorAll('input, textarea, select').forEach((field) => { field.disabled = delegated; });
        row.querySelector('select[data-non-conformity-select]').required = delegated;
        syncSplitOption(row);
    };

    const syncAllPairs = () => {
        rowsOf(actionsBlock).forEach(syncActionMode);
        form.querySelectorAll('[data-employee-pair]').forEach((pair) => {
            if (!pair.closest('[hidden]')) syncPair(pair);
        });
        syncActionRows();
    };

    form.addEventListener('click', (event) => {
        const target = event.target;
        if (target.matches('[data-add-row]:not(:disabled)')) {
            const block = target.hasAttribute('data-smk-add-finding') ? findingsBlock : target.closest('[data-block]');
            const list = block.querySelector('[data-row-list]');
            let added = block === actionsBlock ? rowsOf(block).find((row) => row.hidden && !rowFilled(row)) : null;
            if (!added) {
                list.append(block.querySelector('[data-row-template]').content.cloneNode(true));
                added = list.lastElementChild;
            }
            if (block === actionsBlock) {
                added.setAttribute('data-row-open', '');
                const select = added.querySelector('[data-non-conformity-select]');
                select.dataset.selected = activeFinding ? String(rowsOf(findingsBlock).indexOf(activeFinding)) : '';
            } else {
                activeFinding = added;
            }
            renumber(block);
            syncNonConformityOptions();
            syncAllPairs();
            added.querySelector('textarea').focus();
            return;
        }
        if (target.matches('[data-remove-row]')) {
            const block = target.closest('[data-block]');
            const rows = rowsOf(block);
            const row = target.closest('[data-row]');
            const removed = rows.indexOf(row);
            if (block === findingsBlock) {
                for (const field of form.querySelectorAll('[data-non-conformity-select]')) {
                    if (field.value === '') continue;
                    const position = Number(field.value);
                    const next = position === removed ? '' : String(position - (position > removed ? 1 : 0));
                    if (field.matches('select')) field.dataset.selected = next;
                    else field.value = next;
                }
            }
            if (rows.length === 1) row.replaceWith(block.querySelector('[data-row-template]').content.cloneNode(true));
            else row.remove();
            if (block === findingsBlock) activeFinding = rowsOf(block)[Math.min(removed, rowsOf(block).length - 1)];
            renumber(block);
            syncNonConformityOptions();
            syncAllPairs();
            if (block === findingsBlock) (buttons.get(activeFinding) || groupChoice).focus();
            else (addAction.disabled ? groupChoice : addAction).focus();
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
            return;
        }
        if (event.target.matches('select[data-non-conformity-select]')) {
            syncNonConformityOptions();
            revealRow(event.target);
            event.target.focus();
        }
        syncActionRows();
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
        if (event.target.matches('[data-block] textarea')) syncActionRows();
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
        )].filter((field) => !field.disabled && field.value.trim()).length;

        const origin = form.querySelector('[name="origin"]');
        const originLabel = origin && origin.selectedIndex > 0
            ? origin.options[origin.selectedIndex].textContent.trim()
            : '—';

        const assignees = [];
        form.querySelectorAll('[data-assignee-row] [data-employee-select]').forEach((select) => {
            if (select.disabled || !select.value) return;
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
        set('[data-smk-confirm-design-count]', String(authors.length));
        set('[data-smk-confirm-design]', authors.length ? [...new Set(authors)].join(', ') : '—');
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
    syncNonConformityOptions();
    syncAllPairs();
    master.setAttribute('data-smk-enhanced', '');
    rail.hidden = false;
    const firstError = form.querySelector('[data-smk-editor-master] [data-row] .field-error');
    if (firstError && revealRow(firstError)) {
        const scope = firstError.matches('[data-design-error]')
            ? firstError.closest('[data-row]')?.querySelector('[data-design-author]')
            : firstError.closest('.protocol-action-row__assignees-body');
        const field = firstError.closest('label')?.querySelector('textarea, input, select') ||
            scope?.querySelector('[data-employee-select]:not(:disabled)') ||
            scope?.querySelector('[data-department-select]:not(:disabled)') ||
            firstError.closest('[data-row]')?.querySelector('textarea:not(:disabled), [data-design-toggle]');
        field?.focus();
    }
})();
