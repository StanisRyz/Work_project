const menu = document.getElementById('dashboard-menu');
const toggle = document.querySelector('[data-sidebar-toggle]');

toggle.setAttribute('aria-controls', menu.id);
toggle.setAttribute('aria-haspopup', 'dialog');
toggle.addEventListener('click', () => {
    document.querySelector('.profile-menu').open = false;
    document.querySelector('.notification-menu').open = false;
    menu.showModal();
    toggle.setAttribute('aria-expanded', 'true');
});
menu.addEventListener('close', () => {
    toggle.setAttribute('aria-expanded', 'false');
    toggle.focus();
});
menu.addEventListener('click', event => {
    const box = menu.getBoundingClientRect();
    if (event.target === menu && (event.clientX < box.left || event.clientX > box.right ||
        event.clientY < box.top || event.clientY > box.bottom)) {
        menu.close();
    }
});

// Measure a bounded, deadline-ordered prefix in the normal page layout.
// The registry link stays beside the filters even when no row fits.
function fitTaskOverview() {
    const overview = document.querySelector('[data-task-total]');
    const groups = Array.from(overview.querySelectorAll('.task-group'));
    if (!groups.length) return;
    const rows = Array.from(overview.querySelectorAll('.dashboard-task'));
    const link = overview.querySelector('.dashboard-all');
    const total = Number(overview.dataset.taskTotal);
    const focusedRow = document.activeElement.closest('.dashboard-task');
    groups.forEach(group => { group.hidden = false; });
    rows.forEach(row => { row.hidden = false; });

    const padding = parseFloat(getComputedStyle(overview.closest('main')).paddingBottom);
    const limit = document.documentElement.clientHeight - window.scrollY - padding;
    let visible = 0;
    for (const group of groups) {
        const items = group.querySelectorAll('.dashboard-task');
        const bottomInset = group.getBoundingClientRect().bottom -
            items[items.length - 1].getBoundingClientRect().bottom;
        let groupCount = 0;
        for (const item of items) {
            if (item.getBoundingClientRect().bottom + bottomInset > limit) break;
            groupCount++;
        }
        visible += groupCount;
        if (groupCount < items.length) break;
    }
    rows.forEach((row, index) => { row.hidden = index >= visible; });
    groups.forEach(group => { group.hidden = group.querySelector('.dashboard-task').hidden; });
    const remaining = total - visible;
    const forms = {one: 'задача', few: 'задачи', many: 'задач'};
    const noun = forms[new Intl.PluralRules('ru').select(remaining)];
    link.querySelector('span').textContent = remaining ? `Ещё ${remaining} ${noun}` : 'Все задачи';
    if (focusedRow?.hidden) link.focus({preventScroll: true});
}

fitTaskOverview();
let resizeFrame;
window.addEventListener('resize', () => {
    cancelAnimationFrame(resizeFrame);
    resizeFrame = requestAnimationFrame(fitTaskOverview);
});
document.fonts.ready.then(fitTaskOverview);
