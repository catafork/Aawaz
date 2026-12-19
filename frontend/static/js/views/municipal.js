import { api, errorMessage } from '../api.js';
import { createReportsMap } from '../components/mapPicker.js';
import {
  CATEGORY_META,
  CATEGORY_ORDER,
  SEVERITIES_LIST,
  STATUSES_LIST,
  esc,
  formatHours,
  timeAgo,
  STATUS_LABELS,
  SEVERITY_LABELS,
} from './municipalHelpers.js';

const STATUS_COLORS = {
  submitted: '#1d578a',
  under_review: '#e08b1f',
  in_progress: '#6d4fc2',
  resolved: '#1f6e4a',
  rejected: '#94a3ad',
  duplicate: '#c4b69e',
};

const SEVERITY_COLORS = {
  critical: '#c8372d',
  high: '#d9531e',
  medium: '#e08b1f',
  low: '#1f6e4a',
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

function barRow({ label, value, max, color, meta, sub }) {
  const pct = max > 0 ? Math.max(2, Math.round((value / max) * 100)) : 0;
  return `
    <div class="chart-row">
      <div class="chart-row-head">
        <span class="chart-row-label">${label}</span>
        <span class="chart-row-value">${meta ?? value}${sub ? ` <span class="muted">${sub}</span>` : ''}</span>
      </div>
      <div class="chart-track">
        <div class="chart-fill" style="width:${pct}%; background:${color};"></div>
      </div>
    </div>
  `;
}

export async function renderMunicipalView(root) {
  root.innerHTML = `<div class="card"><p class="muted">Loading municipal dashboard…</p></div>`;

  let context;
  try {
    context = await api('/api/municipal/context');
  } catch (err) {
    root.innerHTML = `<div class="banner banner-error">${esc(errorMessage(err))}</div>`;
    return;
  }

  let selectedMunId = context.defaultMunicipalityId;
  let filterStatus = 'open';
  let filterCategory = 'all';
  let filterSeverity = 'all';
  let filterWard = '';
  let filterDept = '';
  let sort = 'priority';
  let q = '';
  let munMap = null;

  root.innerHTML = `
    <div class="stack-lg">
      <div class="page-header">
        <div>
          <div class="row-wrap">
            <span class="hero-eyebrow">Municipal Control Panel</span>
          </div>
          <h1>Municipal dashboard</h1>
          <p class="page-subtitle" id="mun-subtitle">Triage civic reports, assign departments, and track resolution performance.</p>
        </div>
        <div class="row-wrap" style="align-items:flex-end;">
          ${
            context.municipalities.length > 1
              ? `<div class="field" style="min-width:240px;">
                   <label for="mun-select">Municipality</label>
                   <select id="mun-select" class="select">
                     ${context.municipalities
                       .map(
                         (m) =>
                           `<option value="${m.id}" ${m.id === selectedMunId ? 'selected' : ''}>${esc(m.name)} (${m.reportCount} reports)</option>`,
                       )
                       .join('')}
                   </select>
                 </div>`
              : ''
          }
          <button type="button" id="mun-refresh" class="btn btn-outline">Refresh</button>
        </div>
      </div>

      <div id="mun-overview-box" class="stack-md">
        <div class="grid-4">
          ${Array.from({ length: 4 })
            .map(() => '<div class="stat-card"><div class="skeleton-line" style="width:55%"></div><div class="skeleton-line lg" style="width:35%; margin-top:10px;"></div></div>')
            .join('')}
        </div>
      </div>

      <section class="card stack-sm">
        <div class="row-between">
          <div>
            <h2 style="margin:0;">Incident map</h2>
            <p class="small muted" style="margin:2px 0 0;">Filtered reports with GPS or map coordinates</p>
          </div>
          <span class="small muted" id="mun-map-count"></span>
        </div>
        <div id="mun-map" class="map-box"></div>
      </section>

      <section class="card stack-md">
        <div class="row-between">
          <div>
            <h2 style="margin:0;">Incident triage queue</h2>
            <p class="small muted" style="margin:2px 0 0;">Open a report to update status, assign a department, or add a resolution note.</p>
          </div>
          <span id="mun-total" class="small muted"></span>
        </div>

        <form id="mun-filters" class="grid-4">
          <div class="field">
            <label for="mf-status">Status</label>
            <select id="mf-status" class="select">
              <option value="open" selected>Open (active)</option>
              <option value="all">All statuses</option>
              ${STATUSES_LIST.map((s) => `<option value="${s}">${esc(STATUS_LABELS[s])}</option>`).join('')}
            </select>
          </div>
          <div class="field">
            <label for="mf-cat">Category</label>
            <select id="mf-cat" class="select">
              <option value="all">All categories</option>
              ${CATEGORY_ORDER.map((k) => `<option value="${k}">${esc(CATEGORY_META[k].label)}</option>`).join('')}
            </select>
          </div>
          <div class="field">
            <label for="mf-sev">Severity</label>
            <select id="mf-sev" class="select">
              <option value="all">All severities</option>
              ${SEVERITIES_LIST.map((s) => `<option value="${s}">${esc(SEVERITY_LABELS[s])}</option>`).join('')}
            </select>
          </div>
          <div class="field">
            <label for="mf-sort">Sort by</label>
            <select id="mf-sort" class="select">
              <option value="priority" selected>Highest priority</option>
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
            </select>
          </div>
          <div class="field">
            <label for="mf-ward">Ward</label>
            <select id="mf-ward" class="select"><option value="">All wards</option></select>
          </div>
          <div class="field">
            <label for="mf-dept">Department</label>
            <select id="mf-dept" class="select"><option value="">All departments</option></select>
          </div>
          <div class="field" style="grid-column: span 2;">
            <label for="mf-q">Search ID or text</label>
            <div class="row-wrap" style="flex-wrap:nowrap;">
              <input id="mf-q" class="input" placeholder="Search AW-XXXXXX or keywords…" />
              <button type="submit" class="btn btn-ink">Apply</button>
            </div>
          </div>
        </form>

        <div id="mun-table" class="table-wrap"></div>
      </section>
    </div>
  `;

  const ovBox = document.getElementById('mun-overview-box');
  const tableBox = document.getElementById('mun-table');
  const totalEl = document.getElementById('mun-total');
  const wardSel = document.getElementById('mf-ward');
  const deptSel = document.getElementById('mf-dept');

  async function loadOverview() {
    if (!selectedMunId) return;
    try {
      const ov = await api(`/api/municipal/overview?municipalityId=${selectedMunId}`);
      document.getElementById('mun-subtitle').textContent =
        `${ov.municipality.name} (${ov.municipality.districtName}) · ${ov.municipality.wardCount} wards · live incident overview`;

      const wardOpts = ['<option value="">All wards</option>'];
      for (let w = 1; w <= ov.municipality.wardCount; w += 1) {
        wardOpts.push(`<option value="${selectedMunId * 1000 + w}">Ward ${w}</option>`);
      }
      const currentWard = filterWard;
      wardSel.innerHTML = wardOpts.join('');
      if (currentWard) wardSel.value = currentWard;

      const currentDept = filterDept;
      deptSel.innerHTML =
        '<option value="">All departments</option>' +
        ov.byDepartment.map((d) => `<option value="${d.departmentId}">${esc(d.name)} (${d.open} open)</option>`).join('');
      if (currentDept) deptSel.value = currentDept;

      const s = ov.stats;
      const totalReports = s.total || 0;
      const statusParts = ov.byStatus.map((row) => ({
        label: STATUS_LABELS[row.status] || row.status,
        value: row.count,
        color: STATUS_COLORS[row.status] || '#94a3ad',
      }));
      const statusTotal = statusParts.reduce((sum, p) => sum + p.value, 0) || 1;
      const categoryRows = ov.byCategory
        .filter((c) => c.count > 0)
        .sort((a, b) => b.count - a.count || b.open - a.open);
      const maxCategory = categoryRows.length ? Math.max(...categoryRows.map((c) => c.count)) : 0;
      const maxDept = ov.byDepartment.length ? Math.max(1, ...ov.byDepartment.map((d) => d.total)) : 1;
      const maxSeverity = Math.max(1, ...ov.bySeverity.map((row) => row.count));
      const topWards = ov.byWard.slice(0, 8);

      ovBox.innerHTML = `
        <div class="grid-4">
          <div class="stat-card kpi-card">
            <div class="stat-label">Open queue</div>
            <div class="stat-value">${s.pending}</div>
            <div class="small muted">${s.highPriority} high or critical priority</div>
          </div>
          <div class="stat-card kpi-card">
            <div class="stat-label">Resolved</div>
            <div class="stat-value">${s.resolved}</div>
            <div class="small muted">${s.resolutionRate != null ? `${s.resolutionRate}% resolution rate` : 'No decided reports yet'}</div>
          </div>
          <div class="stat-card kpi-card">
            <div class="stat-label">Avg resolution time</div>
            <div class="stat-value">${esc(formatHours(s.avgResolutionHours))}</div>
            <div class="small muted">Across ${s.resolved} resolved report${s.resolved === 1 ? '' : 's'}</div>
          </div>
          <div class="stat-card kpi-card">
            <div class="stat-label">High priority open</div>
            <div class="stat-value">${s.highPriority}</div>
            <div class="small muted">${s.rejected} rejected · ${s.duplicate} duplicate · ${s.aiPending} awaiting AI</div>
          </div>
        </div>

        <div class="chart-grid">
          <div class="card card-compact stack-sm">
            <div class="row-between">
              <h3 style="margin:0;">Status overview</h3>
              <span class="small muted">${totalReports} total reports</span>
            </div>
            <div class="donut-wrap">
              <div class="donut" style="background:${donutGradient(statusParts)};">
                <div class="donut-hole">
                  <span class="donut-value">${totalReports}</span>
                  <span class="donut-label">total</span>
                </div>
              </div>
              <div class="donut-legend">
                ${statusParts
                  .map(
                    (p) => `
                  <div class="legend-row">
                    <span class="legend-dot" style="background:${p.color};"></span>
                    <span class="legend-name">${esc(p.label)}</span>
                    <span class="legend-value">${p.value} <span class="muted">(${Math.round((p.value / statusTotal) * 100)}%)</span></span>
                  </div>
                `,
                  )
                  .join('')}
              </div>
            </div>
          </div>

          <div class="card card-compact stack-sm">
            <div class="row-between">
              <h3 style="margin:0;">Reports by category</h3>
              <span class="small muted">Total / open</span>
            </div>
            ${
              categoryRows.length
                ? categoryRows
                    .map((c) =>
                      barRow({
                        label: `${CATEGORY_META[c.category]?.icon || '📋'} ${esc(c.label)}`,
                        value: c.count,
                        max: maxCategory,
                        color: '#1d578a',
                        meta: `${c.count}`,
                        sub: `· ${c.open} open`,
                      }),
                    )
                    .join('')
                : '<p class="small muted">No reports logged yet.</p>'
            }
          </div>
        </div>

        <div class="chart-grid">
          <div class="card card-compact stack-sm">
            <div class="row-between">
              <h3 style="margin:0;">Department workload</h3>
              <span class="small muted">Open vs total</span>
            </div>
            ${ov.byDepartment
              .map((d) =>
                barRow({
                  label: esc(d.name),
                  value: d.total,
                  max: maxDept,
                  color: d.open > 0 ? '#e08b1f' : '#94a3ad',
                  meta: `${d.open} open`,
                  sub: `· ${d.total} total`,
                }),
              )
              .join('')}
          </div>

          <div class="card card-compact stack-sm">
            <div class="row-between">
              <h3 style="margin:0;">Severity mix</h3>
              <span class="small muted">Total / open</span>
            </div>
            ${ov.bySeverity
              .slice()
              .reverse()
              .map((row) =>
                barRow({
                  label: esc(SEVERITY_LABELS[row.severity] || row.severity),
                  value: row.count,
                  max: maxSeverity,
                  color: SEVERITY_COLORS[row.severity] || '#94a3ad',
                  meta: `${row.count}`,
                  sub: `· ${row.open} open`,
                }),
              )
              .join('')}
          </div>
        </div>

        <div class="chart-grid">
          <div class="card card-compact stack-sm">
            <div class="row-between">
              <h3 style="margin:0;">Ward performance</h3>
              <span class="small muted">Top ${topWards.length || 0} wards</span>
            </div>
            ${
              topWards.length
                ? `<div class="table-wrap">
                     <table class="data-table compact-table">
                       <thead>
                         <tr><th>Ward</th><th>Total</th><th>Open</th><th>Resolved</th><th style="width:32%;">Progress</th></tr>
                       </thead>
                       <tbody>
                         ${topWards
                           .map((w) => {
                             const pct = w.total > 0 ? Math.round((w.resolved / w.total) * 100) : 0;
                             return `
                               <tr>
                                 <td><strong>Ward ${w.wardNumber}</strong></td>
                                 <td>${w.total}</td>
                                 <td>${w.open}</td>
                                 <td>${w.resolved}</td>
                                 <td>
                                   <div class="chart-track" title="${pct}% resolved">
                                     <div class="chart-fill" style="width:${Math.max(2, pct)}%; background:#1f6e4a;"></div>
                                   </div>
                                 </td>
                               </tr>
                             `;
                           })
                           .join('')}
                       </tbody>
                     </table>
                   </div>`
                : '<p class="small muted">No ward reports yet.</p>'
            }
          </div>

          <div class="card card-compact stack-sm">
            <div class="row-between">
              <h3 style="margin:0;">Recent reports</h3>
              <span class="small muted">Latest activity</span>
            </div>
            ${
              ov.recent.length
                ? `<div class="activity-list">
                     ${ov.recent
                       .map(
                         (r) => `
                       <a class="activity-item" href="/reports/${esc(r.id)}">
                         <span class="activity-dot sev-${esc(r.severity)}"></span>
                         <span class="activity-body">
                           <span class="activity-title">${esc(r.summary || r.categoryLabel)}</span>
                           <span class="activity-meta">${esc(r.id)} · Ward ${r.wardNumber} · ${esc(timeAgo(r.createdAt))}</span>
                         </span>
                         <span class="badge badge-${esc(r.status)}">${esc(STATUS_LABELS[r.status] || r.status)}</span>
                       </a>
                     `,
                       )
                       .join('')}
                   </div>`
                : '<p class="small muted">No reports logged yet.</p>'
            }
          </div>
        </div>
      `;
    } catch (err) {
      ovBox.innerHTML = `<div class="banner banner-error">${esc(errorMessage(err))}</div>`;
    }
  }

  async function loadQueue() {
    if (!selectedMunId) return;
    tableBox.innerHTML = `<p class="muted small">Loading queue…</p>`;
    const qs = new URLSearchParams({
      municipalityId: String(selectedMunId),
      status: filterStatus,
      category: filterCategory,
      severity: filterSeverity,
      sort,
      limit: '50',
    });
    if (filterWard) qs.set('wardId', filterWard);
    if (filterDept) qs.set('departmentId', filterDept);
    if (q) qs.set('q', q);

    try {
      const data = await api(`/api/municipal/reports?${qs.toString()}`);
      totalEl.textContent = `${data.total} matching report${data.total === 1 ? '' : 's'}`;
      const mapCountEl = document.getElementById('mun-map-count');
      if (mapCountEl) mapCountEl.textContent = `${data.items.filter((r) => r.lat != null && r.lng != null).length} mapped`;
      if (munMap) {
        munMap.remove();
        munMap = null;
      }
      munMap = createReportsMap('mun-map', data.items, { esc });
      if (!data.items.length) {
        tableBox.innerHTML = `<p class="muted small">No reports match these filters.</p>`;
        return;
      }
      tableBox.innerHTML = `
        <table class="data-table">
          <thead>
            <tr>
              <th>ID</th>
              <th>Summary</th>
              <th>Ward</th>
              <th>Department</th>
              <th>Severity</th>
              <th>Status</th>
              <th>Reported</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            ${data.items
              .map(
                (r) => `
              <tr>
                <td><a class="report-id" style="text-decoration:underline;" href="/reports/${esc(r.id)}">${esc(r.id)}</a></td>
                <td>
                  <a href="/reports/${esc(r.id)}" style="font-weight:600;">${esc(r.summary || r.description.slice(0, 90))}</a>
                  <div class="small muted">${esc(r.categoryLabel)} · ${r.verificationCount} verif.</div>
                </td>
                <td>Ward ${r.wardNumber}</td>
                <td class="small">${esc(r.departmentName || '—')}</td>
                <td><span class="badge sev-${esc(r.severity)}">${esc(SEVERITY_LABELS[r.severity])} (${r.priorityScore})</span></td>
                <td><span class="badge badge-${esc(r.status)}">${esc(STATUS_LABELS[r.status])}</span></td>
                <td class="small muted">${esc(timeAgo(r.createdAt))}</td>
                <td><a class="btn btn-sm btn-outline" href="/reports/${esc(r.id)}">Open</a></td>
              </tr>
            `,
              )
              .join('')}
          </tbody>
        </table>
      `;
    } catch (err) {
      tableBox.innerHTML = `<div class="banner banner-error">${esc(errorMessage(err))}</div>`;
    }
  }

  const munSel = document.getElementById('mun-select');
  if (munSel) {
    munSel.addEventListener('change', () => {
      selectedMunId = Number(munSel.value);
      filterWard = '';
      filterDept = '';
      loadOverview();
      loadQueue();
    });
  }

  const refreshBtn = document.getElementById('mun-refresh');
  if (refreshBtn) {
    refreshBtn.addEventListener('click', () => {
      loadOverview();
      loadQueue();
    });
  }

  const syncFiltersFromDom = () => {
    filterStatus = document.getElementById('mf-status').value;
    filterCategory = document.getElementById('mf-cat').value;
    filterSeverity = document.getElementById('mf-sev').value;
    sort = document.getElementById('mf-sort').value;
    filterWard = wardSel.value;
    filterDept = deptSel.value;
    q = document.getElementById('mf-q').value.trim();
  };

  document.getElementById('mun-filters').addEventListener('submit', (e) => {
    e.preventDefault();
    syncFiltersFromDom();
    loadQueue();
  });

  ['mf-status', 'mf-cat', 'mf-sev', 'mf-sort', 'mf-ward', 'mf-dept'].forEach((id) => {
    document.getElementById(id).addEventListener('change', () => {
      syncFiltersFromDom();
      loadQueue();
    });
  });

  await loadOverview();
  await loadQueue();
}
