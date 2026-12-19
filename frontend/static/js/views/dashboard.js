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

const STATUS_COLORS = {
  submitted: '#1d578a',
  under_review: '#e08b1f',
  in_progress: '#6d4fc2',
  resolved: '#1f6e4a',
  rejected: '#94a3ad',
  duplicate: '#c4b69e',
};

function donutGradient(parts) {
  const total = parts.reduce((sum, p) => sum + p.value, 0);
  if (!total) return 'conic-gradient(#e5ded2 0 100%)';
  let acc = 0;
  const stops = parts
    .filter((p) => p.value > 0)
    .map((p) => {
      const from = (acc / total) * 360;
      acc += p.value;
      const to = (acc / total) * 360;
      return `${p.color} ${from.toFixed(1)}deg ${to.toFixed(1)}deg`;
    });
  return `conic-gradient(${stops.join(', ')})`;
}

function renderStatusDonut(parts, total) {
  const sum = parts.reduce((acc, p) => acc + p.value, 0) || 1;
  if (!total) {
    return `<p class="small muted" style="margin:0;">Submit your first report to see your status breakdown here.</p>`;
  }
  return `
    <div class="donut-wrap">
      <div class="donut" style="background:${donutGradient(parts)};">
        <div class="donut-hole">
          <span class="donut-value">${total}</span>
          <span class="donut-label">reports</span>
        </div>
      </div>
      <div class="donut-legend">
        ${parts
          .filter((p) => p.value > 0)
          .map(
            (p) => `
          <div class="legend-row">
            <span class="legend-dot" style="background:${p.color};"></span>
            <span class="legend-name">${esc(p.label)}</span>
            <span class="legend-value">${p.value} <span class="muted">(${Math.round((p.value / sum) * 100)}%)</span></span>
          </div>
        `,
          )
          .join('')}
      </div>
    </div>
  `;
}

function renderMonthlyActivity(reports) {
  const months = [];
  const now = new Date();
  for (let i = 5; i >= 0; i -= 1) {
    const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
    months.push({
      key: `${d.getFullYear()}-${d.getMonth()}`,
      label: d.toLocaleDateString('en-GB', { month: 'short' }),
      count: 0,
    });
  }
  const byKey = new Map(months.map((m) => [m.key, m]));
  for (const r of reports) {
    const d = new Date(r.createdAt);
    const bucket = byKey.get(`${d.getFullYear()}-${d.getMonth()}`);
    if (bucket) bucket.count += 1;
  }
  const max = Math.max(1, ...months.map((m) => m.count));
  return `
    <div class="spark-bars" role="img" aria-label="Reports submitted per month over the last six months">
      ${months
        .map(
          (m) => `
        <div class="spark-col">
          <span class="spark-count">${m.count}</span>
          <div class="spark-track">
            <div class="spark-bar" style="height:${m.count ? Math.max(8, Math.round((m.count / max) * 100)) : 3}%;"></div>
          </div>
          <span class="spark-label">${esc(m.label)}</span>
        </div>
      `,
        )
        .join('')}
    </div>
  `;
}

