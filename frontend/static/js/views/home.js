import { api, errorMessage } from '../api.js';
import { renderReportCard } from '../components/reportCard.js';
import { esc, timeAgo } from '../constants.js';
import { discardOutboxItem, syncOutboxNow } from '../offline.js';
import { state } from '../state.js';
import { mountReportComposer } from './reportNew.js';

export async function renderHomeView(root) {
  const p = state.profile;
  const activeQueue = state.outbox.filter((i) => i.status !== 'synced');
  const isOfficial = state.user?.role === 'officer' || state.user?.role === 'admin';

  root.innerHTML = `
    <div class="stack-lg">
      <div class="page-header">
        <div>
          <h1>Welcome, ${esc(p?.publicDisplayName || state.user?.email)}</h1>
          <p class="page-subtitle">
            ${p ? `Ward ${p.wardNumber}, ${esc(p.municipalityName)} · ${esc(p.districtName)}` : 'Complete your citizen profile to start reporting.'}
          </p>
        </div>
        <div class="row-wrap">
          ${isOfficial ? `<a class="btn btn-ink" href="/municipal">Open Municipal Control Panel</a>` : ''}
          <a class="btn btn-outline" href="/explore">Explore neighbourhood</a>
          <a class="btn btn-outline" href="/leaderboard">Local Heroes</a>
        </div>
      </div>

      ${
        !p && state.user?.role === 'citizen'
          ? `<div class="banner banner-warn row-between">
               <span>Complete your citizen profile and ward before submitting reports.</span>
               <a class="btn btn-sm btn-ink" href="/onboarding">Complete profile</a>
             </div>`
          : ''
      }

      ${
        activeQueue.length > 0
          ? `<section class="card stack-md" style="border-color: var(--saffron);">
               <div class="row-between">
                 <div>
                   <h3>Offline outbox (${activeQueue.length})</h3>
                   <p class="small muted">Saved locally in IndexedDB. Automatically syncs when online (browser storage is best-effort).</p>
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

      <section id="home-composer-mount" class="stack-md"></section>

      <section class="stack-md">
        <div class="row-between">
          <h2>My submitted reports</h2>
          <a class="small soft" href="/explore">Explore all community reports →</a>
        </div>
        <div id="my-reports-list" class="stack-sm">
          <div class="card"><p class="muted">Loading your reports…</p></div>
        </div>
      </section>
    </div>
  `;

  const syncBtn = document.getElementById('sync-now-btn');
  if (syncBtn) {
    syncBtn.addEventListener('click', () => {
      syncOutboxNow().then(() => renderHomeView(root));
    });
  }

  root.querySelectorAll('.discard-outbox').forEach((btn) => {
    btn.addEventListener('click', async () => {
      await discardOutboxItem(btn.dataset.id);
      renderHomeView(root);
    });
  });

  if (p || isOfficial) {
    mountReportComposer(document.getElementById('home-composer-mount'), {
      onQueued: () => renderHomeView(root),
    });
  }

  const listEl = document.getElementById('my-reports-list');
  try {
    const data = await api('/api/reports/mine');
    if (!data.items.length) {
      listEl.innerHTML = `
        <div class="card stack-sm">
          <h3>No reports submitted yet</h3>
          <p class="small soft">Use the voice studio and sector selector above to submit your first report.</p>
        </div>
      `;
    } else {
      listEl.innerHTML = data.items.map(renderReportCard).join('');
    }
  } catch (err) {
    listEl.innerHTML = `<div class="banner banner-error">${esc(errorMessage(err))}</div>`;
  }
}
