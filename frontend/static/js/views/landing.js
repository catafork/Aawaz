import { navigate } from '../router.js';
import { state, refreshSession } from '../state.js';

export async function renderLandingView(root) {
  // Check if already authenticated - if so, redirect to appropriate page
  if (state.sessionLoaded && state.user) {
    if (state.user.role === 'officer' || state.user.role === 'admin') {
      navigate('/municipal');
    } else if (!state.profile) {
      navigate('/onboarding');
    } else {
      navigate('/');
    }
    return;
  }

  const FAVICON_URL = new URL('../../../favicon.svg', import.meta.url).href;

  root.innerHTML = `
    <div class="landing-shell">
      <header class="topbar">
        <div class="topbar-inner">
          <a class="brand" href="/">
            <img src="${FAVICON_URL}" alt="" />
            <span>Aawaz</span>
          </a>
          <div class="nav-actions">
            <a class="btn btn-sm btn-ghost-light" href="/login?mode=municipal">Municipal Panel</a>
            <a class="btn btn-sm btn-primary" href="/login">Citizen Sign in</a>
          </div>
        </div>
      </header>

      <!-- Hero Section -->
      <section class="landing-hero">
        <div class="hero-bg" aria-hidden="true">
          <div class="hero-gradient"></div>
          <div class="hero-pattern"></div>
        </div>
        <div class="hero-content">
          <div class="hero-badge">
            <span class="badge-pulse"></span>
            <span>AI-Powered Civic Intelligence for Nepal</span>
          </div>
          
          <h1 class="hero-title">
            Your Voice,<br />
            <span class="hero-accent">Actionable Change</span>
          </h1>
          
          <p class="hero-subtitle">
            Report potholes, blocked drains, unmanaged waste, and damaged infrastructure 
            using text, photos, or <strong>Nepali voice</strong>. Works offline, syncs automatically.
          </p>
          
          <div class="hero-actions">
            <a href="/login" class="btn btn-primary btn-lg">
              <span>Get Started</span>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M5 12h14M12 5l7 7-7 7"/>
              </svg>
            </a>
            <a href="/explore" class="btn btn-outline btn-lg">Explore Reports</a>
          </div>
          
          <div class="hero-trust">
            <div class="trust-item">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
              </svg>
              <span>753 Municipalities</span>
            </div>
            <div class="trust-item">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M12 20h9M12 20l-3-3 3-3M12 20l9-9-9-9M2 12h20"/>
              </svg>
              <span>Real-time Sync</span>
            </div>
            <div class="trust-item">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
                <path d="M9 12l2 2 4-4"/>
              </svg>
              <span>Offline-First</span>
            </div>
            <div class="trust-item">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <circle cx="12" cy="12" r="10"/>
                <path d="M8 14s1.5 2 4 2 4-2 4-2"/>
                <line x1="9" y1="9" x2="9.01" y2="9"/>
                <line x1="15" y1="9" x2="15.01" y2="9"/>
              </svg>
              <span>Nepali Voice</span>
            </div>
          </div>
        </div>
      </section>

      <!-- How It Works -->
      <section class="landing-section">
        <div class="section-header">
          <h2>How Aawaz Works</h2>
          <p>Simple, powerful, and designed for every citizen</p>
        </div>
        <div class="steps-grid">
          <div class="step-card">
            <div class="step-number">1</div>
            <div class="step-icon">
              <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/>
                <circle cx="12" cy="13" r="4"/>
              </svg>
            </div>
            <h3>Capture & Report</h3>
            <p>Snap a photo, type a description, or record your voice in Nepali. Pin the exact location on the map.</p>
          </div>
          <div class="step-card">
            <div class="step-number">2</div>
            <div class="step-icon">
              <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/>
                <polyline points="3.27 6.96 12 12.01 20.73 6.96"/>
                <line x1="12" y1="22.08" x2="12" y2="12"/>
              </svg>
            </div>
            <h3>AI Triages Instantly</h3>
            <p>Our AI categorizes, assesses severity, detects duplicates, and routes to the right municipal department.</p>
          </div>
          <div class="step-card">
            <div class="step-number">3</div>
            <div class="step-icon">
              <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/>
                <circle cx="9" cy="7" r="4"/>
                <path d="M23 21v-2a4 4 0 0 0-3-3.87"/>
                <path d="M16 3.13a4 4 0 0 1 0 7.75"/>
              </svg>
            </div>
            <h3>Community Verifies</h3>
            <p>Neighbors confirm issues, add evidence, and earn Local Heroes XP for validated contributions.</p>
          </div>
          <div class="step-card">
            <div class="step-number">4</div>
            <div class="step-icon">
              <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/>
                <polyline points="22 4 12 14.01 9 11.01"/>
              </svg>
            </div>
            <h3>Track to Resolution</h3>
            <p>Monitor progress from submission to fix. Municipal officers update status with resolution notes.</p>
          </div>
        </div>
      </section>

      <!-- Features -->
      <section class="landing-section landing-section-alt">
        <div class="section-header">
          <h2>Built for Nepal</h2>
          <p>Every feature designed for our municipalities, wards, and citizens</p>
        </div>
        <div class="features-grid">
          <div class="feature-card">
            <div class="feature-icon">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/>
                <circle cx="12" cy="10" r="3"/>
              </svg>
            </div>
            <h3>Nepal Admin Hierarchy</h3>
            <p>Province → District → Municipality → Ward. Searchable dropdowns with GPS auto-detection.</p>
          </div>
          <div class="feature-card">
            <div class="feature-icon">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"/>
                <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
                <line x1="12" y1="19" x2="12" y2="22"/>
              </svg>
            </div>
            <h3>Nepali Voice Input</h3>
            <p>Record in नेपाली — transcribed via Deepgram, translated to English, fully editable before submit.</p>
          </div>
          <div class="feature-card">
            <div class="feature-icon">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <rect x="2" y="3" width="20" height="14" rx="2"/>
                <path d="M8 21h8M12 17v4"/>
              </svg>
            </div>
            <h3>Offline-First PWA</h3>
            <p>Reports save to IndexedDB offline. Auto-sync when online. Installable on mobile like a native app.</p>
          </div>
          <div class="feature-card">
            <div class="feature-icon">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/>
                <circle cx="9" cy="7" r="4"/>
                <path d="M23 21v-2a4 4 0 0 0-3-3.87"/>
                <path d="M16 3.13a4 4 0 0 1 0 7.75"/>
              </svg>
            </div>
            <h3>Community Verification</h3>
            <p>Citizens verify nearby reports, add evidence, flag duplicates. Anti-abuse limits prevent spam.</p>
          </div>
          <div class="feature-card">
            <div class="feature-icon">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <circle cx="12" cy="12" r="10"/>
                <path d="M12 6v6l4 2"/>
              </svg>
            </div>
            <h3>Local Heroes XP</h3>
            <p>Earn XP for validated reports. Monthly leaderboards. Public display names only — privacy first.</p>
          </div>
          <div class="feature-card">
            <div class="feature-icon">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>
                <polyline points="9 22 9 12 15 12 15 22"/>
              </svg>
            </div>
            <h3>Municipal Dashboard</h3>
            <p>Interactive map, ward analytics, department routing, AI summaries — simulated for demo.</p>
          </div>
        </div>
      </section>

      <!-- CTA Section -->
      <section class="landing-cta">
        <div class="cta-content">
          <h2>Ready to Make a Difference?</h2>
          <p>Join thousands of citizens improving their wards. Sign in with Google or try our demo accounts.</p>
          <div class="cta-actions">
            <a href="/login" class="btn btn-primary btn-lg">Start Reporting</a>
            <a href="/login?mode=municipal" class="btn btn-ghost-light btn-lg">Municipal Control Panel</a>
          </div>
        </div>
      </section>

      <!-- Footer -->
      <footer class="landing-footer">
        <div class="footer-grid">
          <div class="footer-brand">
            <div class="brand-mark">
              <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"/>
                <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
              </svg>
            </div>
            <p>Aawaz — Civic Intelligence Platform for Nepal</p>
          </div>
          <div class="footer-links">
            <h4>Citizen</h4>
            <a href="/login">Citizen Sign in</a>
            <a href="/report/new">Report Issue</a>
            <a href="/explore">Explore</a>
            <a href="/leaderboard">Local Heroes</a>
          </div>
          <div class="footer-links">
            <h4>Municipal</h4>
            <a href="/login?mode=municipal">Municipal Control Panel</a>
            <a href="/municipal">Triage Queue</a>
          </div>
          <div class="footer-links">
            <h4>Platform</h4>
            <a href="/login">Offline-First PWA</a>
            <a href="/login">Nepali Voice Pipeline</a>
          </div>
        </div>
        <div class="footer-bottom">
          <p>Simulated municipal workflow · No government affiliation · Built for Nepal's 753 municipalities</p>
        </div>
      </footer>
    </div>
  `;
}