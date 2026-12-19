import { api } from './api.js';

export const state = {
  user: null,
  profile: null,
  sessionLoaded: false,
  online: typeof navigator !== 'undefined' ? navigator.onLine : true,
  outbox: [],
  locationBundle: null,
};

const listeners = new Set();

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function notify() {
  for (const fn of listeners) fn(state);
}

export async function refreshSession() {
  try {
    const data = await api('/api/auth/me');
    state.user = data.user;
    state.profile = data.profile;
  } catch {
    state.user = null;
    state.profile = null;
  } finally {
    state.sessionLoaded = true;
    notify();
  }
}

export function showToast(message, kind = 'info') {
  const root = document.getElementById('toast-root');
  if (!root) return;
  const el = document.createElement('div');
  el.className = `toast ${kind === 'error' ? 'error' : kind === 'ok' ? 'ok' : ''}`;
  el.textContent = message;
  root.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}
