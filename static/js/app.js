/**
 * Registry of UI initialisers that must run again after a live fragment
 * replacement.
 *
 * The same functions run on first page load and after every swap, so there is
 * exactly one implementation of each behaviour. Initialisers must be
 * idempotent: they mark what they have already wired and skip it next time.
 * No business validation lives here — that stays on the server.
 */
window.qualityFragments = (() => {
    const initialisers = [];
    const FLAG = 'qualityInitialised';

    return {
        register(name, initialise) {
            initialisers.push({ name, initialise });
            return initialise;
        },
        /** Run every initialiser over a freshly rendered subtree. */
        reinitialise(root) {
            const scope = root || document;
            initialisers.forEach(({ initialise }) => {
                try {
                    initialise(scope);
                } catch (error) {
                    // One broken initialiser must not stop the others or the page.
                }
            });
            document.dispatchEvent(
                new CustomEvent('quality:fragment-updated', { detail: { root: scope } }),
            );
        },
        /** True the first time it is asked about this element. */
        claim(element) {
            if (!element || element.dataset[FLAG] === 'true') {
                return false;
            }
            element.dataset[FLAG] = 'true';
            return true;
        },
    };
})();

function setNavigationToggle(toggle, open) {
    toggle.setAttribute('aria-expanded', String(open));
    toggle.setAttribute('aria-label', open ? 'Закрыть меню' : 'Открыть меню');
}

// Preserve the horizontal panel and its category controls on narrow section pages.
function bindMobileNavigation(sidebar, overlay, toggle, profileMenu) {
    const categories = [...sidebar.querySelectorAll('[data-nav-category]')];
    const submenuOf = (category) => document.getElementById(category.getAttribute('aria-controls'));
    const closeCategories = () => {
        categories.forEach((category) => {
            category.setAttribute('aria-expanded', 'false');
            submenuOf(category).hidden = true;
        });
    };
    const isOpen = () => sidebar.classList.contains('sidebar--open');
    const setOpen = (open) => {
        sidebar.classList.toggle('sidebar--open', open);
        overlay.hidden = !open;
        setNavigationToggle(toggle, open);
        if (open) {
            if (profileMenu) profileMenu.open = false;
        } else {
            closeCategories();
        }
    };

    categories.forEach((category) => {
        category.addEventListener('click', () => {
            const willOpen = category.getAttribute('aria-expanded') !== 'true';
            closeCategories();
            category.setAttribute('aria-expanded', String(willOpen));
            submenuOf(category).hidden = !willOpen;
        });
    });

    document.addEventListener('click', (event) => {
        if (!isOpen() || toggle.contains(event.target)) return;
        if (!sidebar.contains(event.target) || event.target.closest('a[href]')) setOpen(false);
    });
    profileMenu?.addEventListener('toggle', () => {
        if (profileMenu.open && isOpen()) setOpen(false);
    });
    return { isOpen, setOpen };
}

document.addEventListener('DOMContentLoaded', () => {
    const drawer = document.querySelector('[data-app-navigation]');
    const toggle = document.querySelector('[data-sidebar-toggle]');
    if (!drawer || !toggle) return;

    const desktop = window.matchMedia('(width > 950px)');
    const topbar = toggle.closest('.topbar');
    const profileMenu = topbar.querySelector('.profile-menu');
    const notificationMenu = topbar.querySelector('[data-notification-menu]');
    const sidebar = document.querySelector('[data-mobile-navigation]');
    const overlay = document.querySelector('[data-sidebar-overlay]');
    const mobile = sidebar && overlay && bindMobileNavigation(sidebar, overlay, toggle, profileMenu);
    const useDrawer = () => !mobile || desktop.matches;

    const syncToggle = () => {
        if (mobile?.isOpen()) mobile.setOpen(false);
        if (drawer.open) drawer.close();
        setNavigationToggle(toggle, false);
        toggle.setAttribute('aria-controls', useDrawer() ? drawer.id : sidebar.id);
        if (useDrawer()) toggle.setAttribute('aria-haspopup', 'dialog');
        else toggle.removeAttribute('aria-haspopup');
    };
    syncToggle();
    desktop.addEventListener('change', syncToggle);

    toggle.addEventListener('click', () => {
        if (!useDrawer()) {
            mobile.setOpen(!mobile.isOpen());
            return;
        }
        if (profileMenu) profileMenu.open = false;
        if (notificationMenu) notificationMenu.open = false;
        drawer.showModal();
        setNavigationToggle(toggle, true);
    });
    drawer.addEventListener('close', () => {
        if (drawer.open || (!useDrawer() && mobile.isOpen())) return;
        setNavigationToggle(toggle, false);
        toggle.focus({ preventScroll: true });
    });
    drawer.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') event.stopPropagation();
    });
    drawer.addEventListener('click', (event) => {
        if (event.target === drawer) {
            const bounds = drawer.getBoundingClientRect();
            if (event.clientX < bounds.left || event.clientX > bounds.right ||
                event.clientY < bounds.top || event.clientY > bounds.bottom) drawer.close();
        } else if (event.target.closest('a[href]') && event.button === 0 &&
            !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
            drawer.close();
        }
    });
});

