/* Enhance the server-rendered summary from its own, permission-scoped dataset. */
(function () {
    'use strict';
    const data = document.getElementById('act-stats-data');
    if (!data) return;
    const { points, unit, distribution, previous } = JSON.parse(data.textContent);
    const number = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 1 });
    const total = key => points.reduce((sum, point) => sum + point[key], 0);

    function svg(tag, attributes, text = '') {
        const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
        for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
        node.textContent = text;
        return node;
    }

    if (previous) {
        for (const card of document.querySelectorAll('.act-stats-summary [data-series]')) {
            const key = card.dataset.series;
            if (!previous[key]) continue;
            const change = (total(key) - previous[key]) * 100 / previous[key];
            const delta = document.createElement('span');
            delta.className = 'act-stats-delta';
            const amount = Math.abs(change);
            const sign = change > 0 ? '+' : change < 0 ? '−' : '';
            delta.textContent = amount && amount < 0.1
                ? (change > 0 ? 'Рост' : 'Снижение') + ' менее 0,1 %'
                : sign + number.format(amount) + ' %';
            card.querySelector('strong').after(delta);
        }
    }

    const charts = document.querySelector('.act-stats-charts');
    if (!charts) return;
    charts.hidden = false;
    drawTimeline();
    if (distribution.length) drawRing();

    function drawRing() {
        const ring = charts.querySelector('.act-stats-ring');
        const legend = [...charts.querySelectorAll('.act-stats-legend button')];
        const count = total('created');
        let offset = 0;
        let selected = -1;
        const arcs = distribution.map((item, index) => {
            const share = 100 * item.count / count;
            const gap = distribution.length > 1 ? Math.min(0.55, share / 8) : 0;
            const arc = svg('circle', {
                cx: 60, cy: 60, r: 49, pathLength: 100,
                'stroke-dasharray': (share - gap) + ' 100',
                'stroke-dashoffset': -offset - gap / 2,
                transform: 'rotate(-90 60 60)',
            });
            offset += share;
            ring.querySelector('svg').append(arc);
            const button = legend[index];
            button.lastElementChild.textContent = (share < 0.1 ? '<0,1' : number.format(share)) + ' %';
            for (const target of [button, arc]) {
                target.addEventListener('pointerenter', () => highlight(index));
                target.addEventListener('pointerleave', () => highlight(selected));
                target.addEventListener('click', () => select(selected === index ? -1 : index));
            }
            button.addEventListener('focus', () => highlight(index));
            button.addEventListener('blur', () => highlight(selected));
            return arc;
        });

        function highlight(index) {
            arcs.forEach((arc, i) => {
                arc.classList.toggle('is-muted', index !== -1 && i !== index);
                legend[i].classList.toggle('is-highlighted', index === i);
            });
            const item = distribution[index];
            ring.querySelector('strong').textContent = item ? item.count : count;
            ring.querySelector('span').textContent = item ? 'из ' + count : 'Всего актов';
        }
        function select(index) {
            selected = index;
            legend.forEach((button, i) => button.setAttribute('aria-pressed', i === index));
            highlight(index);
        }
        ring.parentElement.addEventListener('keydown', event => {
            if (event.key === 'Escape') select(-1);
        });
    }

    // Exact interval boundaries are available in the tooltip and the slider's
    // accessible value. Only a short start date is needed on the horizontal axis.
    function tickLabel(label) {
        const first = label.split('–')[0];
        if (unit === 'год') return first.slice(-4);
        if (unit === 'месяц') return first.slice(-7);
        return first.slice(0, 5);
    }

    function drawTimeline() {
        const plot = charts.querySelector('.act-stats-plot');
        const canvas = plot.querySelector('svg');
        const slider = plot.querySelector('input');
        const tooltip = plot.querySelector('.act-stats-tooltip');
        const guide = plot.querySelector('.act-stats-guide');
        const buttons = [...charts.querySelectorAll('.act-stats-series button')];
        const visible = () => buttons.filter(button => button.getAttribute('aria-pressed') === 'true');
        const last = points.length - 1;
        const maxValue = Math.max(...buttons.flatMap(button => points.map(p => p[button.dataset.series])));
        const left = Math.max(43, String(maxValue).length * 9 + 17);
        const right = unit === 'месяц' ? 32 : 22;
        slider.max = last;
        const width = () => plot.clientWidth - left - right;
        const x = i => left + width() * (last ? i / last : 0.5);

        function inspect(index) {
            slider.value = index;
            const point = points[index];
            const heading = document.createElement('b');
            heading.textContent = point.label;
            tooltip.replaceChildren(heading);
            const spoken = [point.label];
            for (const button of visible()) {
                const key = button.dataset.series;
                const line = document.createElement('div');
                line.dataset.series = key;
                line.textContent = button.textContent;
                const value = document.createElement('b');
                value.textContent = point[key];
                line.append(value);
                tooltip.append(line);
                spoken.push(button.textContent + ' ' + point[key]);
            }
            slider.setAttribute('aria-valuetext', spoken.join(', '));
            tooltip.hidden = guide.hidden = false;
            guide.style.left = x(index) + 'px';
            const offset = x(index) > plot.clientWidth / 2 ? -tooltip.offsetWidth - 10 : 10;
            tooltip.style.left = Math.max(0, Math.min(plot.clientWidth - tooltip.offsetWidth, x(index) + offset)) + 'px';
        }
        function dismiss() {
            tooltip.hidden = guide.hidden = true;
        }

        function render() {
            const active = visible();
            const max = Math.max(...active.flatMap(button => points.map(p => p[button.dataset.series])));
            const scale = 10 ** Math.max(0, Math.floor(Math.log10(Math.max(1, max / 4))));
            const step = [1, 2, 3, 4, 5, 6, 8, 10].find(i => i * scale * 5 >= max) * scale;
            const ticks = Math.max(2, Math.ceil(max / step));
            const baseline = plot.clientHeight - 32;
            const y = n => baseline - (baseline - 13) * n / (ticks * step);
            canvas.replaceChildren();
            for (let i = 0; i <= ticks; i++) {
                const level = y(i * step);
                canvas.append(
                    svg('line', { x1: left, y1: level, x2: left + width(), y2: level }),
                    svg('text', { x: left - 11, y: level + 4, 'text-anchor': 'end' }, i * step)
                );
            }
            const spacing = unit === 'месяц' ? 75 : 52;
            const stride = Math.max(1, Math.ceil(last * spacing / width()));
            for (let i = 0; i <= last; i++) {
                if (i !== last && (i % stride || x(last) - x(i) < spacing)) continue;
                canvas.append(svg('text', { x: x(i), y: baseline + 26, 'text-anchor': 'middle' }, tickLabel(points[i].label)));
            }
            for (const [index, button] of active.entries()) {
                const key = button.dataset.series;
                const group = svg('g', { 'data-series': key });
                if (last) {
                    const path = points.map((point, i) => x(i) + ',' + y(point[key])).join(' ');
                    group.append(svg('polyline', { points: path }));
                    points.forEach((point, i) => group.append(svg('circle', { cx: x(i), cy: y(point[key]), r: 3.5 })));
                } else {
                    // A single observation has no slope. Give coincident values distinct columns.
                    const center = left + width() * (index + 1) / (active.length + 1);
                    const top = y(points[0][key]);
                    group.append(svg('rect', { x: center - 15, y: top, width: 30, height: baseline - top, rx: 4 }));
                    group.append(svg('text', { x: center, y: top - 4, 'text-anchor': 'middle' }, points[0][key]));
                }
                canvas.append(group);
            }
            for (const button of buttons) {
                button.setAttribute('aria-disabled', active.length === 1 && button === active[0]);
            }
            if (!tooltip.hidden) inspect(Number(slider.value));
        }

        for (const button of buttons) {
            button.addEventListener('click', () => {
                if (button.getAttribute('aria-disabled') === 'true') return;
                button.setAttribute('aria-pressed', button.getAttribute('aria-pressed') !== 'true');
                render();
            });
        }
        slider.addEventListener('input', () => inspect(Number(slider.value)));
        slider.addEventListener('focus', () => inspect(Number(slider.value)));
        slider.addEventListener('blur', dismiss);
        slider.addEventListener('keydown', event => {
            if (event.key === 'Escape') dismiss();
        });
        function inspectAt(event) {
            const ratio = (event.clientX - plot.getBoundingClientRect().left - left) / width();
            const index = Math.round(last * Math.min(1, Math.max(0, ratio)));
            if (tooltip.hidden || index !== Number(slider.value)) inspect(index);
        }
        slider.addEventListener('pointermove', inspectAt);
        // The native range thumb has different insets from the SVG's axes.
        // Keep its keyboard semantics but snap pointer clicks to the SVG scale.
        slider.addEventListener('pointerdown', event => {
            event.preventDefault();
            slider.focus({ preventScroll: true });
            inspectAt(event);
        });
        slider.addEventListener('pointerleave', dismiss);
        new ResizeObserver(render).observe(plot);
    }
})();
