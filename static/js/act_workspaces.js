(() => {
    const make = (tag, className, text) => {
        const element = document.createElement(tag);
        element.className = className;
        if (text) element.textContent = text;
        return element;
    };
    function button(className, text) {
        const element = make('button', className, text);
        element.type = 'button';
        return element;
    }
    function handleArrows(event, buttons, current, activate) {
        const index = buttons.indexOf(current);
        if (index < 0) return;
        const next = { ArrowRight: index + 1, ArrowDown: index + 1, ArrowLeft: index - 1,
            ArrowUp: index - 1, Home: 0, End: buttons.length - 1 }[event.key];
        if (next === undefined) return;
        event.preventDefault();
        activate(buttons[(next + buttons.length) % buttons.length]);
    }
    function decisions(article) {
        const cards = [...article.querySelectorAll('[data-defect-card]')];
        if (!cards.length) return;
        const title = article.querySelector('h2');
        const list = article.querySelector('.act-defect-cards');
        const keys = cards.map((card, index) => card.dataset.defectKey || `row-${index}`);
        const selects = cards.map(card => card.querySelector('select[name$="ko_decision"]'));
        const firstEditable = selects.findIndex(Boolean);
        const liveWork = article.closest('[data-live-act-work]');
        const previousDefect = liveWork?.dataset.selectedActDefect;
        article.classList.add('act-decision-workspace');

        const layout = make('div', 'act-decision-layout');
        list.before(layout);
        list.classList.add('act-case-pane');
        layout.append(list);

        let tiles;
        if (cards.length > 1) {
            layout.classList.add('act-case-layout');
            const rail = make('nav', 'act-case-rail');
            rail.setAttribute('aria-label', 'Список дефектов');
            tiles = make('div', 'act-decision-tiles act-case-tiles');
            rail.append(make('h3', '', 'Список дефектов'), tiles);
            layout.prepend(rail);
        }

        if (firstEditable === -1) {
            const details = make('details', 'act-decision-overview');
            const summary = make('summary', 'act-decision-summary');
            const verdict = cards[0].querySelector('.act-defect-card__verdict');
            title.before(details);
            details.append(summary, layout);
            summary.append(title, make('span', 'act-overview-verdict',
                cards.length === 1 && verdict ? verdict.textContent.trim() : `Дефекты: ${cards.length}`),
                make('span', 'act-overview-more', 'Подробнее'));
        } else if (title.textContent.trim() === 'Решение ТО') {
            const jump = button('act-analysis-jump', 'К причинам и мероприятиям ↓');
            title.after(jump);
            jump.addEventListener('click', () => {
                const heading = article.parentElement.querySelector('.to-analysis-section h2');
                heading.tabIndex = -1;
                heading.focus({ preventScroll: true });
                heading.scrollIntoView({ block: 'start' });
            });
        }
        const entries = tiles ? cards.map((card, index) => {
            const type = card.querySelector('.act-defect-card__type').textContent;
            const tile = button('act-case-tile');
            const state = make('span', 'act-case-status');
            tile.append(make('span', 'act-case-index', String(index + 1).padStart(2, '0')),
                make('span', 'act-case-copy', type.trim()),
                make('span', 'act-case-meta', card.querySelector('.act-defect-card__meta:not(.act-defect-card__verdict)')?.textContent.trim()),
                state);
            card.id = `act-defect-choice-${keys[index]}`;
            tile.setAttribute('aria-controls', card.id);
            tiles.append(tile);
            return { tile, state };
        }) : [];
        const showState = (index, label, error = false) => {
            const state = entries[index]?.state;
            if (!state) return;
            state.classList.toggle('act-case-status--error', error);
            state.textContent = label;
        };
        function choose(index) {
            if (liveWork) liveWork.dataset.selectedActDefect = keys[index];
            cards.forEach((card, i) => {
                const current = i === index;
                card.hidden = !current;
                card.open = current;
                const tile = entries[i]?.tile;
                if (tile) {
                    tile.setAttribute('aria-current', String(current));
                    tile.tabIndex = current ? 0 : -1;
                }
            });
        }
        const buttons = entries.map(({ tile }) => tile);
        buttons.forEach((tile, index) => tile.addEventListener('click', () => choose(index)));
        tiles?.addEventListener('keydown', event => handleArrows(event, buttons, event.target, tile => {
            tile.click();
            tile.focus();
        }));
        cards.forEach((card, index) => {
            const header = card.querySelector('summary');
            header.addEventListener('click', event => event.preventDefault());
            header.tabIndex = -1;
            const select = selects[index];
            if (!select) {
                showState(index, card.querySelector('.act-defect-card__verdict')?.textContent.trim() || '');
                return;
            }
            const field = select.closest('label');
            const group = make('div', 'act-verdict-options');
            group.setAttribute('role', 'radiogroup');
            group.setAttribute('aria-label', field.querySelector('span').textContent);
            field.after(group);
            select.hidden = true;
            field.classList.add('act-verdict-label');
            const options = [...select.options].filter(option => option.value).map(option => {
                const choice = button('act-verdict-option', option.textContent.trim());
                choice.dataset.actVerdictOption = '';
                choice.dataset.value = option.value;
                choice.setAttribute('role', 'radio');
                choice.addEventListener('click', () => {
                    select.value = option.value;
                    select.dispatchEvent(new Event('change', { bubbles: true }));
                });
                group.append(choice);
                return choice;
            });
            const sync = () => {
                options.forEach((choice, i) => {
                    const chosen = choice.dataset.value === select.value;
                    choice.setAttribute('aria-checked', String(chosen));
                    choice.tabIndex = chosen || (!select.value && i === 0) ? 0 : -1;
                });
                if (card.querySelector('.errorlist')) showState(index, 'Проверьте поля', true);
            };
            group.addEventListener('keydown', event => handleArrows(event, options, event.target, choice => {
                const previousValue = select.value;
                choice.click();
                if (event.isTrusted && select.value !== previousValue) {
                    window.qualityUnsavedGuard?.markDirty();
                    card.dispatchEvent(new CustomEvent('quality:act-decision-changed', { bubbles: true }));
                }
                choice.focus();
            }));
            select.addEventListener('change', sync);
            sync();
        });
        const error = cards.findIndex(card => card.querySelector('.errorlist'));
        const previous = keys.indexOf(previousDefect);
        choose(error >= 0 ? error : previous >= 0 ? previous : Math.max(firstEditable, 0));
        if (error >= 0) {
            const message = cards[error].querySelector('.errorlist');
            message.tabIndex = -1;
            message.focus();
        }
        article.addEventListener('invalid', event => {
            if (event.target.closest('[data-defect-card]')) {
                const card = event.target.closest('[data-defect-card]');
                const index = cards.indexOf(card);
                choose(index);
                showState(index, 'Проверьте поля', true);
                if (event.target.hidden) {
                    event.preventDefault();
                    card.querySelector('.act-verdict-option[tabindex="0"]')?.focus();
                }
            }
        }, true);
    }

    function causes(section) {
        const list = section.querySelector('[data-root-analysis-list], .to-analysis-readonly-list');
        if (!list) return;
        const form = list.closest('form');
        const layout = make('div', 'act-cause-layout');
        const rail = make('nav', 'act-cause-rail');
        rail.setAttribute('aria-label', 'Корневые причины');
        rail.append(make('h3', '', 'Корневые причины'));
        const tiles = make('div', 'act-cause-tiles');
        const pane = make('div', 'act-cause-pane');
        const back = button('act-cause-back', '‹ Все причины');
        rail.append(tiles);
        list.before(layout);
        layout.append(rail, pane);
        pane.append(back, list);
        section.classList.add('act-cause-workspace');
        const addRoot = section.querySelector('[data-add-root-analysis]');
        if (addRoot) rail.append(addRoot);
        const mobile = matchMedia('(max-width: 760px)');
        const currentRoots = () => [...list.children];
        const actions = root => root.querySelectorAll(form ? '[data-corrective-action]' : 'tbody tr');
        const description = root => (form
            ? root.querySelector('textarea[name$="-root_cause"]').value
            : root.querySelector('.to-analysis-readonly__cause p').textContent).trim();
        let selected = currentRoots()[0];
        const buttons = new Map();
        function select(root, drill = true) {
            selected = root;
            layout.classList.toggle('act-cause-detail', drill);
            refresh();
        }
        function refresh() {
            const roots = currentRoots();
            for (const [root, tile] of buttons) {
                if (!roots.includes(root)) { tile.remove(); buttons.delete(root); }
            }
            roots.forEach((root, index) => {
                let tile = buttons.get(root);
                if (!tile) {
                    tile = button('act-case-tile');
                    tile.append(make('span', 'act-case-index'), make('span', 'act-case-copy'), make('span', 'act-case-meta'));
                    tile.addEventListener('click', () => {
                        select(root);
                        if (mobile.matches) back.focus();
                    });
                    tiles.append(tile);
                    buttons.set(root, tile);
                }
                const count = actions(root).length;
                tile.children[0].textContent = String(index + 1).padStart(2, '0');
                tile.children[1].textContent = description(root) || 'Причина без описания';
                tile.children[2].textContent = `Мероприятий: ${count}`;
                root.id = `act-cause-choice-${index}`;
                tile.setAttribute('aria-controls', root.id);
                tile.setAttribute('aria-current', String(root === selected));
                root.hidden = root !== selected;
                if (form) {
                    root.open = root === selected;
                    root.querySelector('[data-add-corrective-action]').disabled = count >= 50;
                }
            });
            if (addRoot) addRoot.disabled = roots.length >= 50;
        }
        back.addEventListener('click', () => { select(selected, false); buttons.get(selected).focus(); });
        tiles.addEventListener('keydown', event => handleArrows(event, [...buttons.values()], event.target, tile => {
            if (!mobile.matches) tile.click();
            tile.focus();
        }));
        refresh();
        if (!form) return;
        // Keep the original form nodes, names and delegated Django controls.
        list.addEventListener('click', event => {
            if (event.target.closest('[data-root-analysis-header]') && !event.target.closest('button')) event.preventDefault();
        });
        const showLongChoices = () => {
            for (const select of selected.querySelectorAll('[data-corrective-action][open] select')) {
                const value = select.selectedOptions[0]?.textContent.trim() || '';
                let label = select.parentElement.querySelector('.act-long-choice');
                if (value.length > 35 && !label) {
                    label = make('output', 'act-long-choice');
                    select.after(label);
                }
                if (label) {
                    label.hidden = value.length <= 35;
                    label.textContent = value;
                }
            }
        };
        list.addEventListener('toggle', showLongChoices, true);
        list.addEventListener('change', showLongChoices);
        showLongChoices();
        list.addEventListener('input', event => {
            if (!event.target.matches('textarea[name$="-root_cause"]')) return;
            buttons.get(selected).children[1].textContent = description(selected) || 'Причина без описания';
        });
        section.addEventListener('click', event => {
            if (event.target.matches('[data-add-root-analysis]')) {
                select(currentRoots().at(-1));
                selected.querySelector('textarea').focus();
            } else if (event.target.matches('[data-add-corrective-action]')) {
                refresh();
                [...actions(selected)].at(-1).querySelector('textarea').focus();
            } else if (event.target.matches('[data-remove-root-analysis]')) {
                select(currentRoots().at(-1));
                selected.querySelector('textarea').focus();
            } else if (event.target.matches('[data-remove-corrective-action]')) {
                refresh();
                selected.querySelector('[data-add-corrective-action]').focus();
            } else if (event.target.matches('[data-remove-assignee]')) {
                event.composedPath().find(node => node.matches?.('[data-corrective-action]'))
                    ?.querySelector('[data-add-assignee]')?.focus();
            }
        });
        const reveal = element => {
            const root = element.closest('[data-root-analysis]');
            if (!root) return;
            select(root);
            const action = element.closest('[data-corrective-action]');
            if (action) action.open = true;
        };
        const error = list.querySelector('.field-error');
        if (error) reveal(error);
        list.addEventListener('invalid', event => reveal(event.target), true);
    }

    function fieldLimit(work) {
        const limit = Number(work.dataset.postFieldLimit);
        if (!limit) return;
        const notice = make('p', 'act-form-size-warning');
        notice.setAttribute('role', 'alert');
        notice.hidden = true;
        work.querySelector('.act-primary-actions')?.before(notice);
        const check = form => {
            if (!form || !work.contains(form) || !['to-analysis-form', 'ko-decision-form'].includes(form.id)) return true;
            const count = [...new FormData(form)].length;
            notice.hidden = count <= limit;
            if (!notice.hidden) {
                notice.textContent = `Форма содержит ${count} полей. Сервер принимает до ${limit} за одну отправку. Проверьте объём проработки перед отправкой.`;
                notice.tabIndex = -1;
                notice.focus();
                return false;
            }
            return true;
        };
        work.addEventListener('click', event => {
            const trigger = event.target.closest('[data-confirm-form]');
            if (trigger && !check(document.getElementById(trigger.dataset.confirmForm))) {
                event.preventDefault();
                event.stopPropagation();
            }
        });
        work.addEventListener('submit', event => { if (!check(event.target)) event.preventDefault(); });
    }
    window.installActWorkspaces = () => {
        window.qualityFragments.register('actWorkspaces', scope => {
            const work = scope.matches?.('.act-work-sequence') ? scope : scope.querySelector('.act-work-sequence');
            if (!window.qualityFragments.claim(work)) return;
            let reported = false;
            work.addEventListener('invalid', event => {
                if (reported) {
                    event.preventDefault();
                    event.stopPropagation();
                    return;
                }
                reported = true;
                setTimeout(() => { reported = false; }, 0);
            }, true);
            work.addEventListener('click', event => {
                if (event.isTrusted && event.target.closest('[data-act-verdict-option], [data-add-root-analysis], [data-remove-root-analysis], [data-add-corrective-action], [data-remove-corrective-action], [data-add-assignee], [data-remove-assignee]')) {
                    window.qualityUnsavedGuard?.markDirty();
                }
            });
            decisions(work.querySelector('[data-act-decisions]'));
            causes(work.querySelector('.to-analysis-section'));
            fieldLimit(work);
        });
    };
})();
