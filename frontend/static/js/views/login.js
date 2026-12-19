import { api, apiUrl, errorMessage } from '../api.js';
import { esc } from '../constants.js';
import { navigate, routeSearch } from '../router.js';
import { refreshSession, showToast, state } from '../state.js';

export async function renderLoginView(root) {
  const params = new URLSearchParams(routeSearch());
  const errParam = params.get('error');
  const errLabels = {
    google_not_configured: 'Google sign-in is not configured on this server.',
    google_cancelled: 'Google sign-in was cancelled.',
    oauth_state_mismatch: 'Sign-in session expired or did not match. Please try again.',
    oauth_state_expired: 'Sign-in took too long. Please try again.',
    google_failed: 'Google sign-in failed. Please try again.',
  };

  let activeTab = params.get('mode') === 'municipal' || params.get('next') === '/municipal' ? 'municipal' : 'citizen';

  root.innerHTML = `
    <div class="login-grid">
      <section class="stack-md">
        <span class="hero-eyebrow">Aawaz · Nepal Civic Intelligence</span>
        <h1>Speak or snap a local issue. Track it until your municipality resolves it.</h1>
        <p class="page-subtitle">
          Built for all 753 municipalities across Nepal. Citizens report potholes, uncollected waste, blocked drains, and broken infrastructure by Nepali voice, text, or photo — even offline.
        </p>

        <div class="hero-features">
          <div class="hero-feature-tile">
            <strong>Nepali voice &amp; AI triage</strong>
            <span class="small soft">Record your issue in नेपाली or English. AI classifies sector, urgency, and suggested department.</span>
          </div>
          <div class="hero-feature-tile">
            <strong>753 municipalities &amp; GPS</strong>
            <span class="small soft">Automatic boundary detection maps coordinates to Province, District, Municipality, and Ward.</span>
          </div>
          <div class="hero-feature-tile">
            <strong>Offline-first PWA outbox</strong>
            <span class="small soft">Reports saved in IndexedDB when offline and automatically synced when signal returns.</span>
          </div>
          <div class="hero-feature-tile">
            <strong>Community &amp; Local Heroes</strong>
            <span class="small soft">Neighbours verify real fixes on the ground and earn validated monthly XP.</span>
          </div>
        </div>
      </section>

      <section class="card stack-md">
        <div class="row-between">
          <h2>Sign in to Aawaz</h2>
          <div class="segmented" id="login-mode-tabs">
            <button type="button" data-tab="citizen" class="${activeTab === 'citizen' ? 'active' : ''}">Citizen</button>
            <button type="button" data-tab="municipal" class="${activeTab === 'municipal' ? 'active' : ''}">Municipal Panel</button>
          </div>
        </div>

        ${errParam ? `<div class="banner banner-error">${esc(errLabels[errParam] || 'Could not sign in. Please try again.')}</div>` : ''}

        <div id="citizen-login-pane" class="stack-md" style="display:${activeTab === 'citizen' ? 'flex' : 'none'};">
          <div id="auth-providers-box" class="stack-md">
            <p class="muted small">Checking sign-in options…</p>
          </div>
        </div>

        <form id="municipal-login-pane" class="stack-md" style="display:${activeTab === 'municipal' ? 'flex' : 'none'};">
          <div class="banner small">
            Municipal administration control panel (simulated B2G workflow). Sign in with municipal credentials to triage incidents, inspect maps, and manage statuses.
          </div>
          <div class="field">
            <label for="mun-username">Username</label>
            <input id="mun-username" class="input" autocomplete="username" required placeholder="admin" />
          </div>
          <div class="field">
            <label for="mun-password">Password</label>
            <input id="mun-password" type="password" class="input" autocomplete="current-password" required placeholder="Enter control panel password" />
          </div>
          <div id="mun-login-err" class="banner banner-error" style="display:none;"></div>
          <button type="submit" id="mun-login-btn" class="btn btn-ink" style="width:100%;">
            Sign in to Municipal Control Panel
          </button>
        </form>
      </section>
    </div>
  `;

  const citizenPane = document.getElementById('citizen-login-pane');
  const munPane = document.getElementById('municipal-login-pane');
  const tabsEl = document.getElementById('login-mode-tabs');

  tabsEl.addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-tab]');
    if (!btn) return;
    activeTab = btn.dataset.tab;
    tabsEl.querySelectorAll('button').forEach((b) => b.classList.toggle('active', b === btn));
    citizenPane.style.display = activeTab === 'citizen' ? 'flex' : 'none';
    munPane.style.display = activeTab === 'municipal' ? 'flex' : 'none';
  });

  munPane.addEventListener('submit', async (e) => {
    e.preventDefault();
    const errEl = document.getElementById('mun-login-err');
    const btn = document.getElementById('mun-login-btn');
    errEl.style.display = 'none';
    btn.disabled = true;
    try {
      await api('/api/auth/municipal-login', {
        method: 'POST',
        json: {
          username: document.getElementById('mun-username').value,
          password: document.getElementById('mun-password').value,
        },
      });
      await refreshSession();
      showToast('Signed in to Municipal Control Panel.', 'ok');
      navigate('/municipal');
    } catch (err) {
      errEl.textContent = errorMessage(err);
      errEl.style.display = 'block';
      btn.disabled = false;
    }
  });

  const box = document.getElementById('auth-providers-box');
  try {
    const info = await api('/api/auth/providers');
    const parts = [];

    if (info.google) {
      parts.push(`
        <a class="btn btn-primary" style="width:100%;" data-external="true" href="${esc(apiUrl(`/api/auth/google?next=${encodeURIComponent(params.get('next') || '/')}`))}">
          Continue with Google
        </a>
      `);
    }

    if (info.dev && info.devAccounts?.length) {
      const citizenAccounts = info.devAccounts.filter((a) => a.role === 'citizen');
      const otherAccounts = info.devAccounts.filter((a) => a.role !== 'citizen');
      const ordered = [...citizenAccounts, ...otherAccounts];
      parts.push(`
        <div class="stack-sm">
          <div class="row-between">
            <strong class="small">Quick development sign-in</strong>
            <span class="badge badge-demo">Dev only</span>
          </div>
          <p class="small muted">Choose a citizen account to open the voice &amp; sector reporting dashboard, or switch to the Municipal Panel tab.</p>
          <div class="stack-sm">
            ${ordered
              .map(
                (acc) => `
              <button type="button" class="dev-account-btn" data-email="${esc(acc.email)}">
                <div>
                  <div style="font-weight:650;">${esc(acc.name)}</div>
                  <div class="small muted">${esc(acc.email)} · ${esc(acc.label)}</div>
                </div>
                <span class="badge ${acc.role === 'citizen' ? 'badge-submitted' : acc.role === 'officer' ? 'badge-under_review' : 'sev-high'}">${esc(acc.role)}</span>
              </button>
            `,
              )
              .join('')}
          </div>
        </div>
      `);
    } else if (!info.google) {
      parts.push(`<div class="banner banner-warn">Google sign-in is not configured. Configure GOOGLE_CLIENT_ID or enable DEV_AUTH.</div>`);
    }

    box.innerHTML = parts.join('<hr style="border:none;border-top:1px solid var(--border);margin:4px 0;">');

    box.querySelectorAll('.dev-account-btn').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const email = btn.dataset.email;
        btn.disabled = true;
        try {
          await api('/api/auth/dev-login', { method: 'POST', json: { email } });
          await refreshSession();
          showToast(`Signed in as ${email}`, 'ok');
          if (state.user?.role === 'officer' || state.user?.role === 'admin') {
            navigate('/municipal');
          } else if (!state.profile) {
            navigate('/onboarding');
          } else {
            navigate(params.get('next') || '/');
          }
        } catch (err) {
          showToast(errorMessage(err), 'error');
          btn.disabled = false;
        }
      });
    });
  } catch (err) {
    box.innerHTML = `<div class="banner banner-error">${esc(errorMessage(err))}</div>`;
  }
}
