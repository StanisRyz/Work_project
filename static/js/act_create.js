// Registered rather than bound directly, so the same setup runs on first load
// and again after a live fragment replacement. `claim()` keeps it idempotent.
const initialiseActDefectFormset = (root) => {
    const scope = root || document;
    const actForm = scope.querySelector ? scope.querySelector('.act-form') : null;
    const formset = scope.querySelector ? scope.querySelector('[data-defect-formset]') : null;
    if (!actForm || !formset || !window.qualityFragments.claim(formset)) {
        return;
    }

    const list = formset.querySelector('[data-defect-form-list]');
    const template = formset.querySelector('[data-empty-defect-form]');
    const addButton = formset.querySelector('[data-add-defect]');
    const totalForms = formset.querySelector('input[name$="-TOTAL_FORMS"]');
    const nav = formset.querySelector('[data-defect-nav]');
    const navList = formset.querySelector('[data-defect-nav-list]');
    const hasSelector = Boolean(nav && navList);
    const entries = new Map();
    let nextPanelId = 0;
    let activeBlock = null;
    const listedBlocks = () => [...list.querySelectorAll('.defect-form-block')]
        .filter((block) => !block.hidden);

    const summaryFor = (block) => {
        const selectedLabel = (name) => {
            const select = block.querySelector(`select[name$="-${name}"]`);
            return select?.value ? select.selectedOptions[0]?.textContent.trim() || '' : '';
        };
        const znp = block.querySelector('input[name$="-znp_number"]')?.value.trim();
        const workshop = selectedLabel('workshop');
        return {
            type: selectedLabel('defect_type') || 'Вид дефекта не указан',
            meta: [workshop, znp ? `ЗНП ${znp}` : ''].filter(Boolean).join(' · ') || 'Выберите цех/поставщика',
        };
    };

    const updateEntry = (block) => {
        const entry = entries.get(block);
        if (!entry) return;
        const { type, meta } = summaryFor(block);
        entry.copy.textContent = type;
        entry.copy.title = type;
        entry.meta.textContent = meta;
        entry.error.hidden = !block.querySelector('.errorlist, .field--invalid');
    };

    const selectBlock = (block) => {
        if (!entries.has(block)) return;
        activeBlock = block;
        for (const [item, { button }] of entries) {
            const selected = item === block;
            item.toggleAttribute('data-defect-active', selected);
            button.setAttribute('aria-current', String(selected));
            button.tabIndex = selected ? 0 : -1;
        }
    };

    const syncEntries = (blocks) => {
        if (!hasSelector) return;
        for (const [block, { button }] of entries) {
            if (!blocks.includes(block)) {
                button.remove();
                block.removeAttribute('data-defect-active');
                entries.delete(block);
            }
        }
        blocks.forEach((block, index) => {
            if (!entries.has(block)) {
                block.id = `act-defect-panel-${++nextPanelId}`;
                const title = block.querySelector('[data-defect-title]');
                title.id = `${block.id}-title`;
                title.tabIndex = -1;
                block.setAttribute('aria-labelledby', title.id);
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'act-case-tile';
                button.setAttribute('aria-controls', block.id);
                const indexLabel = document.createElement('span');
                indexLabel.className = 'act-case-index';
                const copy = document.createElement('span');
                copy.className = 'act-case-copy';
                const meta = document.createElement('span');
                meta.className = 'act-case-meta';
                const error = document.createElement('span');
                error.className = 'act-case-status act-case-status--error';
                error.textContent = 'Проверьте поля';
                button.append(indexLabel, copy, meta, error);
                button.addEventListener('click', () => selectBlock(block));
                entries.set(block, { button, indexLabel, copy, meta, error });
            }
            const entry = entries.get(block);
            if (navList.children[index] !== entry.button) {
                navList.insertBefore(entry.button, navList.children[index] || null);
            }
            entry.indexLabel.textContent = String(index + 1).padStart(2, '0');
            updateEntry(block);
        });
        selectBlock(blocks.includes(activeBlock) ? activeBlock : blocks[0]);
    };


    if (!list || !template || !addButton || !totalForms) {
        return;
    }

    let nextErrorId = 0;
    const setFieldError = (field, message = '') => {
        const label = field.closest('label');
        if (!label) {
            return;
        }
        let error = label.querySelector('[data-client-field-error]');
        if (message) {
            label.classList.add('field--invalid');
            if (!error) {
                error = document.createElement('span');
                error.className = 'client-field-error';
                error.dataset.clientFieldError = '';
                error.id = `act-client-error-${++nextErrorId}`;
                const descriptions = field.getAttribute('aria-describedby');
                field.setAttribute('aria-describedby', [descriptions, error.id].filter(Boolean).join(' '));
                label.append(error);
            }
            error.textContent = message;
            field.setAttribute('aria-invalid', 'true');
        } else {
            label.classList.remove('field--invalid');
            if (error) {
                const descriptions = (field.getAttribute('aria-describedby') || '').split(/\s+/)
                    .filter((id) => id && id !== error.id);
                if (descriptions.length) field.setAttribute('aria-describedby', descriptions.join(' '));
                else field.removeAttribute('aria-describedby');
                if (!label.querySelector('.errorlist')) field.removeAttribute('aria-invalid');
                error.remove();
            }
        }
        updateEntry(field.closest('.defect-form-block'));
    };

    const validateField = (field, showRequired = false) => {
        const value = field.value.trim();
        let message = '';
        if (showRequired && field.required && !value) {
            message = 'Заполните поле.';
        } else if (value && ['znp_number', 'party_number'].some((name) => field.name.endsWith(name)) && !/^[0-9/-]+$/.test(value)) {
            message = 'Допустимы только цифры, дефис и слэш.';
        } else if (value && field.type === 'number' && (!/^\d+$/.test(value) || Number(value) < 0)) {
            message = 'Введите целое неотрицательное число.';
        }

        if (!message && field.name.endsWith('nonconforming_quantity')) {
            const block = field.closest('.defect-form-block');
            const checkedField = block?.querySelector('input[name$="checked_quantity"]');
            if (checkedField?.value && Number(value) > Number(checkedField.value)) {
                message = 'Количество несоответствующей продукции не может превышать количество проверенной продукции.';
            }
        }
        if (!message && showRequired && !field.validity.valid) message = field.validationMessage;
        setFieldError(field, message);
        return !message;
    };

    const validateBlockQuantities = (block) => {
        block?.querySelectorAll('input[name$="checked_quantity"], input[name$="nonconforming_quantity"]')
            .forEach((field) => validateField(field));
    };

    const getWorkshopSelect = (block) => block?.querySelector('select[name$="-workshop"]') || null;

    // Presentation only. The whole workshop rule set — which fields apply, which
    // are required, which defect types are accepted — is built by
    // `acts/workshops.py` and read from here; the backend validates it again and
    // is the only authority. Never restate a rule in this file.
    const workshopProfiles = (() => {
        const config = formset.querySelector('#defect-workshop-profiles');
        try {
            return config ? JSON.parse(config.textContent) : {};
        } catch (error) {
            return {};
        }
    })();

    const syncDefectTypeOptions = (block, profile) => {
        const select = block.querySelector('select[name$="-defect_type"]');
        if (!select) {
            return;
        }
        const allowedCodes = profile ? profile.defect_types : null;
        let selectedIsHidden = false;
        [...select.options].forEach((option) => {
            const allowed = !option.value
                || !allowedCodes
                || allowedCodes.includes(option.dataset.defectCode);
            option.hidden = !allowed;
            option.disabled = !allowed && Boolean(option.value);
            if (!allowed && option.selected) {
                selectedIsHidden = true;
            }
        });
        if (selectedIsHidden) {
            select.value = '';
        }
    };

    // The date of detection sits in the group the profile names, ordered the way
    // the profile lists its fields: under МП first in «Результат контроля»,
    // before the two quantities; under ПиР after the defect type in «Контроль».
    const syncDetectedAtPlacement = (block, profile) => {
        const detectedAt = block.querySelector('[data-defect-field="detected_at"]');
        const target = profile
            ? block.querySelector(`[data-defect-group="${profile.detected_at_group}"]`)
            : null;
        if (!detectedAt || !target) {
            return;
        }
        const rank = (name) => {
            const index = profile.fields.indexOf(name);
            return index === -1 ? Number.MAX_SAFE_INTEGER : index;
        };
        const successor = [...target.querySelectorAll('[data-defect-field]')].find(
            (label) => label !== detectedAt && rank(label.dataset.defectField) > rank('detected_at'),
        );
        if (successor) {
            target.insertBefore(detectedAt, successor);
        } else {
            target.append(detectedAt);
        }
    };

    const syncWorkshopVisibility = (block) => {
        const select = getWorkshopSelect(block);
        if (!block || !select) {
            return;
        }
        const profile = workshopProfiles[select.value] || null;
        const isChosen = Boolean(profile);
        block.querySelectorAll('[data-defect-collapsible]').forEach((element) => {
            element.hidden = !isChosen;
        });
        // Until a workshop is chosen the collapsible groups above already hide
        // everything but the workshop select itself, and the server-rendered
        // `required` attributes stay as Django wrote them.
        if (isChosen) {
            block.querySelectorAll('[data-defect-field]').forEach((label) => {
                const name = label.dataset.defectField;
                const field = label.querySelector('input, select, textarea');
                const applies = profile.fields.includes(name);
                label.hidden = !applies;
                if (!field) {
                    return;
                }
                field.required = applies && profile.required.includes(name);
                if (!applies && field.value) {
                    field.value = '';
                    setFieldError(field, '');
                }
            });
        }
        const legend = block.querySelector('[data-defect-legend]');
        if (legend) {
            if (!legend.dataset.legendDefault) {
                legend.dataset.legendDefault = legend.textContent;
            }
            legend.textContent = isChosen ? profile.legend : legend.dataset.legendDefault;
        }
        syncDetectedAtPlacement(block, profile);
        syncDefectTypeOptions(block, profile);
    };

    const syncAllWorkshopVisibility = () => {
        list.querySelectorAll('.defect-form-block:not([hidden])').forEach(syncWorkshopVisibility);
    };

    const syncWorkshopSelection = (force = false) => {
        const blocks = [...list.querySelectorAll('.defect-form-block:not([hidden])')];
        const first = getWorkshopSelect(blocks[0]);
        const chosen = first?.value || '';
        addButton.disabled = !workshopProfiles[chosen];
        const hint = formset.querySelector('[data-add-defect-hint]');
        if (hint) hint.hidden = !addButton.disabled;
        blocks.slice(1).forEach((block) => {
            const select = getWorkshopSelect(block);
            if (!select) return;
            const existingLegacy = formset.dataset.legacyWorkshops === 'true'
                && block.querySelector('input[name$="-id"]')?.value;
            if (existingLegacy && !force) return;
            select.value = chosen;
            select.setAttribute('aria-readonly', 'true');
            [...select.options].forEach((option) => { option.disabled = option.value !== chosen; });
        });
        syncAllWorkshopVisibility();
    };

    const reindexForms = () => {
        const blocks = list.querySelectorAll('.defect-form-block');
        blocks.forEach((block, index) => {
            block.querySelectorAll('[name], [id], [for], [aria-describedby]').forEach((element) => {
                ['name', 'id', 'for', 'aria-describedby'].forEach((attribute) => {
                    const value = element.getAttribute(attribute);
                    if (!value) {
                        return;
                    }
                    element.setAttribute(attribute, value.replace(/defects-\d+-/g, `defects-${index}-`));
                });
            });
        });
        totalForms.value = blocks.length;
    };

    const defectWord = (count) => {
        const lastTwo = count % 100;
        const last = count % 10;
        if (lastTwo >= 11 && lastTwo <= 14) {
            return 'дефектов';
        }
        if (last === 1) {
            return 'дефект';
        }
        return last >= 2 && last <= 4 ? 'дефекта' : 'дефектов';
    };

    // A block marked for deletion stays in the form only to post its DELETE
    // flag. Its fields must leave constraint validation: a `required` field
    // the user can no longer see makes the browser refuse the submission
    // without a word — «Сохранить» simply did nothing after a newly added
    // defect was removed. Disabled fields are not validated and not posted,
    // and Django skips the validation of a deleted form anyway.
    const retireBlock = (block) => {
        block.hidden = true;
        block.querySelectorAll('input:not([type="hidden"]), select, textarea').forEach((field) => {
            if (!field.name.endsWith('-DELETE')) {
                field.disabled = true;
            }
        });
    };

    const syncDefectUi = () => {
        const visibleBlocks = [...list.querySelectorAll('.defect-form-block')]
            .filter((block) => !block.hidden);
        const suffix = defectWord(visibleBlocks.length);
        const count = formset.querySelector('[data-defect-count]');
        if (count) {
            count.textContent = `${visibleBlocks.length} ${suffix}`;
        }
        visibleBlocks.forEach((block, index) => {
            const title = block.querySelector('[data-defect-title]');
            if (title) {
                title.textContent = `Дефект ${index + 1}`;
            }
        });
        syncEntries(visibleBlocks);
    };

    navList?.addEventListener('keydown', (event) => {
        const buttons = [...navList.querySelectorAll('button')];
        const index = buttons.indexOf(event.target);
        if (index < 0 || !buttons.length) return;
        let next;
        switch (event.key) {
            case 'ArrowDown': next = (index + 1) % buttons.length; break;
            case 'ArrowUp': next = (index + buttons.length - 1) % buttons.length; break;
            case 'Home': next = 0; break;
            case 'End': next = buttons.length - 1; break;
            default: return;
        }
        event.preventDefault();
        buttons[next].click();
        buttons[next].focus();
    });

    const rememberStructuralEdit = (event) => {
        if (event.isTrusted) {
            window.qualityUnsavedGuard?.markDirty();
            window.qualityFormDrafts?.saveNow(actForm);
        }
    };

    addButton.addEventListener('click', (event) => {
        if (addButton.disabled) return;
        const index = Number.parseInt(totalForms.value, 10);
        const html = template.innerHTML.replace(/__prefix__/g, index);
        list.insertAdjacentHTML('beforeend', html);
        totalForms.value = index + 1;
        syncWorkshopSelection();
        syncDefectUi();
        if (event.isTrusted && hasSelector) {
            const added = listedBlocks().at(-1);
            selectBlock(added);
            const firstField = [...added.querySelectorAll('input:not([type="hidden"]), select, textarea')].find(
                field => !field.disabled && !field.closest('[hidden]') && field.getAttribute('aria-readonly') !== 'true',
            );
            (firstField || entries.get(added)?.button)?.focus();
        }
        rememberStructuralEdit(event);
    });

    actForm.addEventListener('input', (event) => {
        const field = event.target;
        if (field.matches('input, textarea')) {
            validateField(field, false);
            validateBlockQuantities(field.closest('.defect-form-block'));
        }
    });

    actForm.addEventListener('change', (event) => {
        const field = event.target;
        if (field.matches('select[name$="-workshop"]')) {
            syncWorkshopSelection(event.isTrusted && field.closest('.defect-form-block') === listedBlocks()[0]);
            listedBlocks().forEach(updateEntry);
        }
        if (field.matches('select, input[type="date"]')) {
            validateField(field, false);
        }
    });

    actForm.addEventListener('blur', (event) => {
        if (event.target.matches('input, select, textarea')) {
            validateField(event.target, false);
        }
    }, true);

    actForm.addEventListener('submit', (event) => {
        const fields = [...actForm.querySelectorAll('input:not([type="hidden"]), select, textarea')]
            .filter((field) => !field.closest('[hidden]'));
        const invalid = fields.filter((field) => !field.disabled && !validateField(field, true));
        if (invalid.length) {
            event.preventDefault();
            selectBlock(invalid[0].closest('.defect-form-block'));
            invalid[0].focus();
        }
    });

    list.addEventListener('click', (event) => {
        const removeButton = event.target.closest('[data-remove-defect]');
        if (!removeButton) {
            return;
        }

        const block = removeButton.closest('.defect-form-block');
        const visibleBlocks = [...list.querySelectorAll('.defect-form-block')]
            .filter((formBlock) => !formBlock.hidden);
        if (!block || visibleBlocks.length <= 1) {
            return;
        }

        const index = visibleBlocks.indexOf(block);
        const replacement = visibleBlocks[index + 1] || visibleBlocks[index - 1];
        const wasActive = block === activeBlock;
        const deleteField = block.querySelector('input[name$="-DELETE"]');
        if (deleteField) {
            deleteField.checked = true;
            retireBlock(block);
        } else {
            block.remove();
            reindexForms();
        }
        syncWorkshopSelection();
        syncDefectUi();
        if (wasActive && replacement) {
            selectBlock(replacement);
            if (event.isTrusted) entries.get(replacement)?.button.focus();
        }
        rememberStructuralEdit(event);
    });

    // A page re-rendered after a rejected edit keeps the defects the user had
    // already removed marked for deletion: keep them out of sight too.
    list.querySelectorAll('input[name$="-DELETE"]').forEach((field) => {
        if (field.checked) {
            retireBlock(field.closest('.defect-form-block'));
        }
    });
    syncWorkshopSelection();
    syncDefectUi();
    if (hasSelector) {
        const hint = formset.querySelector('[data-add-defect-hint]');
        nav.append(addButton);
        if (hint) nav.append(hint);
        nav.hidden = false;
        formset.dataset.defectSelectorReady = '';
        // Browser-native validation cannot focus a CSS-hidden panel. Validate
        // all applicable fields (including those panels) and reveal the first
        // invalid panel before focusing it. The server still validates all data.
        actForm.noValidate = true;
        const failed = listedBlocks().find((block) => block.querySelector('.errorlist'));
        if (failed) {
            selectBlock(failed);
            const firstError = actForm.querySelector('.errorlist');
            if (failed.contains(firstError)) {
                const field = firstError.closest('label')?.querySelector('input, select, textarea');
                (field || failed.querySelector('[data-defect-title]'))?.focus();
            }
        }
    }
};

