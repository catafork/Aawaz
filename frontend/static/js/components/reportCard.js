import { apiUrl } from '../api.js';
import { SEVERITY_LABELS, STATUS_LABELS, esc, timeAgo } from '../constants.js';

export function renderReportCard(r) {
  const title = r.summary || r.description;
  const thumb = r.imageUrl
    ? `<img class="report-thumb" src="${esc(apiUrl(r.imageUrl))}" alt="Report photo" loading="lazy" />`
    : '';
  return `
    <a class="report-card" href="/reports/${esc(r.id)}">
      <div class="report-card-top">
        <div class="row-wrap">
          <span class="report-id">${esc(r.id)}</span>
          <span class="badge badge-${esc(r.status)}">${esc(STATUS_LABELS[r.status] || r.status)}</span>
          <span class="badge sev-${esc(r.severity)}">${esc(SEVERITY_LABELS[r.severity] || r.severity)} (${r.priorityScore})</span>
          ${r.isDemo ? `<span class="badge badge-demo">Demo</span>` : ''}
        </div>
        <span class="small muted">${esc(timeAgo(r.createdAt))}</span>
      </div>

      <div class="report-card-body">
        ${thumb}
        <div class="stack-sm" style="gap:6px; min-width:0; flex:1;">
          <div style="font-weight:600; color:var(--ink);">${esc(title)}</div>
          <div class="report-meta">
            <span>${esc(r.categoryLabel)}</span>
            <span>Ward ${r.wardNumber}, ${esc(r.municipalityName)}</span>
            ${r.departmentName ? `<span>Dept: ${esc(r.departmentName)}</span>` : ''}
            <span>${r.verificationCount} verification${r.verificationCount === 1 ? '' : 's'}</span>
          </div>
        </div>
      </div>
    </a>
  `;
}
