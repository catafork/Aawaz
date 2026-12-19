import { api, errorMessage } from '../api.js';
import { MUNICIPALITY_TYPES, esc, wardIdFor } from '../constants.js';
import { getLocationBundleCached } from '../offline.js';
import { navigate } from '../router.js';
import { refreshSession, showToast, state } from '../state.js';

export async function renderOnboardingView(root) {
  const isEditing = Boolean(state.profile);
  const p = state.profile;

  root.innerHTML = `
    <div class="narrow-wrap stack-md">
      <div class="page-header">
        <div>
          <h1>${isEditing ? 'Your citizen profile' : 'Complete your citizen profile'}</h1>
          <p class="page-subtitle">
            Your full name and phone remain private. Only your public display name and municipality appear alongside community reports.
          </p>
        </div>
      </div>

      <form id="profile-form" class="card stack-md">
        <div class="grid-2">
          <div class="field">
            <label for="fullName">Full name (private)</label>
            <input id="fullName" class="input" required minlength="2" maxlength="80" value="${esc(p?.fullName || '')}" placeholder="e.g. Aarav Shrestha" />
          </div>
          <div class="field">
            <label for="publicDisplayName">Public display name</label>
            <input id="publicDisplayName" class="input" required minlength="2" maxlength="40" value="${esc(p?.publicDisplayName || '')}" placeholder="e.g. Aarav S." />
            <span class="field-hint">Shown on public feeds & Local Heroes. Cannot contain email or phone.</span>
          </div>
        </div>

        <div class="field">
          <label for="phone">Phone number (optional, private)</label>
          <input id="phone" class="input" maxlength="20" value="${esc(p?.phone || '')}" placeholder="+977 98XXXXXXXX" />
        </div>

        <div class="grid-2">
          <div class="field">
            <label for="prof-province">Province</label>
            <select id="prof-province" class="select" required><option value="">Loading…</option></select>
          </div>
          <div class="field">
            <label for="prof-district">District</label>
            <select id="prof-district" class="select" required><option value="">Select province first</option></select>
          </div>
        </div>

        <div class="grid-2">
          <div class="field">
            <label for="prof-mun">Municipality / Rural Municipality</label>
            <select id="prof-mun" class="select" required><option value="">Select district first</option></select>
          </div>
          <div class="field">
            <label for="prof-ward">Ward</label>
            <select id="prof-ward" class="select" required><option value="">Select municipality first</option></select>
          </div>
        </div>

        <div id="profile-err" class="banner banner-error" style="display:none;"></div>

        <div class="row-between">
          ${isEditing ? `<a class="btn btn-outline" href="/">Back to My Reports</a>` : '<span></span>'}
          <button type="submit" id="profile-submit" class="btn btn-primary">
            ${isEditing ? 'Save changes' : 'Save profile & continue'}
          </button>
        </div>
      </form>
    </div>
  `;

  const provEl = document.getElementById('prof-province');
  const distEl = document.getElementById('prof-district');
  const munEl = document.getElementById('prof-mun');
  const wardEl = document.getElementById('prof-ward');
  const errEl = document.getElementById('profile-err');
  const submitBtn = document.getElementById('profile-submit');

  let bundle;
  try {
    bundle = await getLocationBundleCached();
  } catch (err) {
    errEl.textContent = errorMessage(err);
    errEl.style.display = 'block';
    return;
  }

  function populateProvinces(selectedId) {
    provEl.innerHTML =
      '<option value="">Choose province…</option>' +
      bundle.provinces.map((pr) => `<option value="${pr.id}">${esc(pr.name)} (${esc(pr.nameNe)})</option>`).join('');
    if (selectedId) provEl.value = String(selectedId);
  }

  function populateDistricts(provinceId, selectedId) {
    const rows = bundle.districts.filter((d) => d.provinceId === Number(provinceId));
    distEl.innerHTML =
      '<option value="">Choose district…</option>' +
      rows.map((d) => `<option value="${d.id}">${esc(d.name)}</option>`).join('');
    if (selectedId) distEl.value = String(selectedId);
  }

  function populateMuns(districtId, selectedId) {
    const rows = bundle.municipalities.filter((m) => m.districtId === Number(districtId));
    munEl.innerHTML =
      '<option value="">Choose municipality…</option>' +
      rows
        .map((m) => `<option value="${m.id}">${esc(m.name)} (${esc(MUNICIPALITY_TYPES[m.type] || m.type)})</option>`)
        .join('');
    if (selectedId) munEl.value = String(selectedId);
  }

  function populateWards(munId, selectedWardId) {
    const mun = bundle.municipalities.find((m) => m.id === Number(munId));
    if (!mun) {
      wardEl.innerHTML = '<option value="">Select municipality first</option>';
      return;
    }
    const opts = ['<option value="">Choose ward…</option>'];
    for (let w = 1; w <= mun.wardCount; w += 1) {
      opts.push(`<option value="${wardIdFor(mun.id, w)}">Ward ${w}</option>`);
    }
    wardEl.innerHTML = opts.join('');
    if (selectedWardId) wardEl.value = String(selectedWardId);
  }

  populateProvinces(p?.provinceId);
  if (p?.provinceId) populateDistricts(p.provinceId, p.districtId);
  if (p?.districtId) populateMuns(p.districtId, p.municipalityId);
  if (p?.municipalityId) populateWards(p.municipalityId, p.wardId);

  provEl.addEventListener('change', () => {
    populateDistricts(provEl.value, null);
    munEl.innerHTML = '<option value="">Select district first</option>';
    wardEl.innerHTML = '<option value="">Select municipality first</option>';
  });
  distEl.addEventListener('change', () => {
    populateMuns(distEl.value, null);
    wardEl.innerHTML = '<option value="">Select municipality first</option>';
  });
  munEl.addEventListener('change', () => populateWards(munEl.value, null));

  document.getElementById('profile-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    errEl.style.display = 'none';
    submitBtn.disabled = true;
    try {
      await api('/api/me/profile', {
        method: 'PUT',
        json: {
          fullName: document.getElementById('fullName').value,
          publicDisplayName: document.getElementById('publicDisplayName').value,
          phone: document.getElementById('phone').value || null,
          provinceId: Number(provEl.value),
          districtId: Number(distEl.value),
          municipalityId: Number(munEl.value),
          wardId: Number(wardEl.value),
        },
      });
      await refreshSession();
      showToast('Profile saved.', 'ok');
      navigate('/');
    } catch (err) {
      errEl.textContent = errorMessage(err);
      errEl.style.display = 'block';
    } finally {
      submitBtn.disabled = false;
    }
  });
}
