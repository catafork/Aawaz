import { bindShellEvents, renderShell } from './components/nav.js';
import { initOfflineAndPwa } from './offline.js';
import { initRouter, navigate, onRouteChange, routePathname, routeSearch } from './router.js';
import { refreshSession, state, subscribe } from './state.js';
import { renderAudioPermissionView } from './views/audioPermission.js';
import { renderDashboardView } from './views/dashboard.js';
import { renderExploreView } from './views/explore.js';
import { renderLandingView } from './views/landing.js';
import { renderLeaderboardView } from './views/leaderboard.js';
import { renderLoginView } from './views/login.js';
import { renderMunicipalView } from './views/municipal.js';
import { renderOnboardingView } from './views/onboarding.js';
import { renderReportDetailView } from './views/reportDetail.js';
import { renderReportNewView } from './views/reportNew.js';

const appRoot = document.getElementById('app');
let renderSeq = 0;

async function renderCurrentRoute() {
  if (!state.sessionLoaded) return;
  const seq = ++renderSeq;

  const path = routePathname();
  const user = state.user;
  const isOfficial = user && (user.role === 'officer' || user.role === 'admin');

  // Unauthenticated access: only landing ('/') and '/login' are public.
  if (!user && path !== '/' && path !== '/login') {
    const next = encodeURIComponent(path + routeSearch());
    navigate(`/login?next=${next}`, { replace: true });
    return;
  }

  // Post-login redirect logic for citizens
  if (user && user.role === 'citizen') {
    const audioPerm = sessionStorage.getItem('aawaz-audio-permission');
    const audioHandled = audioPerm === 'skipped' || audioPerm === 'granted';

    if (path === '/login' || path === '/') {
      if (!audioHandled) {
        navigate('/audio-permission', { replace: true });
        return;
      }
      if (!state.profile) {
        navigate('/onboarding', { replace: true });
        return;
      }
      if (path === '/login') {
        navigate('/', { replace: true });
        return;
      }
    }

    if (!state.profile && path !== '/onboarding' && path !== '/profile' && path !== '/audio-permission') {
      navigate('/onboarding', { replace: true });
      return;
    }
  }

  // Municipal user redirects
  if (isOfficial && (path === '/login' || path === '/' || path === '/audio-permission' || path === '/onboarding' || path === '/profile')) {
    navigate('/municipal', { replace: true });
    return;
  }

  // Guard citizen-only / official-only views
  if (path === '/audio-permission' && (!user || isOfficial)) {
    navigate(isOfficial ? '/municipal' : '/login', { replace: true });
    return;
  }
  if (path === '/municipal' && !isOfficial) {
    navigate('/', { replace: true });
    return;
  }

  const needsShell = Boolean(user);
  if (needsShell) {
    appRoot.innerHTML = renderShell('<div id="view-root"></div>');
    bindShellEvents();
  } else {
    appRoot.innerHTML = '<div id="view-root"></div>';
  }

  const viewRoot = document.getElementById('view-root');
  if (seq !== renderSeq) return;

  if (path === '/login') {
    await renderLoginView(viewRoot);
  } else if (path === '/audio-permission') {
    await renderAudioPermissionView(viewRoot);
  } else if (path === '/onboarding' || path === '/profile') {
    await renderOnboardingView(viewRoot);
  } else if (path === '/report/new') {
    await renderReportNewView(viewRoot);
  } else if (path === '/explore') {
    await renderExploreView(viewRoot);
  } else if (path === '/leaderboard') {
    await renderLeaderboardView(viewRoot);
  } else if (path === '/municipal') {
    await renderMunicipalView(viewRoot);
  } else if (path.startsWith('/reports/')) {
    const reportId = decodeURIComponent(path.slice('/reports/'.length));
    await renderReportDetailView(viewRoot, reportId);
  } else if (path === '/') {
    if (user) {
      await renderDashboardView(viewRoot);
    } else {
      await renderLandingView(viewRoot);
    }
  } else {
    if (user) {
      await renderDashboardView(viewRoot);
    } else {
      await renderLandingView(viewRoot);
    }
  }
}

async function boot() {
  try {
    initRouter();
    initOfflineAndPwa((url) => navigate(url));
    onRouteChange(() => {
      renderCurrentRoute();
    });
    subscribe((nextState) => {
      const pill = document.querySelector('.conn-pill');
      if (pill) {
        pill.textContent = nextState.online ? 'Online' : 'Offline';
        pill.classList.toggle('offline', !nextState.online);
      }
    });

    await refreshSession();
    await renderCurrentRoute();
  } catch (err) {
    if (appRoot) {
      appRoot.innerHTML = `<div class="page-wrap"><div class="banner banner-error">Failed to start Aawaz: ${String(err?.message || err)}</div></div>`;
    }
  }
}

boot();
