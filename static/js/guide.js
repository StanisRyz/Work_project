(() => {
    function installPlayer(player) {
        const steps = [...player.querySelectorAll('[data-guide-step]')];
        const parts = steps.map((step) => ({
            hotspot: step.querySelector('[data-guide-hotspot]'),
            frame: step.querySelector('[data-guide-frame]'),
            target: step.querySelector('[data-guide-target]'),
            hint: step.querySelector('[data-guide-hint]'),
            prompt: step.querySelector('[data-guide-practice-prompt]'),
            expected: step.querySelector('[data-guide-expected]'),
        }));
        const controls = player.querySelector('[data-guide-controls]');
        const jumps = [...player.querySelectorAll('[data-guide-jump]')];
        const back = player.querySelector('[data-guide-back]');
        const next = player.querySelector('[data-guide-next]');
        const restart = player.querySelector('[data-guide-restart]');
        const summary = player.querySelector('[data-guide-summary]');
        const practice = player.querySelector('[data-guide-practice]');
        const count = player.querySelector('[data-guide-count]');
        const feedback = player.querySelector('[data-guide-feedback]');
        const dialog = player.querySelector('[data-guide-dialog]');
        const large = dialog.querySelector('[data-guide-large]');
        const final = steps.length - 1;
        let current = 0;
        let practicing = false;
        let enlargedFrom;

        function setFeedback(message = '', kind = '') {
            feedback.setAttribute('data-guide-feedback-kind', kind);
            feedback.textContent = message;
        }

        function updateHint(revealed = false) {
            const {hotspot, target, hint, prompt, expected} = parts[current];
            if (prompt) prompt.hidden = !practicing;
            if (!hotspot) return;
            const unmarked = practicing && !revealed;
            if (unmarked) hotspot.setAttribute('data-guide-unmarked', '');
            else hotspot.removeAttribute('data-guide-unmarked');
            target.hidden = unmarked;
            if (expected) expected.hidden = unmarked;
            hint.setAttribute('aria-expanded', String(revealed));
            hint.textContent = revealed ? 'Скрыть подсказку' : 'Показать подсказку';
        }

        function show(index, moveFocus = true) {
            current = Math.min(Math.max(index, 0), final);
            steps.forEach((step, stepIndex) => {
                step.hidden = stepIndex !== current;
            });
            jumps.forEach((link, linkIndex) => {
                if (linkIndex === current) link.setAttribute('aria-current', 'step');
                else link.removeAttribute('aria-current');
            });
            back.disabled = current === 0;
            next.disabled = current === final;
            summary.disabled = current === final;
            next.textContent = current === final - 1 ? 'К итогу' : 'Дальше';
            count.textContent = current === final ? 'Итог' : 'Шаг ' + (current + 1) + ' из ' + final;
            setFeedback();
            updateHint();
            if (moveFocus) steps[current].querySelector('h2').focus();
        }

        back.addEventListener('click', () => show(current - 1));
        next.addEventListener('click', () => show(current + 1));
        restart.addEventListener('click', () => show(0));
        summary.addEventListener('click', () => show(final));
        practice?.addEventListener('click', () => {
            practicing = !practicing;
            practice.setAttribute('aria-pressed', String(practicing));
            if (practicing && current === final) show(0);
            else updateHint();
            setFeedback(practicing ? 'Режим «Попробовать самому» включён.' : 'Режим просмотра включён.');
        });
        player.addEventListener('keydown', (event) => {
            if (dialog.open || event.ctrlKey || event.altKey || event.metaKey || event.shiftKey) return;
            if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
            if (event.target.closest('a, input, select, textarea, summary, [contenteditable]')) return;
            const target = current + (event.key === 'ArrowLeft' ? -1 : 1);
            if (target < 0 || target > final) return;
            event.preventDefault();
            show(target);
        });

        const close = dialog.querySelector('[data-guide-close]');
        close.addEventListener('click', () => dialog.close());
        dialog.addEventListener('close', () => enlargedFrom?.focus());
        steps.forEach((step, index) => {
            const {hotspot, frame, hint, expected} = parts[index];
            if (hotspot) {
                hotspot.hidden = false;
                hotspot.addEventListener('click', () => {
                    show(current + 1);
                    if (practicing) {
                        const result = expected?.querySelector('p').textContent.trim();
                        setFeedback(result ? 'Верно. ' + result : 'Верно. Вы нашли нужное место на снимке.', 'success');
                    }
                });
                frame.addEventListener('click', (event) => {
                    if (practicing && !event.target.closest('[data-guide-hotspot]')) {
                        setFeedback('Это другое место на снимке. Попробуйте ещё раз или покажите подсказку.', 'help');
                    }
                });
                hint.addEventListener('click', () => {
                    updateHint(hint.getAttribute('aria-expanded') === 'false');
                    setFeedback();
                });
            }
            const enlarge = step.querySelector('[data-guide-enlarge]');
            if (!enlarge || typeof dialog.showModal !== 'function') return;
            enlarge.hidden = false;
            enlarge.addEventListener('click', () => {
                const source = step.querySelector('img');
                large.src = source.currentSrc || source.src;
                large.alt = source.alt;
                enlargedFrom = enlarge;
                dialog.showModal();
                close.focus();
            });
        });
        jumps.forEach((link, index) => link.addEventListener('click', (event) => {
            if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
            event.preventDefault();
            show(index);
        }));
        const hash = player.ownerDocument?.defaultView?.location.hash;
        const initial = jumps.findIndex((link) => link.getAttribute('href') === hash);
        controls.hidden = false;
        show(Math.max(initial, 0), initial >= 0);
    }

    function installBasics(basics) {
        const exercise = basics.querySelector('[data-guide-basics-exercise]');
        const directions = [...basics.querySelectorAll('[data-guide-basic-direction]')];
        const stages = [...exercise.querySelectorAll('[data-guide-basic-stage]')];
        const start = exercise.querySelector('[data-guide-basic-start]');
        const word = exercise.querySelector('[data-guide-basic-word]');
        const list = exercise.querySelector('[data-guide-basic-scroll]');
        const finish = exercise.querySelector('[data-guide-basic-finish]');
        const complete = exercise.querySelector('[data-guide-basic-complete]');
        const feedback = exercise.querySelector('[data-guide-basic-feedback]');

        function showStage(index, focusTarget) {
            feedback.textContent = '';
            stages.forEach((stage, stageIndex) => { stage.hidden = stageIndex !== index; });
            directions.forEach((direction, directionIndex) => {
                if (directionIndex === index) direction.setAttribute('aria-current', 'step');
                else direction.removeAttribute('aria-current');
            });
            focusTarget?.focus();
        }

        function clearWordError() {
            word.removeAttribute('aria-invalid');
            feedback.textContent = '';
        }

        function checkWord() {
            if (word.value.trim().toLocaleLowerCase('ru') === 'маяк') {
                clearWordError();
                showStage(2, list);
                list.scrollTop = 0;
                return;
            }
            word.focus();
            word.setAttribute('aria-invalid', 'true');
            feedback.textContent = 'Введите четыре русские буквы: м, а, я, к. Затем нажмите «Проверить слово».';
        }

        start.addEventListener('click', () => showStage(1, word));
        word.addEventListener('input', clearWordError);
        word.addEventListener('keydown', (event) => {
            if (event.key === 'Enter' && !event.isComposing) {
                event.preventDefault();
                checkWord();
            }
        });
        exercise.querySelector('[data-guide-basic-check]').addEventListener('click', checkWord);
        finish.addEventListener('click', () => showStage(3, complete));
        exercise.querySelector('[data-guide-basic-retry]').addEventListener('click', () => {
            word.value = '';
            clearWordError();
            showStage(0, start);
        });
        feedback.setAttribute('data-guide-feedback-kind', 'help');
        showStage(0);
        exercise.hidden = false;
        basics.querySelector('[data-guide-basics-fallback]').hidden = true;
    }

    if (typeof module === 'object') module.exports = installPlayer;
    else {
        document.querySelectorAll('[data-guide-player]').forEach(installPlayer);
        document.querySelectorAll('[data-guide-basics]').forEach(installBasics);
    }
})();
