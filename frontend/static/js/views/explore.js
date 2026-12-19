import { api, errorMessage } from '../api.js';
import { createReportsMap } from '../components/mapPicker.js';
import { renderReportCard } from '../components/reportCard.js';
import { CATEGORY_META, CATEGORY_ORDER, esc } from '../constants.js';
import { getLocationBundleCached } from '../offline.js';
import { state } from '../state.js';

export async function renderExploreView(root) {
  let municipalityId = state.profile?.municipalityId ? String(state.profile.municipalityId) : 'all';
  let category = 'all';
  let status = 'all';
  let q = '';
  let viewMode = 'list';
  let offset = 0;
  let items = [];
  let total = 0;
  let mapInstance = null;

  root.innerHTML = `
    <div class="stack-lg">
      <div class="page-header">
        <div>
          <h1>Explore community reports</h1>
          <p class="page-subtitle">Browse active and resolved reports, verify issues in your neighbourhood, or inspect them on the map.</p>
        </div>
        <div class="segmented" id="explore-mode">
          <button type="button" data-mode="list" class="active">List</button>
          <button type="button" data-mode="map">Map</button>
        </div>
      </div>

      <form id="explore-filters" class="card card-compact grid-4">
        <div class="field">
          <label for="ex-mun">Municipality</label>
          <select id="ex-mun" class="select"><option value="all">All Nepal</option></select>
        </div>
        <div class="field">
          <label for="ex-cat">Category</label>
          <select id="ex-cat" class="select">
            <option value="all">All categories</option>
            ${CATEGORY_ORDER.map((k) => `<option value="${k}">${esc(CATEGORY_META[k].label)}</option>`).join('')}
          </select>
        </div>
        <div class="field">
          <label for="ex-status">Status</label>
          <select id="ex-status" class="select">
            <option value="all">All active & resolved</option>
            <option value="open">Open only</option>
            <option value="resolved">Resolved only</option>
          </select>
        </div>
        <div class="field">
          <label for="ex-q">Search</label>
          <div class="row-wrap" style="flex-wrap:nowrap;">
            <input id="ex-q" class="input" placeholder="ID or keyword…" />
            <button type="submit" class="btn btn-ink">Go</button>
          </div>
        </div>
      </form>

      <div class="row-between">
        <span id="ex-count" class="small muted">Loading…</span>
      </div>

      <div id="ex-content" class="stack-sm"></div>
      <div id="ex-more-wrap" style="display:none; text-align:center;">
        <button type="button" id="ex-more-btn" class="btn btn-outline">Load more</button>
      </div>
    </div>
  `;

  const munEl = document.getElementById('ex-mun');
  const catEl = document.getElementById('ex-cat');
  const statusEl = document.getElementById('ex-status');
  const qEl = document.getElementById('ex-q');
  const countEl = document.getElementById('ex-count');
  const contentEl = document.getElementById('ex-content');
  const moreWrap = document.getElementById('ex-more-wrap');
  const moreBtn = document.getElementById('ex-more-btn');

  try {
    const bundle = await getLocationBundleCached();
    munEl.innerHTML =
      '<option value="all">All Nepal</option>' +
      bundle.municipalities
        .slice()
        .sort((a, b) => a.name.localeCompare(b.name))
        .map((m) => `<option value="${m.id}">${esc(m.name)}</option>`)
        .join('');
    munEl.value = municipalityId;
  } catch {
    /* keep All Nepal fallback */
  }

  function renderResults() {
    if (mapInstance) {
      mapInstance.remove();
      mapInstance = null;
    }
    countEl.textContent = `Showing ${items.length} of ${total} report${total === 1 ? '' : 's'}`;
    moreWrap.style.display = items.length < total && viewMode === 'list' ? 'block' : 'none';

    if (viewMode === 'map') {
      contentEl.innerHTML = `<div id="explore-map" class="map-box map-box-lg"></div>`;
      mapInstance = createReportsMap('explore-map', items, { esc });
      return;
    }

    if (!items.length) {
      contentEl.innerHTML = `<div class="card"><p class="muted">No reports match your current filters.</p></div>`;
    } else {
      contentEl.innerHTML = items.map(renderReportCard).join('');
    }
  }

  async function fetchReports(append = false) {
    if (!append) {
      offset = 0;
      contentEl.innerHTML = `<div class="card"><p class="muted">Loading reports…</p></div>`;
    }
    const qs = new URLSearchParams({
      municipalityId,
      category,
      status,
      limit: viewMode === 'map' ? '50' : '20',
      offset: String(offset),
    });
    if (q) qs.set('q', q);

    try {
      const data = await api(`/api/reports/explore?${qs.toString()}`);
      total = data.total;
      items = append ? [...items, ...data.items] : data.items;
      renderResults();
    } catch (err) {
      contentEl.innerHTML = `<div class="banner banner-error">${esc(errorMessage(err))}</div>`;
    }
  }

  document.getElementById('explore-mode').addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-mode]');
    if (!btn) return;
    viewMode = btn.dataset.mode;
    document.querySelectorAll('#explore-mode button').forEach((b) => b.classList.toggle('active', b === btn));
    renderResults();
  });

  document.getElementById('explore-filters').addEventListener('submit', (e) => {
    e.preventDefault();
    municipalityId = munEl.value;
    category = catEl.value;
    status = statusEl.value;
    q = qEl.value.trim();
    fetchReports(false);
  });

  [munEl, catEl, statusEl].forEach((sel) => {
    sel.addEventListener('change', () => {
      municipalityId = munEl.value;
      category = catEl.value;
      status = statusEl.value;
      fetchReports(false);
    });
  });

  moreBtn.addEventListener('click', () => {
    offset += 20;
    fetchReports(true);
  });

  fetchReports(false);
}
