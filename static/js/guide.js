(() => {
    function installPlayer(player) {
        const steps = [...player.querySelectorAll('[data-guide-step]')];
        const controls = player.querySelector('[data-guide-controls]');
        const jumps = [...player.querySelectorAll('[data-guide-jump]')];
        const back = player.querySelector('[data-guide-back]');
        const next = player.querySelector('[data-guide-next]');
        const restart = player.querySelector('[data-guide-restart]');
        const summary = player.querySelector('[data-guide-summary]');
        const count = player.querySelector('[data-guide-count]');
        const dialog = player.querySelector('[data-guide-dialog]');
        const large = dialog.querySelector('[data-guide-large]');
        const final = steps.length - 1;
        let current = 0;
        let enlargedFrom;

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
            if (moveFocus) steps[current].querySelector('h2').focus();
        }

        back.addEventListener('click', () => show(current - 1));
        next.addEventListener('click', () => show(current + 1));
        restart.addEventListener('click', () => show(0));
        summary.addEventListener('click', () => show(final));
        player.addEventListener('keydown', (event) => {
            if (dialog.open || event.ctrlKey || event.altKey || event.metaKey || event.shiftKey) return;
            if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
            if (event.target.closest('a, input, select, textarea, [contenteditable]')) return;
            const target = current + (event.key === 'ArrowLeft' ? -1 : 1);
            if (target < 0 || target > final) return;
            event.preventDefault();
            show(target);
        });

        const close = dialog.querySelector('[data-guide-close]');
        close.addEventListener('click', () => dialog.close());
        dialog.addEventListener('close', () => enlargedFrom?.focus());
        for (const step of steps) {
            const hotspot = step.querySelector('[data-guide-hotspot]');
            const enlarge = step.querySelector('[data-guide-enlarge]');
            if (!hotspot || !enlarge) continue;
            hotspot.hidden = false;
            hotspot.addEventListener('click', () => show(current + 1));
            if (typeof dialog.showModal !== 'function') continue;
            enlarge.hidden = false;
            enlarge.addEventListener('click', () => {
                const source = step.querySelector('img');
                large.src = source.currentSrc || source.src;
                large.alt = source.alt;
                enlargedFrom = enlarge;
                dialog.showModal();
                close.focus();
            });
        }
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

    if (typeof module === 'object') module.exports = installPlayer;
    else document.querySelectorAll('[data-guide-player]').forEach(installPlayer);
})();
