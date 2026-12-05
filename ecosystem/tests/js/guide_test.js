const assert = require('node:assert/strict');
const {test} = require('node:test');
const install = require('../../../static/js/guide.js');

function element(children = {}) {
    const handlers = new Map();
    const attributes = new Map();
    return {
        getAttribute(name) { return attributes.get(name); },
        setAttribute(name, value) { attributes.set(name, value); },
        removeAttribute(name) { attributes.delete(name); },
        hidden: false,
        disabled: false,
        focused: false,
        querySelector(name) { return children[name] || null; },
        addEventListener(type, handler) { handlers.set(type, handler); },
        fire(type, extra = {}) {
            const event = {
                key: '', target: {closest: () => false}, prevented: false,
                preventDefault() { this.prevented = true; },
                ...extra,
            };
            handlers.get(type)(event);
            return event;
        },
        focus() { this.focused = true; },
    };
}

function fixture(hash = '') {
    const close = element();
    const large = element();
    const dialog = element({'[data-guide-close]': close, '[data-guide-large]': large});
    dialog.showModal = () => { dialog.open = true; };
    dialog.close = () => { dialog.open = false; dialog.fire('close'); };
    const controls = Object.fromEntries(['controls', 'back', 'next', 'restart', 'summary', 'count']
        .map((key) => ['[data-guide-' + key + ']', element()]));
    const buildStep = () => element({
        h2: element(),
        '[data-guide-hotspot]': element(),
        '[data-guide-enlarge]': element(),
        img: {currentSrc: '/static/images/guide/sample.webp', alt: 'Учебный снимок'},
    });
    const steps = [buildStep(), buildStep(), element({h2: element()})];
    const player = element({...controls, '[data-guide-dialog]': dialog});
    const jumps = ['#guide-step-1', '#guide-step-2', '#guide-result'].map((href) => {
        const link = element();
        link.setAttribute('href', href);
        return link;
    });
    player.ownerDocument = {defaultView: {location: {hash}}};
    player.querySelectorAll = (name) => name === '[data-guide-step]' ? steps : jumps;
    install(player);
    const control = (key) => controls['[data-guide-' + key + ']'];
    const current = () => steps.findIndex((step) => !step.hidden);
    return {player, steps, control, current, dialog, large, close, jumps};
}

test('steps advance by controls and hotspot, go back, and restart at bounds', () => {
    const {current, control, steps} = fixture();
    assert.equal(current(), 0);
    assert.equal(control('back').disabled, true);
    control('back').fire('click');
    assert.equal(current(), 0);
    steps[0].querySelector('[data-guide-hotspot]').fire('click');
    assert.equal(current(), 1);
    assert.equal(control('count').textContent, 'Шаг 2 из 2');
    assert.equal(steps[1].querySelector('h2').focused, true);
    control('next').fire('click');
    assert.equal(current(), 2);
    assert.equal(control('next').disabled, true);
    assert.equal(control('summary').disabled, true);
    control('restart').fire('click');
    assert.equal(current(), 0);
    control('summary').fire('click');
    assert.equal(current(), 2);
    control('back').fire('click');
    assert.equal(current(), 1);
});

test('keyboard is scoped, and closing the zoom returns focus to its button', () => {
    const {player, current, steps, dialog, large, close} = fixture();
    const skipped = player.fire('keydown', {key: 'ArrowRight', target: {closest: () => true}});
    assert.equal(skipped.prevented, false);
    assert.equal(current(), 0);
    const next = player.fire('keydown', {key: 'ArrowRight'});
    assert.equal(next.prevented, true);
    assert.equal(current(), 1);
    const enlarge = steps[1].querySelector('[data-guide-enlarge]');
    enlarge.fire('click');
    assert.equal(dialog.open, true);
    assert.equal(large.src, '/static/images/guide/sample.webp');
    assert.equal(large.alt, 'Учебный снимок');
    assert.equal(close.focused, true);
    player.fire('keydown', {key: 'ArrowLeft'});
    assert.equal(current(), 1);
    close.fire('click');
    assert.equal(enlarge.focused, true);
    player.fire('keydown', {key: 'ArrowLeft'});
    assert.equal(current(), 0);
});

test('the outline opens a direct step and follows accessible selection', () => {
    const {current, jumps, steps} = fixture('#guide-step-2');
    assert.equal(current(), 1);
    assert.equal(jumps[1].getAttribute('aria-current'), 'step');
    assert.equal(steps[1].querySelector('h2').focused, true);
    assert.equal(jumps[2].fire('click', {ctrlKey: true}).prevented, false);
    assert.equal(current(), 1);
    assert.equal(jumps[2].fire('click').prevented, true);
    assert.equal(current(), 2);
    assert.equal(jumps[1].getAttribute('aria-current'), undefined);
    assert.equal(jumps[2].getAttribute('aria-current'), 'step');
});
