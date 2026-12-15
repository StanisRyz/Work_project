/**
 * Act registry and the open act page.
 *
 * The work tab contains real forms, so it is replaced only when the user has
 * no unsaved input. A dirty form is never touched: the user gets a conflict
 * banner instead and keeps everything they typed.
 */
(() => {
    'use strict';

    const core = window.QualityRealtime;
    if (!core || !core.claimModule('acts')) {
        // A repeated include would register duplicate dirty-state listeners
        // and a second coordinator per block.
        return;
    }

    // ---------------------------------------------------------------- registry

    const registry = document.querySelector('[data-live-act-registry]');
    if (registry && registry.dataset.fragmentUrl) {
        const archive = registry.dataset.actScope === 'archive';
        const kpis = registry.querySelector('[data-live-act-registry-kpis]');
        const results = registry.querySelector('[data-live-act-registry-results]');

        const coordinator = core.createRefreshCoordinator({
            url: () => core.withCurrentQuery(registry.dataset.fragmentUrl),
            apply(payload) {
                if (kpis && typeof payload.kpis_html === 'string') {
                    kpis.innerHTML = payload.kpis_html;
                }
                if (results && typeof payload.results_html === 'string') {
                    const expanded = [...results.querySelectorAll('[data-act-tasks-toggle][aria-expanded=true]')]
                        .map(button => button.getAttribute('aria-controls'));
                    results.innerHTML = payload.results_html;
                    for (const id of expanded) {
                        const panel = document.getElementById(id);
                        if (!panel) continue;
                        panel.hidden = false;
                        panel.previousElementSibling.querySelector('[data-act-tasks-toggle]').setAttribute('aria-expanded', 'true');
                    }
                    if (window.qualityFragments) {
                        window.qualityFragments.reinitialise(results);
                    }
                }
            },
            // A lost session on this endpoint means every block is stale, not
            // just the registry: stop the whole client.
            onDenied: () => core.stop(),
        });

        core.registerAdapter({
            name: 'actRegistry',
            revisions: archive ? ['acts', 'activities'] : ['acts'],
            refresh: () => coordinator.schedule(null),
            stop: () => coordinator.stop(),
        });
        core.onOpen(() => coordinator.schedule(null));
        // A new act must appear without F5 — silently, with no extra toast.
        [
            core.EVENT_TYPES.ACT_CREATED,
            core.EVENT_TYPES.ACT_UPDATED,
            core.EVENT_TYPES.ACT_STATUS_CHANGED,
        ].forEach((eventType) => core.subscribe(eventType, () => coordinator.schedule(null)));

        if (archive) {
            [core.EVENT_TYPES.TASK_CREATED, core.EVENT_TYPES.TASK_UPDATED, core.EVENT_TYPES.TASK_COMPLETED]
                .forEach(type => core.subscribe(type, payload => {
                    if (payload.data?.act_id) coordinator.schedule(null);
                }));
        }
        core.actRegistry = { coordinator };
    }

    // ------------------------------------------------------------------ detail

    const config = document.querySelector('[data-live-act-config]');
    if (!config) {
        return;
    }
    const actId = Number(config.dataset.liveActId);
    if (!core.isPositiveInteger(actId)) {
        return;
    }

    const conflictBanner = document.querySelector('[data-act-conflict-banner]');
    const accessBanner = document.querySelector('[data-act-access-banner]');
    const reloadButton = document.querySelector('[data-act-conflict-reload]');
    if (reloadButton) {
        reloadButton.addEventListener('click', () => window.location.reload());
    }
    const workElement = document.querySelector('[data-live-act-work]');

    // The status and the fingerprint of the «Проработка» block the page was
    // rendered with. A fragment carrying the same fingerprint describes the
    // very same server state: there is nothing to replace and — above all —
    // nothing to warn about. Without this every SSE reconnect and every
    // recovery sync told a user in the middle of filling the form that the act
    // had been changed by somebody else.
    let workRevision = config.dataset.workRevision || '';
    let statusCode = config.dataset.liveActStatus || '';

    // -- dirty-state tracking ---------------------------------------------
    //
    // Only a real user gesture marks the page dirty, and only one inside the
    // work block: the confirmation modal, the bug report and the password
    // dialog are not part of the form a refresh could discard. A programmatic
    // fragment replacement dispatches nothing, so it cannot raise a false
    // positive either.
    //
    // A page re-rendered after a rejected submission starts dirty: its forms
    // hold what the user typed, and a clean server render must never replace
    // them.
    let dirty = config.dataset.workBound === 'true';
    const insideWork = (target) =>
        !workElement || typeof workElement.contains !== 'function' || workElement.contains(target);
    const markDirty = (event) => {
        if (event && event.isTrusted === false) {
            return;
        }
        dirty = true;
    };
    // The accessible choice buttons update the native select through script
    // on a real Arrow/Home/End gesture, so its change event is untrusted.
    workElement?.addEventListener('quality:act-decision-changed', () => markDirty());
    ['input', 'change'].forEach((type) =>
        document.addEventListener(type, (event) => {
            const target = event.target;
            if (!target || !target.tagName) {
                return;
            }
            const tag = target.tagName.toUpperCase();
            if ((tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') && insideWork(target)) {
                markDirty(event);
            }
        }),
    );
    document.addEventListener('click', (event) => {
        const target = event.target;
        if (!target || typeof target.closest !== 'function') {
            return;
        }
        if (
            target.closest(
                '[data-act-verdict-option], [data-add-assignee], [data-remove-assignee], ' +
                '[data-add-root-analysis], [data-add-corrective-action], [data-remove-root-analysis], [data-remove-corrective-action]',
            )
        ) {
            markDirty(event);
        }
    });

    const showConflictBanner = () => {
        if (conflictBanner) {
            conflictBanner.hidden = false;
        }
    };

    const disableStaleWorkflowActions = () => {
        // These submits would act on a status that no longer exists. Ordinary
        // fields and textareas stay editable so nothing typed is lost, and the
        // server-side row lock plus status re-check remains the real guard.
        document.querySelectorAll('[data-workflow-submit]').forEach((button) => {
            button.disabled = true;
        });
    };

    const blocks = {};

    const handleAccessLoss = () => {
        Object.keys(blocks).forEach((name) => {
            if (blocks[name]) {
                blocks[name].coordinator.stop();
            }
        });
        disableStaleWorkflowActions();
        if (accessBanner) {
            accessBanner.hidden = false;
        }
        if (conflictBanner) {
            conflictBanner.hidden = true;
        }
    };

    /**
     * The work block's own decision: replace, warn, or leave alone.
     *
     * An unchanged fingerprint means a reload would render exactly this block,
     * so nothing happens. A changed one replaces a clean form and warns on a
     * dirty one; the workflow submits are disabled only when the act's status
     * really moved, because those buttons act on a status. A fragment without
     * a fingerprint (an older server) is treated as changed.
     */
    const applyGuarded = (payload) => {
        const revision = typeof payload.revision === 'string' ? payload.revision : '';
        if (revision && revision === workRevision) {
            return false;
        }
        if (dirty) {
            showConflictBanner();
            const nextStatus = typeof payload.status_code === 'string' ? payload.status_code : '';
            if (nextStatus && statusCode && nextStatus !== statusCode) {
                disableStaleWorkflowActions();
            }
            return false;
        }
        workRevision = revision;
        if (typeof payload.status_code === 'string') {
            statusCode = payload.status_code;
        }
        return true;
    };

    const makeBlock = (selector, urlKey, options = {}) => {
        const element = document.querySelector(selector);
        const url = config.dataset[urlKey];
        if (!element || !url) {
            return null;
        }
        const coordinator = core.createRefreshCoordinator({
            url,
            apply(payload) {
                if (typeof payload.html !== 'string') {
                    return;
                }
                if (options.guardDirty && !applyGuarded(payload)) {
                    // Unchanged, or unsaved input wins: warn instead of replacing.
                    return;
                }
                element.innerHTML = payload.html;
                if (window.qualityFragments) {
                    // Dynamic formsets and assignee filtering must work again
                    // after the swap, using the very same initialisers.
                    window.qualityFragments.reinitialise(element);
                }
            },
            // A lost session (401, or a stray redirect) means every block on
            // every page is stale, not just this act: stop the whole client.
            // A per-act 404 only means this act became inaccessible — the
            // bell and every other coordinator keep working.
            onDenied: (reason) => (reason === 'auth' ? core.stop() : handleAccessLoss()),
        });
        return { element, coordinator };
    };

    // Only blocks present on the current tab exist; opening another tab is an
    // ordinary server render and is therefore already current.
    Object.assign(blocks, {
        summary: makeBlock('[data-live-act-summary]', 'summaryUrl'),
        side: makeBlock('[data-live-act-side]', 'sideUrl'),
        work: makeBlock('[data-live-act-work]', 'workUrl', { guardDirty: true }),
        history: makeBlock('[data-live-act-history]', 'historyUrl'),
        comments: makeBlock('[data-live-act-comments]', 'commentsUrl'),
        activities: makeBlock('[data-live-act-activities]', 'activitiesUrl'),
    });

    const refresh = (names) => {
        names.forEach((name) => {
            if (blocks[name]) {
                blocks[name].coordinator.schedule(null);
            }
        });
    };

    const isForThisAct = (payload, key) => Number(payload.data && payload.data[key]) === actId;

    core.registerAdapter({
        name: 'actDetail',
        revisions: ['acts', 'comments', 'activities'],
        refresh: () => refresh(['summary', 'side', 'work', 'history', 'comments', 'activities']),
        stop: () => Object.keys(blocks).forEach((name) => blocks[name] && blocks[name].coordinator.stop()),
    });

    core.onOpen(() => refresh(['summary', 'side', 'work', 'history', 'comments', 'activities']));

    core.subscribe(core.EVENT_TYPES.ACT_UPDATED, (payload) => {
        if (payload.resource_id !== actId) {
            return;
        }
        // An edit of the act changes what the work tab shows. Whether a dirty
        // form is warned is decided by the work block's fingerprint, not by
        // the event alone.
        refresh(['summary', 'side', 'work', 'history']);
    });

    core.subscribe(core.EVENT_TYPES.ACT_STATUS_CHANGED, (payload) => {
        if (payload.resource_id !== actId) {
            return;
        }
        // A clean work tab is replaced with current server markup, including
        // the actions the new status allows. A dirty one is left alone.
        refresh(['summary', 'side', 'work', 'history']);
        if (dirty) {
            showConflictBanner();
            disableStaleWorkflowActions();
        }
    });

    core.subscribe(core.EVENT_TYPES.COMMENT_CREATED, (payload) => {
        if (!isForThisAct(payload, 'act_id')) {
            return;
        }
        refresh(['comments']);
    });

    [
        core.EVENT_TYPES.TASK_CREATED,
        core.EVENT_TYPES.TASK_UPDATED,
        core.EVENT_TYPES.TASK_COMPLETED,
    ].forEach((eventType) =>
        core.subscribe(eventType, (payload) => {
            if (!isForThisAct(payload, 'act_id')) {
                return;
            }
            refresh(['activities']);
        }),
    );

    core.actDetail = {
        blocks,
        get isDirty() {
            return dirty;
        },
    };
})();