document.addEventListener('DOMContentLoaded', () => {
    const menu = document.querySelector('[data-notification-menu]');
    if (!menu) {
        return;
    }

    const itemsContainer = menu.querySelector('[data-notification-items]');
    const counter = menu.querySelector('[data-notification-counter]');
    const summary = menu.querySelector('[data-notification-summary]');
    const markReadUrl = menu.dataset.markReadUrl;
    if (!itemsContainer || !counter || !summary || !markReadUrl) {
        return;
    }

    const getCsrfToken = () => {
        const match = document.cookie.match(/(?:^|; )csrftoken=([^;]*)/);
        return match ? decodeURIComponent(match[1]) : '';
    };

    const updateCounter = (unreadCount) => {
        const value = Number.isFinite(unreadCount) ? Math.max(0, unreadCount) : 0;
        counter.textContent = String(value);
        counter.hidden = value <= 0;
        summary.setAttribute(
            'aria-label',
            value > 0 ? `Уведомления: ${value} непрочитанных` : 'Уведомления',
        );
    };

    const showEmptyStateIfNeeded = () => {
        if (itemsContainer.querySelector('[data-notification-id]')) {
            return;
        }
        if (itemsContainer.querySelector('[data-notification-empty]')) {
            return;
        }
        const empty = document.createElement('p');
        empty.className = 'notification-menu__empty';
        empty.dataset.notificationEmpty = '';
        empty.textContent = 'Новых уведомлений нет.';
        itemsContainer.append(empty);
    };

    // Only the container's contents are ever swapped, never the container or the
    // <details> itself, so the handlers below keep finding freshly rendered
    // items and are never re-registered after a fragment refresh.
    const replaceItems = (html) => {
        itemsContainer.innerHTML = html;
        showEmptyStateIfNeeded();
    };

    // Opening the bell must not empty it: the user has to be able to read what
    // arrived. What was on screen is marked read only once the menu is
    // dismissed — by closing it, or by following one of its links away from the
    // page — so nothing disappears while it is being read.
    const markVisibleAsRead = ({ keepalive = false } = {}) => {
        const unreadItems = [...itemsContainer.querySelectorAll('[data-notification-unread="true"]')];
        if (!unreadItems.length) {
            return;
        }

        const formData = new FormData();
        unreadItems.forEach((item) => formData.append('ids', item.dataset.notificationId));

        fetch(markReadUrl, {
            method: 'POST',
            credentials: 'same-origin',
            headers: { 'X-CSRFToken': getCsrfToken() },
            body: formData,
            // A click on an item navigates away: the request must outlive the page.
            keepalive,
        })
            .then((response) => {
                if (!response.ok) {
                    throw new Error(`Unexpected status ${response.status}`);
                }
                return response.json();
            })
            .then((data) => {
                // Only what was actually marked: an item that arrived after the
                // request left is still unread and stays in the menu.
                unreadItems.forEach((item) => item.remove());
                showEmptyStateIfNeeded();
                updateCounter(data.unread_count);
            })
            .catch(() => {
                // Leave the menu and counter untouched on failure; server state is unchanged.
            });
    };

    menu.addEventListener('toggle', () => {
        if (menu.open) {
            return;
        }
        markVisibleAsRead();
    });

    itemsContainer.addEventListener('click', (event) => {
        if (event.target.closest && event.target.closest('[data-notification-id]')) {
            markVisibleAsRead({ keepalive: true });
        }
    });

    // The narrow contract the real-time client uses, so the bell's DOM rules
    // live in exactly one place. Absent on pages without a bell.
    window.qualityNotificationMenu = {
        element: menu,
        itemsContainer,
        updateCounter,
        replaceItems,
    };
});
