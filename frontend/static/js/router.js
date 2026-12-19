import { IS_STATIC_PREVIEW } from './api.js';

const listeners = new Set();

function parseHashRoute() {
  const raw = (window.location.hash || '').replace(/^#/, '');
  if (!raw || !raw.startsWith('/')) return { pathname: '/', search: '' };
  const idx = raw.indexOf('?');
  return idx >= 0
    ? { pathname: raw.slice(0, idx) || '/', search: raw.slice(idx) }
    : { pathname: raw, search: '' };
}

export function routePathname() {
  if (IS_STATIC_PREVIEW) return parseHashRoute().pathname;
  return window.location.pathname;
}

export function routeSearch() {
  if (IS_STATIC_PREVIEW) return parseHashRoute().search;
  return window.location.search;
}

export function currentPath() {
  return routePathname() + routeSearch();
}

export function navigate(to, { replace = false } = {}) {
  const normalized = to.startsWith('/') ? to : `/${to}`;
  if (normalized === currentPath()) return;

  if (IS_STATIC_PREVIEW) {
    const targetHash = `#${normalized}`;
    if (replace) window.history.replaceState(null, '', targetHash);
    else window.history.pushState(null, '', targetHash);
  } else {
    if (replace) window.history.replaceState(null, '', normalized);
    else window.history.pushState(null, '', normalized);
  }

  window.scrollTo({ top: 0, behavior: 'auto' });
  for (const fn of listeners) fn();
}

export function onRouteChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function initRouter() {
  window.addEventListener('popstate', () => {
    for (const fn of listeners) fn();
  });
  if (IS_STATIC_PREVIEW) {
    window.addEventListener('hashchange', () => {
      for (const fn of listeners) fn();
    });
  }

  document.addEventListener('click', (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
      return;
    }
    const anchor = event.target.closest('a[href]');
    if (!anchor) return;
    if (anchor.hasAttribute('download') || anchor.getAttribute('target') === '_blank' || anchor.dataset.external === 'true') {
      return;
    }
    const href = anchor.getAttribute('href');
    if (!href || !href.startsWith('/') || href.startsWith('/api/') || href.startsWith('/uploads/')) {
      return;
    }
    event.preventDefault();
    navigate(href);
  });
}
