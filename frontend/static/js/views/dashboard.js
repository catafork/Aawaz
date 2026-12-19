import { api, errorMessage } from '../api.js';
import { createReportsMap } from '../components/mapPicker.js';
import { renderReportCard } from '../components/reportCard.js';
import {
  CATEGORY_META,
  CATEGORY_ORDER,
  STATUS_LABELS,
  esc,
  timeAgo,
} from '../constants.js';
import { discardOutboxItem, syncOutboxNow } from '../offline.js';
import { state } from '../state.js';

const OPEN_STATUSES = new Set(['submitted', 'under_review', 'in_progress']);

export async function renderDashboardView(root) {
  const p = state.profile;
  const displayName = p?.publicDisplayName || state.user?.email?.split('@')[0] || 'there';
  const activeQueue = state.outbox.filter((i) => i.status !== 'synced');
  const needsProfile = !p && state.user?.role === 'citizen';

  root.innerHTML = `
    <div class="dashboard-shell stack-lg">
      <section class="dash-hero">
        <div class="stack-sm" style="gap:6px;">
          <span class="hero-eyebrow">Namaste, ${esc(displayName)}</span>
          <h1 class="dashboard-title" style="margin:0;">What civic issue needs fixing?</h1>
          <p class="muted small" style="margin:0;">
            ${p ? `Ward ${p.wardNumber}, ${esc(p.municipalityName)} · ${esc(p.districtName)}` : 'Complete your profile to report in your ward.'}
          </p>
        </div>
        <div class="row-wrap">
          <a class="btn btn-primary btn-lg" href="/report/new">＋ Report an issue</a>
          <a class="btn btn-outline btn-lg" href="/explore">Explore map</a>
        </div>
      </section>

      ${
        needsProfile
          ? `<div class="banner banner-warn row-between">
               <span>Add your ward and municipality so reports reach the right office.</span>
               <a href="/onboarding" class="btn btn-sm btn-primary">Complete profile</a>
             </div>`
          : ''
      }

      <section class="stack-sm">
        <div class="row-between">
          <h2 class="section-title" style="margin:0;">Report in one tap</h2>
          <span class="small muted">Pick the issue type to start</span>
        </div>
        <div class="quick-cats">
          ${CATEGORY_ORDER.slice(0, 6)
            .map(
              (key) => `
            <a class="quick-cat-pill" href="/report/new?category=${key}">
              <span aria-hidden="true">${CATEGORY_META[key].icon}</span>
              ${esc(CATEGORY_META[key].label)}
            </a>
          `,
            )
            .join('')}
        </div>
      </section>

      <section class="dash-stats" aria-label="Your civic activity">
        <div class="stat-card">
          <div class="stat-label">Open reports</div>
          <div class="stat-value" id="stat-open">—</div>
          <div class="small muted">Waiting for resolution</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Resolved</div>
          <div class="stat-value" id="stat-resolved">—</div>
          <div class="small muted">Fixed by your municipality</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Local Hero XP</div>
          <div class="stat-value" id="stat-xp">—</div>
          <div class="small muted" id="stat-xp-sub">This month</div>
        </div>
      </section>

      ${
        activeQueue.length > 0
          ? `<section class="card stack-sm">
               <div class="row-between">
                 <div>
                   <h2 style="margin:0;">Offline outbox (${activeQueue.length})</h2>
                   <p class="small muted" style="margin:0;">Saved on this device — syncs when you are back online.</p>
                 </div>
                 <button type="button" id="sync-now-btn" class="btn btn-sm btn-ink">Sync now</button>
               </div>
               <div class="stack-sm">
                 ${activeQueue
                   .map(
                     (item) => `
                   <div class="card card-compact row-between" style="background:var(--bg-paper);">
                     <div style="min-width:0; flex:1;">
                       <div class="row-wrap">
                         <span class="badge ${item.status === 'failed' ? 'sev-critical' : 'badge-under_review'}">${esc(item.status)}</span>
                         <span class="small muted">${esc(timeAgo(new Date(item.createdAt).toISOString()))}</span>
                       </div>
                       <div class="small" style="margin-top:4px; font-weight:600;">${esc((item.fields?.description || '').slice(0, 120))}</div>
                       ${item.lastError ? `<div class="small" style="color:var(--vermilion);margin-top:2px;">${esc(item.lastError)}</div>` : ''}
                     </div>
                     <button type="button" class="btn btn-sm btn-outline discard-outbox" data-id="${esc(item.id)}">Discard</button>
                   </div>
                 `,
                   )
                   .join('')}
               </div>
             </section>`
          : ''
      }

      <section class="card stack-md">
        <div class="row-between" style="flex-wrap:wrap; gap:12px;">
          <div>
            <h2 style="margin:0;">Your reports</h2>
            <p class="small muted" style="margin:2px 0 0;">Track what you reported until it is fixed.</p>
          </div>
          <div class="segmented" id="dash-report-filter" role="tablist" aria-label="Filter your reports">
            <button type="button" data-filter="all" class="active">All</button>
            <button type="button" data-filter="open">Open</button>
            <button type="button" data-filter="resolved">Resolved</button>
          </div>
        </div>
        <div id="my-reports-list" class="stack-sm">
          <div class="reports-loading">
            <div class="spinner"></div>
            <span class="muted small">Loading your reports…</span>
          </div>
        </div>
      </section>

      <section class="card stack-md" id="nearby-section">
        <div class="row-between">
          <div>
            <h2 style="margin:0;">Nearby issues</h2>
            <p class="small muted" style="margin:2px 0 0;">
              ${p ? `Recent reports around ${esc(p.municipalityName)}` : 'Recent community reports'}
            </p>
          </div>
          <a href="/explore" class="btn btn-sm btn-outline">See all</a>
        </div>
        <div class="dash-nearby-grid">
          <div id="dash-map" class="map-box"></div>
          <div id="nearby-list" class="stack-sm">
            <p class="small muted">Loading nearby reports…</p>
          </div>
        </div>
      </section>
    </div>
  `;

  // Offline outbox actions
  const syncBtn = document.getElementById('sync-now-btn');
  if (syncBtn) {
    syncBtn.addEventListener('click', () => {
      syncOutboxNow().then(() => renderDashboardView(root));
    });
  }
  root.querySelectorAll('.discard-outbox').forEach((btn) => {
    btn.addEventListener('click', async () => {
      await discardOutboxItem(btn.dataset.id);
      renderDashboardView(root);
    });
  });

  // Load personal reports + XP in parallel
  const listEl = document.getElementById('my-reports-list');
  const statOpen = document.getElementById('stat-open');
  const statResolved = document.getElementById('stat-resolved');
  const statXp = document.getElementById('stat-xp');
  const statXpSub = document.getElementById('stat-xp-sub');
  let myReports = [];
  let currentFilter = 'all';

  function renderMine() {
    const filtered = myReports.filter((r) => {
      if (currentFilter === 'open') return OPEN_STATUSES.has(r.status);
      if (currentFilter === 'resolved') return r.status === 'resolved';
      return true;
    });

    if (!filtered.length) {
      listEl.innerHTML =
        myReports.length === 0
          ? `<div class="reports-empty" style="padding:28px 16px;">
               <h3 style="margin:0 0 4px;">No reports yet</h3>
               <p class="small muted" style="margin:0 0 14px;">Spotted a pothole, blocked drain or uncollected waste? Report it in under a minute.</p>
               <a href="/report/new" class="btn btn-primary">Report an issue</a>
             </div>`
          : `<p class="small muted" style="margin:0;">No ${currentFilter === 'open' ? 'open' : 'resolved'} reports right now.</p>`;
      return;
    }
    listEl.innerHTML = filtered.map(renderReportCard).join('');
  }

  const filterTabs = document.getElementById('dash-report-filter');
  filterTabs.addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-filter]');
    if (!btn) return;
    currentFilter = btn.dataset.filter;
    filterTabs.querySelectorAll('button').forEach((b) => b.classList.toggle('active', b === btn));
    renderMine();
  });

  const minePromise = api('/api/reports/mine')
    .then((data) => {
      myReports = data.items || [];
      const openCount = myReports.filter((r) => OPEN_STATUSES.has(r.status)).length;
      const resolvedCount = myReports.filter((r) => r.status === 'resolved').length;
      statOpen.textContent = String(openCount);
      statResolved.textContent = String(resolvedCount);
      renderMine();
    })
    .catch((err) => {
      listEl.innerHTML = `<div class="banner banner-error">${esc(errorMessage(err))}</div>`;
    });

  const xpPromise = api('/api/me/xp')
    .then((data) => {
      const xp = data.xp;
      statXp.textContent = String(xp.totalXp);
      statXpSub.textContent = `${xp.monthLabel} · +${xp.monthXp} this month`;
    })
    .catch(() => {
      statXp.textContent = '—';
      statXpSub.textContent = 'Ledger unavailable';
    });

  // Nearby issues (map + compact list)
  const nearbyList = document.getElementById('nearby-list');
  const nearbyPromise = (async () => {
    const qs = new URLSearchParams({ status: 'all', limit: '6', offset: '0' });
    if (p?.municipalityId) qs.set('municipalityId', String(p.municipalityId));
    else qs.set('municipalityId', 'all');

    try {
      const data = await api(`/api/reports/explore?${qs.toString()}`);
      const items = data.items || [];
      createReportsMap('dash-map', items, { esc });

      if (!items.length) {
        nearbyList.innerHTML = `<p class="small muted" style="margin:0;">No community reports here yet.</p>`;
        return;
      }
      nearbyList.innerHTML = items
        .slice(0, 5)
        .map((r) => {
          const meta = CATEGORY_META[r.category] || { icon: '📋', label: r.categoryLabel };
          return `
            <a class="nearby-item" href="/reports/${esc(r.id)}">
              <span class="nearby-icon" aria-hidden="true">${meta.icon}</span>
              <span class="nearby-body">
                <span class="nearby-title">${esc(r.summary || r.description.slice(0, 80))}</span>
                <span class="nearby-meta">
                  Ward ${r.wardNumber} · ${esc(r.municipalityName)} · ${esc(timeAgo(r.createdAt))}
                </span>
              </span>
              <span class="badge badge-${esc(r.status)}">${esc(STATUS_LABELS[r.status] || r.status)}</span>
            </a>
          `;
        })
        .join('');
    } catch (err) {
      nearbyList.innerHTML = `<div class="banner banner-error">${esc(errorMessage(err))}</div>`;
    }
  })();

  await Promise.allSettled([minePromise, xpPromise, nearbyPromise]);
}
