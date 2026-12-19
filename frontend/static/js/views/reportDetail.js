import { api, apiUrl, errorMessage } from '../api.js';
import { createLocationPickerMap } from '../components/mapPicker.js';
import {
  OPEN_STATUSES,
  SEVERITY_LABELS,
  STATUS_HELP,
  STATUS_LABELS,
  STATUS_TRANSITIONS,
  TRANSITION_LABELS,
  VERIFICATION_LABELS,
  esc,
  formatDateTime,
  timeAgo,
} from '../constants.js';
import { showToast, state } from '../state.js';

export async function renderReportDetailView(root, reportId) {
  root.innerHTML = `<div class="card"><p class="muted">Loading report ${esc(reportId)}…</p></div>`;

  let report;
  let departments = [];
  try {
    const res = await api(`/api/reports/${encodeURIComponent(reportId)}`);
    report = res.report;
    if (report.canModerate) {
      const ov = await api(`/api/municipal/overview?municipalityId=${report.location.municipalityId}`).catch(() => null);
      departments = ov?.byDepartment || [];
    }
  } catch (err) {
    root.innerHTML = `
      <div class="stack-md">
        <div class="banner banner-error">${esc(errorMessage(err))}</div>
        <div><a class="btn btn-outline" href="/">Back to My Reports</a></div>
      </div>
    `;
    return;
  }

  const isOpen = OPEN_STATUSES.includes(report.status);
  const canVerify = !report.isOwner && !report.verifications.myAction && state.profile;
  const availableVerifyActions = [];
  if (isOpen) availableVerifyActions.push({ value: 'confirm', label: 'Confirm issue is still there (+10 XP when validated)' });
  if (report.status === 'resolved') availableVerifyActions.push({ value: 'resolved', label: 'Confirm fix is complete (+10 XP)' });
  if (report.status === 'resolved' || report.status === 'in_progress') availableVerifyActions.push({ value: 'disputed', label: 'Dispute — issue is not fixed' });
  if (isOpen) availableVerifyActions.push({ value: 'duplicate', label: 'Flag as duplicate of another report' });

  const nextTransitions = STATUS_TRANSITIONS[report.status] || [];

  root.innerHTML = `
    <div class="stack-lg">
      <div class="page-header">
        <div class="stack-sm" style="gap:6px;">
          <div class="row-wrap">
            <span class="report-id">${esc(report.id)}</span>
            <span class="badge badge-${esc(report.status)}">${esc(STATUS_LABELS[report.status] || report.status)}</span>
            <span class="badge sev-${esc(report.severity)}">${esc(SEVERITY_LABELS[report.severity])} · Priority ${report.priorityScore}</span>
          </div>
          <h1>${esc(report.summary || report.categoryLabel)}</h1>
          <p class="small muted">
            Reported by ${esc(report.citizen.displayName || 'Citizen')} · Ward ${report.location.wardNumber}, ${esc(report.location.municipalityName)}, ${esc(report.location.districtName)} · ${esc(formatDateTime(report.createdAt))}
          </p>
        </div>
        <a class="btn btn-outline" href="/explore">All reports</a>
      </div>

      ${
        report.status === 'resolved' && report.resolutionNote
          ? `<div class="banner banner-ok">
               <strong>Resolution note:</strong> ${esc(report.resolutionNote)}
               ${report.resolvedAt ? `<div class="small" style="margin-top:4px;">Resolved on ${esc(formatDateTime(report.resolvedAt))}</div>` : ''}
             </div>`
          : `<div class="banner small">${esc(STATUS_HELP[report.status] || '')}</div>`
      }

      <div class="detail-layout">
        <div class="stack-md">
          <section class="card stack-sm">
            <h3>Citizen description (${report.language === 'ne' ? 'Nepali' : 'English'})</h3>
            <p class="${report.language === 'ne' ? 'ne-text' : ''}" style="white-space:pre-wrap;">${esc(report.description)}</p>
            ${
              report.translatedDescription
                ? `<div class="banner" style="margin-top:8px;">
                     <strong class="small">English translation:</strong>
                     <p class="small" style="margin-top:4px;">${esc(report.translatedDescription)}</p>
                   </div>`
                : report.language === 'ne'
                  ? `<p class="small muted">English translation status: ${esc(report.translationStatus)}</p>`
                  : ''
            }
          </section>

          ${
            report.images.length
              ? `<section class="card stack-sm">
                   <h3>Submitted photos (${report.images.length})</h3>
                   <div class="photo-grid">
                     ${report.images
                       .map(
                         (img) => `
                       <div class="photo-tile" style="cursor:zoom-in;">
                         <img src="${esc(apiUrl(img.url))}" alt="Incident photo" class="zoomable-img" />
                       </div>
                     `,
                       )
                       .join('')}
                   </div>
                 </section>`
              : ''
          }

          <section class="card stack-sm">
            <div class="row-between">
              <h3>AI triage & routing</h3>
              <span class="badge badge-demo">Engine: ${esc(report.ai.engine || 'rules')}${report.ai.model ? ` (${esc(report.ai.model)})` : ''}</span>
            </div>
            <div class="grid-2 small">
              <div><strong>Category:</strong> ${esc(report.categoryLabel)}</div>
              <div><strong>Assigned dept:</strong> ${esc(report.department?.name || 'Pending assignment')}</div>
            </div>
            ${report.ai.reasoning ? `<p class="small soft">${esc(report.ai.reasoning)}</p>` : ''}
            ${
              report.ai.entities?.hazards?.length
                ? `<div class="row-wrap small"><strong>Signals:</strong> ${report.ai.entities.hazards.map((h) => `<span class="badge badge-demo">${esc(h)}</span>`).join('')}</div>`
                : ''
            }
            ${
              report.ai.imageFindings?.length
                ? `<div class="small"><strong>Photo observations:</strong> ${esc(report.ai.imageFindings.join('; '))}</div>`
                : ''
            }
          </section>

          ${
            report.duplicates.length
              ? `<section class="card stack-sm">
                   <h3>Potential duplicate incidents (${report.duplicates.length})</h3>
                   <div class="stack-sm">
                     ${report.duplicates
                       .map(
                         (d) => `
                       <div class="card card-compact stack-sm" style="background:var(--bg-paper);">
                         <div class="row-between">
                           <a class="report-id" style="text-decoration:underline;" href="/reports/${esc(d.reportId)}">${esc(d.reportId)}</a>
                           <span class="badge badge-${esc(d.status === 'confirmed' ? 'duplicate' : 'under_review')}">${esc(d.status)} · ${Math.round(d.score * 100)}% match</span>
                         </div>
                         ${d.summary ? `<p class="small">${esc(d.summary)}</p>` : ''}
                         <p class="small muted">${esc(d.reasons.join(' · '))}</p>
                         ${
                           report.canModerate && d.status === 'suggested'
                             ? `<div class="row-wrap">
                                  <button type="button" class="btn btn-sm btn-primary dup-review-btn" data-dup-id="${d.id}" data-action="confirm">Confirm duplicate</button>
                                  <button type="button" class="btn btn-sm btn-outline dup-review-btn" data-dup-id="${d.id}" data-action="dismiss">Dismiss</button>
                                </div>`
                             : ''
                         }
                       </div>
                     `,
                       )
                       .join('')}
                   </div>
                 </section>`
              : ''
          }

          <section class="card stack-md">
            <div class="row-between">
              <h3>Community verifications (${report.verifications.total})</h3>
              <div class="row-wrap small">
                <span class="badge badge-submitted">Still there: ${report.verifications.counts.confirm}</span>
                <span class="badge badge-resolved">Fixed: ${report.verifications.counts.resolved}</span>
                <span class="badge sev-high">Disputed: ${report.verifications.counts.disputed}</span>
              </div>
            </div>

            ${
              !state.user
                ? `<div class="banner banner-warn small row-between" style="flex-wrap:wrap; gap:10px;">
                     <span>Sign in to verify this report, add evidence, or report your own issue.</span>
                     <a class="btn btn-sm btn-primary" href="/login?next=${encodeURIComponent(`/reports/${report.id}`)}">Sign in</a>
                   </div>`
                : report.isOwner
                ? `<p class="small muted">You submitted this report, so community verification is reserved for other citizens.</p>`
                : report.verifications.myAction
                  ? `<div class="banner banner-ok small">You recorded a verification: <strong>${esc(VERIFICATION_LABELS[report.verifications.myAction] || report.verifications.myAction)}</strong>.</div>`
                  : canVerify && availableVerifyActions.length
                    ? `<form id="verify-form" class="stack-sm" style="padding:12px; background:var(--bg-paper); border-radius:var(--radius-sm); border:1px solid var(--border);">
                         <div class="field">
                           <label for="v-action">Add your verification</label>
                           <select id="v-action" class="select" required>
                             ${availableVerifyActions.map((a) => `<option value="${a.value}">${esc(a.label)}</option>`).join('')}
                           </select>
                         </div>
                         <div class="field" id="v-dup-wrap" style="display:none;">
                           <label for="v-dup-id">Existing report ID this duplicates</label>
                           <input id="v-dup-id" class="input" placeholder="e.g. AW-7K3M9Q" maxlength="24" />
                         </div>
                         <div class="field">
                           <label for="v-note">Note (optional)</label>
                           <input id="v-note" class="input" maxlength="500" placeholder="Share what you observed on site…" />
                         </div>
                         <div class="field">
                           <label for="v-evidence">Evidence photo (optional)</label>
                           <input id="v-evidence" type="file" accept="image/jpeg,image/png,image/webp" class="input" />
                         </div>
                         <div>
                           <button type="submit" id="v-submit" class="btn btn-ink btn-sm">Submit verification</button>
                         </div>
                       </form>`
                    : `<p class="small muted">No community verification actions apply in the current status.</p>`
            }

            ${
              report.verifications.items.length
                ? `<div class="stack-sm">
                     ${report.verifications.items
                       .map(
                         (v) => `
                       <div style="border-top:1px solid var(--border); padding-top:10px;">
                         <div class="row-between small">
                           <strong>${esc(v.displayName || 'Citizen')} · ${esc(VERIFICATION_LABELS[v.action] || v.action)}</strong>
                           <span class="muted">${esc(timeAgo(v.createdAt))}</span>
                         </div>
                         ${v.note ? `<p class="small soft" style="margin-top:3px;">${esc(v.note)}</p>` : ''}
                         ${v.evidenceImageUrl ? `<img src="${esc(apiUrl(v.evidenceImageUrl))}" alt="Verification evidence" class="zoomable-img" style="margin-top:6px; max-height:110px; border-radius:6px; cursor:zoom-in;" />` : ''}
                       </div>
                     `,
                       )
                       .join('')}
                   </div>`
                : '<p class="small muted">No citizen verifications yet.</p>'
            }
          </section>
        </div>

        <aside class="stack-md">
          ${
            report.canModerate
              ? `<section class="card stack-md" style="border-color: var(--ink);">
                   <h3>Municipal officer controls</h3>
                   <form id="moderate-form" class="stack-sm">
                     <div class="field">
                       <label for="m-status">Next status</label>
                       <select id="m-status" class="select" required>
                         ${nextTransitions.map((st) => `<option value="${st}">${esc(TRANSITION_LABELS[st] || st)}</option>`).join('')}
                       </select>
                     </div>
                     ${
                       departments.length
                         ? `<div class="field">
                              <label for="m-dept">Assign department</label>
                              <select id="m-dept" class="select">
                                ${departments
                                  .map(
                                    (d) =>
                                      `<option value="${d.departmentId}" ${report.department?.id === d.departmentId ? 'selected' : ''}>${esc(d.name)}</option>`,
                                  )
                                  .join('')}
                              </select>
                            </div>`
                         : ''
                     }
                     <div class="field" id="m-res-wrap" style="display:none;">
                       <label for="m-res-note">Resolution note (required to resolve)</label>
                       <textarea id="m-res-note" class="textarea" style="min-height:76px;" placeholder="Describe what was repaired or inspected…"></textarea>
                     </div>
                     <div class="field">
                       <label for="m-note">Timeline note</label>
                       <textarea id="m-note" class="textarea" style="min-height:70px;" placeholder="Reason or crew dispatch note…"></textarea>
                     </div>
                     <button type="submit" id="m-submit" class="btn btn-primary">Update report</button>
                   </form>
                 </section>`
              : ''
          }

          <section class="card stack-sm">
            <h3>Location</h3>
            <p class="small soft">
              Ward ${report.location.wardNumber}, ${esc(report.location.municipalityName)}<br/>
              ${esc(report.location.districtName)}, ${esc(report.location.provinceName)}
              ${report.location.label ? `<br/>Landmark: ${esc(report.location.label)}` : ''}
            </p>
            ${
              report.location.lat != null && report.location.lng != null
                ? `<div id="detail-map" class="map-box" style="height:220px;"></div>`
                : `<p class="small muted">No GPS/map coordinates attached.</p>`
            }
          </section>

          <section class="card stack-sm">
            <h3>Status timeline</h3>
            <ul class="timeline">
              ${report.history
                .map(
                  (h) => `
                <li class="timeline-item">
                  <div class="small" style="font-weight:650;">${esc(STATUS_LABELS[h.toStatus] || h.toStatus)}</div>
                  ${h.note ? `<div class="small soft">${esc(h.note)}</div>` : ''}
                  <div class="small muted">${esc(h.actor)} · ${esc(formatDateTime(h.createdAt))}</div>
                </li>
              `,
                )
                .join('')}
            </ul>
          </section>
        </aside>
      </div>
    </div>
  `;

  if (report.location.lat != null && report.location.lng != null) {
    createLocationPickerMap('detail-map', {
      lat: report.location.lat,
      lng: report.location.lng,
      zoom: 15,
      hasPin: true,
    });
  }

  // Lightbox
  root.querySelectorAll('.zoomable-img').forEach((img) => {
    img.addEventListener('click', () => {
      const modal = document.createElement('div');
      modal.className = 'modal-backdrop';
      modal.innerHTML = `<img src="${esc(img.src)}" alt="Full view" />`;
      modal.addEventListener('click', () => modal.remove());
      document.body.appendChild(modal);
    });
  });

  // Verification form
  const vForm = document.getElementById('verify-form');
  if (vForm) {
    const vAction = document.getElementById('v-action');
    const vDupWrap = document.getElementById('v-dup-wrap');
    const syncDupVisibility = () => {
      vDupWrap.style.display = vAction.value === 'duplicate' ? 'flex' : 'none';
    };
    vAction.addEventListener('change', syncDupVisibility);
    syncDupVisibility();

    vForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = document.getElementById('v-submit');
      btn.disabled = true;
      try {
        const form = new FormData();
        form.append('action', vAction.value);
        const note = document.getElementById('v-note').value.trim();
        if (note) form.append('note', note);
        if (vAction.value === 'duplicate') {
          form.append('duplicateOfReportId', document.getElementById('v-dup-id').value.trim());
        }
        const evFile = document.getElementById('v-evidence').files?.[0];
        if (evFile) form.append('evidence', evFile, evFile.name);

        const res = await api(`/api/reports/${encodeURIComponent(report.id)}/verify`, { method: 'POST', body: form });
        showToast(res.xpAwarded > 0 ? `Verification recorded (+${res.xpAwarded} XP)!` : 'Verification recorded.', 'ok');
        renderReportDetailView(root, reportId);
      } catch (err) {
        showToast(errorMessage(err), 'error');
        btn.disabled = false;
      }
    });
  }

  // Officer moderation form
  const mForm = document.getElementById('moderate-form');
  if (mForm) {
    const mStatus = document.getElementById('m-status');
    const mResWrap = document.getElementById('m-res-wrap');
    const syncRes = () => {
      mResWrap.style.display = mStatus.value === 'resolved' ? 'flex' : 'none';
    };
    mStatus.addEventListener('change', syncRes);
    syncRes();

    mForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = document.getElementById('m-submit');
      btn.disabled = true;
      try {
        const payload = {
          status: mStatus.value,
          note: document.getElementById('m-note').value.trim() || null,
          resolutionNote: document.getElementById('m-res-note').value.trim() || null,
        };
        const deptEl = document.getElementById('m-dept');
        if (deptEl && deptEl.value) payload.departmentId = Number(deptEl.value);

        await api(`/api/municipal/reports/${encodeURIComponent(report.id)}`, { method: 'PATCH', json: payload });
        showToast('Report status updated.', 'ok');
        renderReportDetailView(root, reportId);
      } catch (err) {
        showToast(errorMessage(err), 'error');
        btn.disabled = false;
      }
    });
  }

  // Duplicate confirm / dismiss
  root.querySelectorAll('.dup-review-btn').forEach((btn) => {
    btn.addEventListener('click', async () => {
      btn.disabled = true;
      try {
        await api(`/api/municipal/reports/${encodeURIComponent(report.id)}/duplicates/${btn.dataset.dupId}`, {
          method: 'PATCH',
          json: { action: btn.dataset.action },
        });
        showToast(`Duplicate ${btn.dataset.action}ed.`, 'ok');
        renderReportDetailView(root, reportId);
      } catch (err) {
        showToast(errorMessage(err), 'error');
        btn.disabled = false;
      }
    });
  });
}