window.qualityFragments.register("actDefectFormset", initialiseActDefectFormset);

const showEarlierActDrafts = () => {
    const form = document.querySelector('form[data-act-draft-prefix]');
    if (!form) return;

    // form_drafts.js has already expired old entries and offered the draft
    // matching this exact version. Read the other versions for copying only.
    const storagePrefix = 'quality-draft:v1:';
    const legacyKey = `${storagePrefix}${form.dataset.actDraftPrefix}`;
    const currentKey = `${storagePrefix}${form.dataset.draftKey}`;
    const drafts = [];
    try {
        const storage = window.localStorage;
        for (const key of Object.keys(storage)) {
            if (key === currentKey || (key !== legacyKey && (
                !key.startsWith(`${legacyKey}:`) || !/^[0-9a-f]{64}$/.test(key.slice(legacyKey.length + 1))
            ))) continue;
            const draft = JSON.parse(storage.getItem(key));
            if (Array.isArray(draft?.fields) && Number.isFinite(draft.savedAt)) {
                drafts.push(draft);
            }
        }
    } catch (error) {
        return;
    }
    if (!drafts.length) return;

    const template = form.querySelector('[data-empty-defect-form]');
    const controls = [...form.elements, ...template.content.querySelectorAll('[name]')];
    const byName = new Map(controls.map((control) => [control.name, control]));
    const textOf = (draft) => {
        const sections = new Map();
        for (const field of draft.fields) {
            if (typeof field?.n !== 'string' || typeof field.v !== 'string') continue;
            const defect = /^defects-(\d+)-(.+)$/.exec(field.n);
            const heading = defect ? `Дефект ${Number(defect[1]) + 1}` : 'Данные акта';
            const control = byName.get(defect ? `defects-__prefix__-${defect[2]}` : field.n);
            const label = control?.closest('label')?.firstElementChild?.textContent.trim();
            let line;
            if (defect?.[2] === 'DELETE' && field.c === true) {
                line = 'Отмечен к удалению';
            } else if (label) {
                const option = control.options && [...control.options].find(({ value }) => value === field.v);
                line = `${label} — ${option?.textContent.trim() || field.v || '—'}`;
            }
            if (line) {
                if (!sections.has(heading)) sections.set(heading, []);
                sections.get(heading).push(line);
            }
        }
        return [...sections].map(([heading, lines]) => [heading, ...lines].join('\n')).join('\n\n');
    };

    const notice = document.createElement('details');
    notice.className = 'act-form-section';
    const heading = document.createElement('summary');
    heading.textContent = 'Черновики прежних версий';
    const hint = document.createElement('p');
    hint.textContent = 'Откройте черновик, чтобы сверить данные и скопировать нужные значения в актуальную форму.';
    notice.append(heading, hint);
    for (const draft of drafts.sort((a, b) => b.savedAt - a.savedAt)) {
        const content = textOf(draft);
        if (!content) continue;
        const entry = document.createElement('details');
        const date = document.createElement('summary');
        date.textContent = new Date(draft.savedAt).toLocaleString('ru-RU');
        const preview = document.createElement('p');
        preview.className = 'user-text user-text--pre';
        preview.textContent = content;
        entry.append(date, preview);
        notice.append(entry);
    }
    if (notice.querySelector('details')) form.before(notice);
};

document.addEventListener('DOMContentLoaded', () => {
    initialiseActDefectFormset(document);
    showEarlierActDrafts();
});
