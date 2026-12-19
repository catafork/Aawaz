import { api } from '../api.js';
import { esc, initials } from '../constants.js';
import { navigate, routePathname } from '../router.js';
import { refreshSession, showToast, state } from '../state.js';

const FAVICON_URL = new URL('../../../favicon.svg', import.meta.url).href;

export function renderShell(contentHtml) {
  const path = routePathname();
  const user = state.user;
  const profile = state.profile;
  const isOfficial = user && (user.role === 'officer' || user.role === 'admin');
  const displayName = profile?.publicDisplayName || user?.email?.split('@')[0] || 'Account';

  const navItems = user
    ? [
        ...(isOfficial
          ? [{ href: '/municipal', label: 'Dashboard', match: (p) => p === '/municipal' }]
          : [{ href: '/', label: 'Dashboard', match: (p) => p === '/' }]),
        ...(isOfficial ? [] : [{ href: '/report/new', label: 'Report Issue', match: (p) => p === '/report/new' }]),
        { href: '/explore', label: 'Explore', match: (p) => p === '/explore' || p.startsWith('/reports/') },
        { href: '/leaderboard', label: 'Local Heroes', match: (p) => p === '/leaderboard' },
      ]
    : [
        { href: '/explore', label: 'Explore Reports', match: (p) => p === '/explore' || p.startsWith('/reports/') },
        { href: '/leaderboard', label: 'Local Heroes', match: (p) => p === '/leaderboard' },
      ];

  return `
    <header class="topbar">
      <div class="topbar-inner">
        <a class="brand" href="/">
          <img src="${FAVICON_URL}" alt="" />
          <span>Aawaz</span>
        </a>

        <nav class="nav-links" aria-label="Primary navigation">
          ${navItems
            .map(
              (item) =>
                `<a class="nav-link ${item.match(path) ? 'active' : ''}" href="${item.href}">${esc(item.label)}</a>`,
            )
            .join('')}
        </nav>

        <div class="nav-actions">
          <span class="conn-pill ${state.online ? '' : 'offline'}">${state.online ? 'Online' : 'Offline'}</span>
          ${
            user
              ? `
            <a class="user-chip" href="/profile" title="Edit profile">
              <span class="avatar-circle">${esc(initials(displayName))}</span>
              <span>${esc(displayName)}</span>
            </a>
            <button type="button" id="logout-btn" class="btn btn-sm btn-ghost-light">Sign out</button>
          `
              : `<a class="btn btn-sm btn-ghost-light" href="/login">Sign in</a>`
          }
        </div>
      </div>
    </header>

    ${
      !state.online
        ? `<div class="page-wrap" style="padding-bottom:0;padding-top:12px;">
             <div class="banner banner-warn">
               You are currently offline. You can still compose civic reports — they will be stored in your offline outbox and synced automatically once connected.
             </div>
           </div>`
        : ''
    }

    <main class="page-wrap">
      ${contentHtml}
    </main>

    <nav class="mobile-nav" aria-label="Mobile navigation">
      ${navItems
        .map(
          (item) =>
            `<a class="${item.match(path) ? 'active' : ''}" href="${item.href}">${esc(item.label)}</a>`,
        )
        .join('')}
      ${
        user
          ? `<a class="${path === '/profile' ? 'active' : ''}" href="/profile">Profile</a>`
          : `<a class="${path === '/login' ? 'active' : ''}" href="/login">Sign in</a>`
      }
    </nav>
  `;
}

export function bindShellEvents() {
  const logoutBtn = document.getElementById('logout-btn');
  if (logoutBtn) {
    logoutBtn.addEventListener('click', async () => {
      try {
        await api('/api/auth/logout', { method: 'POST' });
        sessionStorage.removeItem('aawaz-audio-permission');
        await refreshSession();
        showToast('Signed out.');
        navigate('/login');
      } catch {
        showToast('Could not sign out cleanly.', 'error');
      }
    });
  }
}
