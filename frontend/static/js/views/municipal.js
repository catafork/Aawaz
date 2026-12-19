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

export async function renderMunicipalView(root) {
  root.innerHTML = `<div class="card"><p class="muted">Loading municipal workspace…</p></div>`;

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
            <h1>Municipal desk</h1>
            <span class="badge badge-demo">Simulated municipal workflow</span>
          </div>
          <p class="page-subtitle" id="mun-subtitle">Triage civic reports, assign departments, and track resolution performance.</p>
        </div>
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
      </div>

      <div id="mun-overview-box" class="stack-md"></div>

      <section class="card stack-sm">
        <div class="row-between">
          <h2>Incident map</h2>
          <span class="small muted">Filtered reports with GPS or map coordinates</span>
        </div>
        <div id="mun-map" class="map-box"></div>
      </section>

      <section class="card stack-md">
        <div class="row-between">
          <h2>Incident triage queue</h2>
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
      document.getElementById('mun-subtitle').textContent = `${ov.municipality.name} (${ov.municipality.districtName}) · ${ov.municipality.wardCount} wards`;

      const wardOpts = ['<option value="">All wards</option>'];
      for (let w = 1; w <= ov.municipality.wardCount; w += 1) {
        wardOpts.push(`<option value="${selectedMunId * 1000 + w}">Ward ${w}</option>`);
      }
      wardSel.innerHTML = wardOpts.join('');

      deptSel.innerHTML =
        '<option value="">All departments</option>' +
        ov.byDepartment.map((d) => `<option value="${d.departmentId}">${esc(d.name)} (${d.open} open)</option>`).join('');

      const s = ov.stats;
      ovBox.innerHTML = `
        <div class="grid-4">
          <div class="stat-card">
            <div class="stat-label">Open queue</div>
            <div class="stat-value">${s.pending}</div>
            <div class="small muted">${s.highPriority} high/critical</div>
          </div>
          <div class="stat-card">
            <div class="stat-label">Resolved</div>
            <div class="stat-value">${s.resolved}</div>
            <div class="small muted">${s.resolutionRate != null ? `${s.resolutionRate}% resolution rate` : 'No decided reports yet'}</div>
          </div>
          <div class="stat-card">
            <div class="stat-label">Avg resolution time</div>
            <div class="stat-value">${esc(formatHours(s.avgResolutionHours))}</div>
            <div class="small muted">${s.total} total reports</div>
          </div>
          <div class="stat-card">
            <div class="stat-label">AI & Demo</div>
            <div class="stat-value">${s.aiPending}</div>
            <div class="small muted">AI pending · ${s.demoCount} demo reports</div>
          </div>
        </div>

        <div class="grid-2">
          <div class="card card-compact stack-sm">
            <h3>Open by department</h3>
            ${ov.byDepartment
              .map(
                (d) => `
              <div class="row-between small">
                <span>${esc(d.name)}</span>
                <strong>${d.open} open <span class="muted">(${d.total} total)</span></strong>
              </div>
            `,
              )
              .join('')}
          </div>
          <div class="card card-compact stack-sm">
            <h3>Top wards</h3>
            ${
              ov.byWard.length
                ? ov.byWard
                    .slice(0, 6)
                    .map(
                      (w) => `
                    <div class="row-between small">
                      <span>Ward ${w.wardNumber}</span>
                      <strong>${w.open} open · ${w.resolved} resolved</strong>
                    </div>
                  `,
                    )
                    .join('')
                : '<p class="small muted">No ward reports yet.</p>'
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