export async function renderDashboardView(root) {
  const p = state.profile;
  const displayName = p?.publicDisplayName || state.user?.email?.split('@')[0] || 'there';
  const activeQueue = state.outbox.filter((i) => i.status !== 'synced');
  const needsProfile = !p && state.user?.role === 'citizen';

  root.innerHTML = `
    <div class="dashboard-shell stack-lg">
      <section class="dash-hero">
        <div class="stack-sm" style="gap:6px;">
          <span class="hero-eyebrow">Citizen dashboard</span>
          <span class="hero-eyebrow" style="color:var(--vermilion);">Namaste, ${esc(displayName)}</span>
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

      <section class="dash-stats" aria-label="Your civic activity">
        <div class="stat-card kpi-card">
          <div class="stat-label">Open reports</div>
          <div class="stat-value" id="stat-open">—</div>
          <div class="small muted">Waiting for resolution</div>
        </div>
        <div class="stat-card kpi-card">
          <div class="stat-label">Resolved</div>
          <div class="stat-value" id="stat-resolved">—</div>
          <div class="small muted">Fixed by your municipality</div>
        </div>
        <div class="stat-card kpi-card">
          <div class="stat-label">Local Hero XP</div>
          <div class="stat-value" id="stat-xp">—</div>
          <div class="small muted" id="stat-xp-sub">This month</div>
        </div>
        <div class="stat-card kpi-card">
          <div class="stat-label">Monthly rank</div>
          <div class="stat-value" id="stat-rank">—</div>
          <div class="small muted" id="stat-rank-sub">Local Heroes leaderboard</div>
        </div>
      </section>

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

      <div class="chart-grid">
        <section class="card card-compact stack-sm">
          <div class="row-between">
            <h3 style="margin:0;">Your report status</h3>
            <span class="small muted">All time</span>
          </div>
          <div id="my-status-chart">
            <p class="small muted" style="margin:0;">Loading…</p>
          </div>
        </section>

        <section class="card card-compact stack-sm">
          <div class="row-between">
            <h3 style="margin:0;">Community pulse</h3>
            <span class="small muted" id="pulse-scope">Loading…</span>
          </div>
          <div id="community-pulse">
            <p class="small muted" style="margin:0;">Loading…</p>
          </div>
        </section>
      </div>

      <div class="chart-grid">
        <section class="card card-compact stack-sm">
          <div class="row-between">
            <h3 style="margin:0;">Reporting activity</h3>
            <span class="small muted">Last 6 months</span>
          </div>
          <div id="my-activity-chart">
            <p class="small muted" style="margin:0;">Loading…</p>
          </div>
        </section>

        <section class="card card-compact stack-sm">
          <div class="row-between">
            <h3 style="margin:0;">Top categories in your community</h3>
            <span class="small muted" id="community-cat-scope"></span>
          </div>
          <div id="community-category-chart">
            <p class="small muted" style="margin:0;">Loading…</p>
          </div>
        </section>
      </div>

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
  const statRank = document.getElementById('stat-rank');
  const statRankSub = document.getElementById('stat-rank-sub');
  const statusChartEl = document.getElementById('my-status-chart');
  const activityChartEl = document.getElementById('my-activity-chart');
  const pulseEl = document.getElementById('community-pulse');
  const pulseScopeEl = document.getElementById('pulse-scope');
  const communityCatEl = document.getElementById('community-category-chart');
  const communityCatScopeEl = document.getElementById('community-cat-scope');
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

      const counts = {};
      for (const r of myReports) counts[r.status] = (counts[r.status] || 0) + 1;
      const parts = Object.keys(counts).map((status) => ({
        label: STATUS_LABELS[status] || status,
        value: counts[status],
        color: STATUS_COLORS[status] || '#94a3ad',
      }));
      statusChartEl.innerHTML = renderStatusDonut(parts, myReports.length);
      activityChartEl.innerHTML = renderMonthlyActivity(myReports);
      renderMine();
    })
    .catch((err) => {
      listEl.innerHTML = `<div class="banner banner-error">${esc(errorMessage(err))}</div>`;
      statusChartEl.innerHTML = `<div class="banner banner-error">${esc(errorMessage(err))}</div>`;
      activityChartEl.innerHTML = '';
    });

  const xpPromise = api('/api/me/xp')
    .then((data) => {
      const xp = data.xp;
      statXp.textContent = String(xp.totalXp);
      statXpSub.textContent = `${xp.monthLabel} · +${xp.monthXp} this month`;
      statRank.textContent = xp.monthlyRank ? `#${xp.monthlyRank}` : '—';
      statRankSub.textContent = xp.monthlyRank ? `${xp.monthLabel} Local Heroes` : 'No ranked XP yet this month';
    })
    .catch(() => {
      statXp.textContent = '—';
      statXpSub.textContent = 'Ledger unavailable';
      statRank.textContent = '—';
      statRankSub.textContent = 'Ledger unavailable';
    });

  // Community reports (used for nearby list, map and community charts)
  const nearbyList = document.getElementById('nearby-list');
  const nearbyPromise = (async () => {
    const qs = new URLSearchParams({ status: 'all', limit: '50', offset: '0' });
    if (p?.municipalityId) qs.set('municipalityId', String(p.municipalityId));
    else qs.set('municipalityId', 'all');

    try {
      const data = await api(`/api/reports/explore?${qs.toString()}`);
      const items = data.items || [];
      const scopeLabel = p?.municipalityName || (data.municipalityId ? 'Selected municipality' : 'All Nepal');
      pulseScopeEl.textContent = `${data.total} reports · ${scopeLabel}`;
      communityCatScopeEl.textContent = scopeLabel;

      // Community pulse: open vs resolved vs other decided
      const allForStatus = items;
      let openCount = 0;
      let resolvedCount = 0;
      let otherCount = 0;
      const catCounts = {};
      for (const r of allForStatus) {
        if (OPEN_STATUSES.has(r.status)) openCount += 1;
        else if (r.status === 'resolved') resolvedCount += 1;
        else otherCount += 1;
        catCounts[r.category] = (catCounts[r.category] || 0) + 1;
      }
      const pulseTotal = allForStatus.length;
      const pct = (n) => (pulseTotal ? Math.round((n / pulseTotal) * 100) : 0);
      pulseEl.innerHTML = pulseTotal
        ? `
          <div class="split-bar" aria-label="Community report status split">
            <div class="split-seg" style="width:${pct(openCount)}%; background:#e08b1f;" title="Open: ${openCount}"></div>
            <div class="split-seg" style="width:${pct(resolvedCount)}%; background:#1f6e4a;" title="Resolved: ${resolvedCount}"></div>
            <div class="split-seg" style="width:${pct(otherCount)}%; background:#94a3ad;" title="Other: ${otherCount}"></div>
          </div>
          <div class="pulse-stats">
            <div class="pulse-stat">
              <span class="pulse-dot" style="background:#e08b1f;"></span>
              <span class="pulse-num">${openCount}</span>
              <span class="small muted">Open</span>
            </div>
            <div class="pulse-stat">
              <span class="pulse-dot" style="background:#1f6e4a;"></span>
              <span class="pulse-num">${resolvedCount}</span>
              <span class="small muted">Resolved</span>
            </div>
            <div class="pulse-stat">
              <span class="pulse-dot" style="background:#94a3ad;"></span>
              <span class="pulse-num">${otherCount}</span>
              <span class="small muted">Other</span>
            </div>
          </div>
          <p class="small muted" style="margin:0;">Based on the latest ${pulseTotal} visible report${pulseTotal === 1 ? '' : 's'} in ${esc(scopeLabel)}.</p>
        `
        : `<p class="small muted" style="margin:0;">No community reports here yet.</p>`;

      // Community top categories
      const topCats = Object.entries(catCounts)
        .sort((a, b) => b[1] - a[1])
        .slice(0, 5);
      const maxCat = topCats.length ? topCats[0][1] : 1;
      communityCatEl.innerHTML = topCats.length
        ? topCats
            .map(([key, count]) => {
              const meta = CATEGORY_META[key] || { icon: '📋', label: key };
              const width = Math.max(4, Math.round((count / maxCat) * 100));
              return `
                <div class="chart-row">
                  <div class="chart-row-head">
                    <span class="chart-row-label">${meta.icon} ${esc(meta.label)}</span>
                    <span class="chart-row-value">${count}</span>
                  </div>
                  <div class="chart-track">
                    <div class="chart-fill" style="width:${width}%; background:#1d578a;"></div>
                  </div>
                </div>
              `;
            })
            .join('')
        : `<p class="small muted" style="margin:0;">Category insights will appear as reports arrive.</p>`;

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
      pulseEl.innerHTML = `<p class="small muted" style="margin:0;">Community insights are unavailable right now.</p>`;
      communityCatEl.innerHTML = '';
    }
  })();

  await Promise.allSettled([minePromise, xpPromise, nearbyPromise]);
}
