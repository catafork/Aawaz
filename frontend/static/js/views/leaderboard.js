import { api, errorMessage } from '../api.js';
import { esc, timeAgo } from '../constants.js';
import { state } from '../state.js';

export async function renderLeaderboardView(root) {
  root.innerHTML = `
    <div class="stack-lg">
      <div class="page-header">
        <div>
          <h1>Local Heroes</h1>
          <p class="page-subtitle">Monthly civic recognition across Nepal. XP is earned only when municipal officers validate reports or community confirmations.</p>
        </div>
      </div>

      <div id="xp-summary-box" class="card">
        <p class="muted">Loading your XP ledger…</p>
      </div>

      <section class="card stack-md">
        <div class="row-between">
          <h2 id="lb-title">Monthly leaderboard</h2>
          <span id="lb-count" class="small muted"></span>
        </div>
        <div id="lb-table" class="table-wrap">
          <p class="muted">Loading leaderboard…</p>
        </div>
      </section>
    </div>
  `;

  try {
    const [board, xpRes] = await Promise.all([
      api('/api/leaderboard'),
      state.user ? api('/api/me/xp') : Promise.resolve(null),
    ]);

    if (xpRes) {
      const xp = xpRes.xp;
      const pct = Math.min(100, Math.round((xp.todayXp / xp.dailyCap) * 100));

      document.getElementById('xp-summary-box').innerHTML = `
        <div class="stack-md">
          <div class="grid-4">
            <div class="stat-card">
              <div class="stat-label">Total XP</div>
              <div class="stat-value">${xp.totalXp}</div>
            </div>
            <div class="stat-card">
              <div class="stat-label">${esc(xp.monthLabel)} XP</div>
              <div class="stat-value">${xp.monthXp}</div>
            </div>
            <div class="stat-card">
              <div class="stat-label">Monthly rank</div>
              <div class="stat-value">${xp.monthlyRank ? `#${xp.monthlyRank}` : '—'}</div>
            </div>
            <div class="stat-card">
              <div class="stat-label">Daily cap (${xp.todayXp}/${xp.dailyCap})</div>
              <div class="meter" style="margin-top:12px;"><div class="meter-fill" style="width:${pct}%"></div></div>
            </div>
          </div>

          ${
            xp.transactions.length
              ? `<div class="stack-sm">
                   <h3>Recent XP activity</h3>
                   <div class="stack-sm">
                     ${xp.transactions
                       .slice(0, 8)
                       .map(
                         (tx) => `
                       <div class="row-between small" style="padding:6px 0; border-bottom:1px solid var(--border);">
                         <span>${esc(tx.reasonLabel)} (${esc(tx.refId)})</span>
                         <span style="font-weight:700; color:${tx.amount >= 0 ? 'var(--moss)' : 'var(--vermilion)'};">
                           ${tx.amount >= 0 ? '+' : ''}${tx.amount} XP · <span class="muted" style="font-weight:400;">${esc(timeAgo(tx.createdAt))}</span>
                         </span>
                       </div>
                     `,
                       )
                       .join('')}
                   </div>
                 </div>`
              : '<p class="small muted">No XP transactions yet. Validated reports earn +25 XP and confirmed community verifications earn +10 XP.</p>'
          }
        </div>
      `;
    } else {
      document.getElementById('xp-summary-box').innerHTML = `
        <div class="row-between" style="flex-wrap:wrap; gap:12px;">
          <div>
            <h3 style="margin:0 0 4px;">Earn a place on the leaderboard</h3>
            <p class="small muted" style="margin:0;">Sign in to report local issues, verify neighbourhood reports, and track your Local Hero XP.</p>
          </div>
          <a class="btn btn-primary" href="/login?next=/leaderboard">Sign in</a>
        </div>
      `;
    }

    document.getElementById('lb-title').textContent = `${board.monthLabel} leaderboard`;
    document.getElementById('lb-count').textContent = `${board.totalParticipants} active citizen${board.totalParticipants === 1 ? '' : 's'}`;

    if (!board.entries.length) {
      document.getElementById('lb-table').innerHTML = `<p class="muted small">No validated XP awarded yet this month.</p>`;
    } else {
      document.getElementById('lb-table').innerHTML = `
        <table class="data-table">
          <thead>
            <tr>
              <th>Rank</th>
              <th>Citizen</th>
              <th>Municipality</th>
              <th>XP</th>
            </tr>
          </thead>
          <tbody>
            ${board.entries
              .map(
                (e) => `
              <tr>
                <td><strong>#${e.rank}</strong></td>
                <td>${esc(e.displayName)}</td>
                <td class="soft">${esc(e.municipalityName)}</td>
                <td><strong>${e.xp}</strong></td>
              </tr>
            `,
              )
              .join('')}
          </tbody>
        </table>
      `;
    }
  } catch (err) {
    document.getElementById('xp-summary-box').innerHTML = `<div class="banner banner-error">${esc(errorMessage(err))}</div>`;
  }
}
