import { api, apiUrl, errorMessage } from '../api.js';
import { esc } from '../constants.js';
import { navigate, routeSearch } from '../router.js';
import { refreshSession, showToast, state } from '../state.js';

export async function renderLoginView(root) {
  const params = new URLSearchParams(routeSearch());
  const errParam = params.get('error');
  const next = params.get('next') || '/';
  const errLabels = {
    google_not_configured: 'Google sign-in is not configured on this server.',
    google_cancelled: 'Google sign-in was cancelled.',
    oauth_state_mismatch: 'Sign-in session expired or did not match. Please try again.',
    oauth_state_expired: 'Sign-in took too long. Please try again.',
    google_failed: 'Google sign-in failed. Please try again.',
  };

  root.innerHTML = `
    <div class="login-shell">
      <aside class="login-hero" aria-hidden="true">
        <div class="hero-bg"></div>
        <div class="hero-content">
          <div class="hero-badge">
            <span class="badge-dot"></span>
            <span>Nepal's Civic Intelligence Platform</span>
          </div>

          <h1 class="hero-title">
            Your Voice,<br />
            <span class="hero-accent">Actionable Change</span>
          </h1>

          <p class="hero-subtitle">
            Report potholes, blocked drains, unmanaged waste, and damaged infrastructure
            using text, photos, or <strong>Nepali voice</strong>. Works offline, syncs automatically.
          </p>

          <ul class="hero-benefits">
            <li>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <polyline points="20 6 9 17 4 12"/>
              </svg>
              <span>753 Municipalities covered</span>
            </li>
            <li>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <polyline points="20 6 9 17 4 12"/>
              </svg>
              <span>Real-time sync &amp; offline support</span>
            </li>
            <li>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <polyline points="20 6 9 17 4 12"/>
              </svg>
              <span>Nepali voice → AI triage</span>
            </li>
          </ul>

          <div class="hero-trust">
            <p class="trust-label">Built for citizens across Nepal</p>
            <div class="trust-meta">
              <span class="trust-stat"><strong>6,743</strong> Wards</span>
              <span class="trust-divider"></span>
              <span class="trust-stat"><strong>100%</strong> Free</span>
              <span class="trust-divider"></span>
              <span class="trust-stat"><strong>Privacy</strong> First</span>
            </div>
          </div>
        </div>
      </aside>

      <main class="login-main">
        <div class="login-card">
          <header class="login-header">
            <a href="/" class="login-brand" aria-label="Aawaz Home">
              <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"/>
                <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
              </svg>
              <span>Aawaz</span>
            </a>
          </header>

          <div class="login-heading">
            <h2>Sign in to your account</h2>
            <p class="muted small">Citizens sign in with a username or email. Municipal officers use their municipal username.</p>
          </div>

          ${errParam ? `<div class="banner banner-error" role="alert">${esc(errLabels[errParam] || 'Could not sign in. Please try again.')}</div>` : ''}

          <form id="login-form" class="login-form" novalidate>
            <div class="field">
              <label for="login-email">Username or email</label>
              <input id="login-email" name="identifier" type="text" class="input" autocomplete="username" autocapitalize="none" spellcheck="false" required placeholder="Enter your username or email" />
            </div>
            <div class="field">
              <label for="login-password">Password</label>
              <div class="pw-wrap">
                <input id="login-password" name="password" type="password" class="input" autocomplete="current-password" required placeholder="Enter your password" />
                <button type="button" id="toggle-password" class="pw-toggle" aria-label="Show password">Show</button>
              </div>
            </div>

            <div id="login-error" class="banner banner-error" role="alert" style="display:none;"></div>

            <button type="submit" id="login-submit" class="btn btn-primary btn-lg" style="width:100%;">
              Sign in
            </button>
          </form>

          <div class="login-divider"><span>or</span></div>

          <button type="button" id="google-login-btn" class="btn btn-google" style="width:100%;">
            <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
              <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
              <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
              <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
              <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
            </svg>
            Continue with Google
          </button>
          <p class="small muted login-google-hint" id="google-login-hint"></p>

          <footer class="login-footer">
            <p class="muted small text-center">By continuing, you agree to our <a href="#">Terms of Service</a> and <a href="#">Privacy Policy</a>.</p>
          </footer>
        </div>
      </main>
    </div>
  `;

  const form = document.getElementById('login-form');
  const emailInput = document.getElementById('login-email');
  const passwordInput = document.getElementById('login-password');
  const errEl = document.getElementById('login-error');
  const submitBtn = document.getElementById('login-submit');
  const toggleBtn = document.getElementById('toggle-password');
  const googleBtn = document.getElementById('google-login-btn');
  let googleEnabled = false;

  toggleBtn.addEventListener('click', () => {
    const showing = passwordInput.type === 'text';
    passwordInput.type = showing ? 'password' : 'text';
    toggleBtn.textContent = showing ? 'Show' : 'Hide';
    toggleBtn.setAttribute('aria-label', showing ? 'Show password' : 'Hide password');
  });

  function showError(message) {
    errEl.textContent = message;
    errEl.style.display = 'block';
  }

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    errEl.style.display = 'none';
    const email = emailInput.value.trim();
    const password = passwordInput.value;
    if (!email || !password) {
      showError('Enter your username/email and password.');
      return;
    }
    submitBtn.disabled = true;
    try {
      await api('/api/auth/login', { method: 'POST', json: { email, password } });
      await refreshSession();
      showToast('Signed in.', 'ok');
      if (state.user?.role === 'officer' || state.user?.role === 'admin') {
        navigate('/municipal');
      } else if (!state.profile) {
        navigate('/onboarding');
      } else {
        navigate(next === '/login' ? '/' : next);
      }
    } catch (err) {
      showError(errorMessage(err));
      submitBtn.disabled = false;
    }
  });

  googleBtn.addEventListener('click', () => {
    if (!googleEnabled) {
      showError('Google sign-in is not configured on this server yet.');
      return;
    }
    window.location.assign(apiUrl(`/api/auth/google?next=${encodeURIComponent(next)}`));
  });

  try {
    const info = await api('/api/auth/providers');
    googleEnabled = Boolean(info.google);
    document.getElementById('google-login-hint').textContent = googleEnabled
      ? 'New here? Continue with Google to create an account instantly.'
      : '';
  } catch {
    document.getElementById('google-login-hint').textContent = '';
  }
}
