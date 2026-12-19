import { api, errorMessage, isNetworkError } from '../api.js';
import { createLocationPickerMap } from '../components/mapPicker.js';
import { CATEGORY_META, CATEGORY_ORDER, clientId, esc, wardIdFor } from '../constants.js';
import { enqueueOfflineReport, getLocationBundleCached } from '../offline.js';
import { navigate, routeSearch } from '../router.js';
import { showToast, state } from '../state.js';

export async function mountReportComposer(container, { onQueued } = {}) {
  const p = state.profile;
  let language = 'en';
  let selectedCategory = '';
  try {
    const initialCat = new URLSearchParams(routeSearch()).get('category');
    if (initialCat && CATEGORY_ORDER.includes(initialCat)) selectedCategory = initialCat;
  } catch {
    /* ignore malformed query */
  }
  let lat = null;
  let lng = null;
  let locationSource = 'manual';
  let locationAccuracyM = null;
  let selectedFiles = [];
  let mediaRecorder = null;
  let audioStream = null;
  let audioChunks = [];
  let recTimer = null;
  let recSeconds = 0;
  let micPermissionState = 'prompt';
  let mapCtrl = null;

  container.innerHTML = `
    <form id="report-form" class="stack-md">
      <!-- 1. Voice-first Audio Permission & Recording Studio -->
      <section class="voice-studio stack-md">
        <div class="row-between">
          <div>
            <div class="row-wrap">
              <h2 style="color:#fff;">Speak or describe your civic problem</h2>
              <span id="mic-perm-pill" class="voice-perm-pill">Checking microphone…</span>
            </div>
            <p class="small soft" style="margin-top:4px;">
              Grant audio permission to record in Nepali (नेपाली) or switch to text below.
            </p>
          </div>
          <div class="segmented" id="lang-toggle" style="background:rgba(255,255,255,0.12); border-color:rgba(255,255,255,0.2);">
            <button type="button" data-lang="en" class="active" style="color:#fff;">English</button>
            <button type="button" data-lang="ne" style="color:#fff;">नेपाली</button>
          </div>
        </div>

        <div class="row-wrap">
          <button type="button" id="mic-perm-btn" class="btn btn-sm btn-ghost-light">Allow microphone</button>
          <button type="button" id="voice-btn" class="mic-btn">
            <span id="voice-btn-icon">🎙️</span>
            <span id="voice-btn-label">Record voice report</span>
          </button>
          <span id="voice-timer" class="small" style="font-weight:700; display:none;">00:00</span>
          <button type="button" id="translate-btn" class="btn btn-sm btn-ghost-light" style="display:none;">
            Preview English translation
          </button>
        </div>
        <div id="voice-status" class="small soft"></div>
      </section>

      <!-- 2. Problem Sector Selection -->
      <section class="card stack-sm">
        <div class="row-between">
          <div>
            <h3>Select problem sector</h3>
            <p class="small muted">Choose the sector that best fits the issue, or let Aawaz classify it automatically.</p>
          </div>
          <button type="button" id="sector-auto-btn" class="btn btn-sm btn-outline">Auto-detect with AI</button>
        </div>

        <div class="sector-grid" id="sector-grid">
          ${CATEGORY_ORDER.map((k) => {
            const meta = CATEGORY_META[k];
            return `
              <button type="button" class="sector-card" data-sector="${k}">
                <span class="sector-icon" aria-hidden="true">${meta.icon || '📋'}</span>
                <span class="sector-title">${esc(meta.label)}</span>
                <span class="sector-ne">${esc(meta.labelNe)}</span>
              </button>
            `;
          }).join('')}
        </div>
      </section>

      <!-- 3. Issue Description & Details -->
      <section class="card stack-md">
        <div class="field">
          <label for="rep-desc">Problem details</label>
          <textarea id="rep-desc" class="textarea" required minlength="10" maxlength="2000" placeholder="Describe what happened, severity, and nearby landmarks (minimum 10 characters)…"></textarea>
        </div>

        <div id="translation-preview" class="banner" style="display:none;"></div>

        <div class="stack-sm">
          <div class="row-between">
            <label style="font-size:0.86rem; font-weight:600;">Issue location (GPS, map pin, or manual ward)</label>
            <button type="button" id="gps-btn" class="btn btn-sm btn-ink">Detect my GPS location</button>
          </div>
          <div id="gps-status" class="small muted">Tap the map to pin the exact spot or use GPS to resolve your municipality.</div>
          <div id="picker-map" class="map-box"></div>
        </div>

        <div class="grid-2">
          <div class="field">
            <label for="rep-prov">Province</label>
            <select id="rep-prov" class="select" required><option value="">Loading…</option></select>
          </div>
          <div class="field">
            <label for="rep-dist">District</label>
            <select id="rep-dist" class="select" required></select>
          </div>
          <div class="field">
            <label for="rep-mun">Municipality (searchable)</label>
            <input id="rep-mun-search" class="input small" placeholder="Quick filter municipality name…" style="margin-bottom:4px; padding:6px 10px;" />
            <select id="rep-mun" class="select" required></select>
          </div>
          <div class="field">
            <label for="rep-ward">Ward</label>
            <select id="rep-ward" class="select" required></select>
          </div>
        </div>

        <div class="grid-2">
          <div class="field">
            <label for="rep-landmark">Nearby landmark (optional)</label>
            <input id="rep-landmark" class="input" maxlength="200" placeholder="e.g. Near Koteshwor chowk bus stop" />
          </div>
          <div class="field">
            <label for="rep-photos">Photos (up to 4, JPEG/PNG/WebP)</label>
            <input id="rep-photos" type="file" accept="image/jpeg,image/png,image/webp" multiple class="input" />
          </div>
        </div>

        <div id="photo-previews" class="photo-grid"></div>

        <div id="report-err" class="banner banner-error" style="display:none;"></div>

        <div class="row-between">
          <span class="small muted">You will review a structured preview before submitting.</span>
          <div class="row-wrap">
            <button type="button" id="rep-preview-btn" class="btn btn-outline">Preview report</button>
            <button type="submit" id="rep-submit" class="btn btn-primary">Submit report</button>
          </div>
        </div>
      </section>
    </form>
  `;

  const descEl = document.getElementById('rep-desc');
  const micPill = document.getElementById('mic-perm-pill');
  const micPermBtn = document.getElementById('mic-perm-btn');
  const voiceBtn = document.getElementById('voice-btn');
  const voiceLabel = document.getElementById('voice-btn-label');
  const voiceTimer = document.getElementById('voice-timer');
  const translateBtn = document.getElementById('translate-btn');
  const voiceStatus = document.getElementById('voice-status');
  const transPreview = document.getElementById('translation-preview');
  const sectorGrid = document.getElementById('sector-grid');
  const sectorAutoBtn = document.getElementById('sector-auto-btn');
  const gpsBtn = document.getElementById('gps-btn');
  const gpsStatus = document.getElementById('gps-status');
  const provEl = document.getElementById('rep-prov');
  const distEl = document.getElementById('rep-dist');
  const munSearchEl = document.getElementById('rep-mun-search');
  const munEl = document.getElementById('rep-mun');
  const wardEl = document.getElementById('rep-ward');
  const photosInput = document.getElementById('rep-photos');
  const previewsEl = document.getElementById('photo-previews');
  const errEl = document.getElementById('report-err');
  const submitBtn = document.getElementById('rep-submit');
  const previewBtn = document.getElementById('rep-preview-btn');

  // --- Microphone permission & live state ---
  function updateMicUi(permState) {
    micPermissionState = permState;
    micPill.classList.remove('ready', 'denied');
    if (permState === 'granted') {
      micPill.classList.add('ready');
      micPill.textContent = 'Microphone ready';
      micPermBtn.style.display = 'none';
    } else if (permState === 'denied') {
      micPill.classList.add('denied');
      micPill.textContent = 'Microphone blocked';
      micPermBtn.style.display = 'inline-flex';
      micPermBtn.textContent = 'Retry audio permission';
    } else {
      micPill.textContent = 'Audio permission needed';
      micPermBtn.style.display = 'inline-flex';
      micPermBtn.textContent = 'Allow microphone';
    }
  }

  async function requestMicPermission() {
    if (!navigator.mediaDevices?.getUserMedia) {
      updateMicUi('denied');
      voiceStatus.textContent = 'Microphone recording is not supported in this browser.';
      return null;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      updateMicUi('granted');
      return stream;
    } catch (err) {
      updateMicUi('denied');
      voiceStatus.textContent = `Audio permission was denied (${err.message}). Allow microphone access in your browser site settings or type your report below.`;
      return null;
    }
  }

  if (navigator.permissions?.query) {
    navigator.permissions
      .query({ name: 'microphone' })
      .then((status) => {
        updateMicUi(status.state);
        status.onchange = () => updateMicUi(status.state);
      })
      .catch(() => updateMicUi('prompt'));
  } else {
    updateMicUi('prompt');
  }

  micPermBtn.addEventListener('click', async () => {
    const stream = await requestMicPermission();
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      showToast('Microphone permission granted. Ready to record.', 'ok');
    }
  });

  // --- Sector cards ---
  function syncSectorUi() {
    sectorGrid.querySelectorAll('.sector-card').forEach((card) => {
      card.classList.toggle('selected', card.dataset.sector === selectedCategory);
    });
    sectorAutoBtn.classList.toggle('btn-ink', selectedCategory === '');
    sectorAutoBtn.classList.toggle('btn-outline', selectedCategory !== '');
  }
  syncSectorUi();

  sectorGrid.addEventListener('click', (e) => {
    const card = e.target.closest('.sector-card');
    if (!card) return;
    selectedCategory = selectedCategory === card.dataset.sector ? '' : card.dataset.sector;
    syncSectorUi();
  });

  sectorAutoBtn.addEventListener('click', () => {
    selectedCategory = '';
    syncSectorUi();
  });

  // --- Location bundle + dependent searchable dropdowns ---
  let bundle;
  try {
    bundle = await getLocationBundleCached();
  } catch (err) {
    errEl.textContent = errorMessage(err);
    errEl.style.display = 'block';
    return;
  }

  function fillProv(sel) {
    provEl.innerHTML =
      '<option value="">Choose province…</option>' +
      bundle.provinces.map((pr) => `<option value="${pr.id}">${esc(pr.name)}</option>`).join('');
    if (sel) provEl.value = String(sel);
  }
  function fillDist(provId, sel) {
    const rows = bundle.districts.filter((d) => d.provinceId === Number(provId));
    distEl.innerHTML =
      '<option value="">Choose district…</option>' +
      rows.map((d) => `<option value="${d.id}">${esc(d.name)}</option>`).join('');
    if (sel) distEl.value = String(sel);
  }
  function fillMun(distId, sel) {
    const filter = munSearchEl.value.trim().toLowerCase();
    const rows = bundle.municipalities.filter((m) => {
      if (filter) return m.name.toLowerCase().includes(filter) || m.nameNe.includes(filter);
      return m.districtId === Number(distId);
    });
    munEl.innerHTML =
      '<option value="">Choose municipality…</option>' +
      rows.slice(0, 120).map((m) => `<option value="${m.id}">${esc(m.name)}</option>`).join('');
    if (sel) munEl.value = String(sel);
  }
  function fillWard(munId, sel) {
    const mun = bundle.municipalities.find((m) => m.id === Number(munId));
    if (!mun) {
      wardEl.innerHTML = '<option value="">Choose municipality first</option>';
      return;
    }
    const opts = ['<option value="">Choose ward…</option>'];
    for (let w = 1; w <= mun.wardCount; w += 1) opts.push(`<option value="${wardIdFor(mun.id, w)}">Ward ${w}</option>`);
    wardEl.innerHTML = opts.join('');
    if (sel) wardEl.value = String(sel);
  }

  fillProv(p?.provinceId);
  if (p?.provinceId) fillDist(p.provinceId, p.districtId);
  if (p?.districtId) fillMun(p.districtId, p.municipalityId);
  if (p?.municipalityId) fillWard(p.municipalityId, p.wardId);

  munSearchEl.addEventListener('input', () => {
    fillMun(distEl.value, munEl.value);
  });

  const defaultMun = bundle.municipalities.find((m) => m.id === p?.municipalityId);
  mapCtrl = createLocationPickerMap('picker-map', {
    lat: defaultMun?.lat ?? 27.7172,
    lng: defaultMun?.lng ?? 85.324,
    zoom: defaultMun ? 13 : 7,
    onPick: async (pickedLat, pickedLng) => {
      lat = Number(pickedLat.toFixed(6));
      lng = Number(pickedLng.toFixed(6));
      locationSource = 'map';
      locationAccuracyM = null;
      gpsStatus.textContent = `Pinned at ${lat}, ${lng}. Resolving municipality…`;
      await resolveCoordsToSelectors(lat, lng);
    },
  });

  async function resolveCoordsToSelectors(cLat, cLng) {
    if (!navigator.onLine) {
      gpsStatus.textContent = `Pinned at ${cLat.toFixed(5)}, ${cLng.toFixed(5)} (offline — verify municipality/ward manually).`;
      return;
    }
    try {
      const res = await api(`/api/locations/resolve?lat=${cLat}&lng=${cLng}`);
      if (res.match === 'polygon') {
        munSearchEl.value = '';
        fillProv(res.province.id);
        fillDist(res.province.id, res.district.id);
        fillMun(res.district.id, res.municipality.id);
        fillWard(res.municipality.id, p?.municipalityId === res.municipality.id ? p.wardId : null);
        gpsStatus.textContent = `Matched ${res.municipality.name}, ${res.district.name} (${cLat.toFixed(5)}, ${cLng.toFixed(5)}). Choose your ward below.`;
      } else {
        gpsStatus.textContent = `Coordinates ${cLat.toFixed(5)}, ${cLng.toFixed(5)} saved (${res.reason === 'outside_nepal' ? 'outside Nepal bounds' : 'no boundary match'}).`;
      }
    } catch {
      gpsStatus.textContent = `Coordinates ${cLat.toFixed(5)}, ${cLng.toFixed(5)} saved.`;
    }
  }

  provEl.addEventListener('change', () => {
    munSearchEl.value = '';
    fillDist(provEl.value, null);
    munEl.innerHTML = '<option value="">Choose district first</option>';
    wardEl.innerHTML = '<option value="">Choose municipality first</option>';
  });
  distEl.addEventListener('change', () => {
    munSearchEl.value = '';
    fillMun(distEl.value, null);
    wardEl.innerHTML = '<option value="">Choose municipality first</option>';
  });
  munEl.addEventListener('change', () => {
    const mun = bundle.municipalities.find((m) => m.id === Number(munEl.value));
    if (mun) {
      fillProv(mun.provinceId);
      fillDist(mun.provinceId, mun.districtId);
      fillWard(mun.id, null);
      if (mapCtrl) mapCtrl.centerOn(mun.lat, mun.lng, 13);
    } else {
      wardEl.innerHTML = '<option value="">Choose municipality first</option>';
    }
  });

  gpsBtn.addEventListener('click', () => {
    if (!navigator.geolocation) {
      gpsStatus.textContent = 'Geolocation is not supported in this browser.';
      return;
    }
    gpsBtn.disabled = true;
    gpsStatus.textContent = 'Getting GPS fix…';
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        lat = Number(pos.coords.latitude.toFixed(6));
        lng = Number(pos.coords.longitude.toFixed(6));
        locationSource = 'gps';
        locationAccuracyM = Math.round(pos.coords.accuracy);
        if (mapCtrl) mapCtrl.setPin(lat, lng, true);
        await resolveCoordsToSelectors(lat, lng);
        gpsBtn.disabled = false;
      },
      (err) => {
        gpsStatus.textContent = `Could not read GPS (${err.message}). Tap on the map instead.`;
        gpsBtn.disabled = false;
      },
      { enableHighAccuracy: true, timeout: 12000 },
    );
  });

  // --- Language & Voice ---
  function setLanguage(lang) {
    language = lang;
    document.querySelectorAll('#lang-toggle button').forEach((b) => {
      const active = b.dataset.lang === lang;
      b.classList.toggle('active', active);
      b.style.color = active ? 'var(--ink)' : '#fff';
    });
    descEl.classList.toggle('ne-text', language === 'ne');
    descEl.placeholder =
      language === 'ne'
        ? 'सडकको खाल्डो, फोहोर वा ढलको समस्या नेपालीमा लेख्नुहोस् वा आवाज रेकर्ड गर्नुहोस्…'
        : 'Describe what happened, severity, and nearby landmarks (minimum 10 characters)…';
    translateBtn.style.display = language === 'ne' ? 'inline-flex' : 'none';
  }
  setLanguage('en');

  document.getElementById('lang-toggle').addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-lang]');
    if (btn) setLanguage(btn.dataset.lang);
  });

  api('/api/speech/status')
    .then((st) => {
      if (!st.configured) {
        voiceStatus.textContent =
          'Note: Deepgram speech-to-text requires DEEPGRAM_API_KEY on the server. Microphone recording still tests audio permissions cleanly; you can also type directly below.';
      }
    })
    .catch(() => {});

  voiceBtn.addEventListener('click', async () => {
    if (mediaRecorder && mediaRecorder.state === 'recording') {
      mediaRecorder.stop();
      clearInterval(recTimer);
      voiceTimer.style.display = 'none';
      voiceBtn.classList.remove('recording');
      voiceLabel.textContent = 'Transcribing…';
      voiceBtn.disabled = true;
      return;
    }

    const stream = await requestMicPermission();
    if (!stream) return;

    audioStream = stream;
    audioChunks = [];
    mediaRecorder = new MediaRecorder(stream);
    mediaRecorder.ondataavailable = (ev) => {
      if (ev.data.size > 0) audioChunks.push(ev.data);
    };
    mediaRecorder.onstop = async () => {
      if (audioStream) audioStream.getTracks().forEach((t) => t.stop());
      const blob = new Blob(audioChunks, { type: mediaRecorder.mimeType || 'audio/webm' });
      const form = new FormData();
      form.append('audio', blob, 'recording.webm');
      try {
        const res = await api('/api/speech/transcribe', { method: 'POST', body: form });
        setLanguage('ne');
        descEl.value = descEl.value ? `${descEl.value.trim()} ${res.transcript}` : res.transcript;
        voiceStatus.textContent = `Transcribed via ${res.provider} (${res.model}). Review or edit below before submitting.`;
        showToast('Voice transcribed to Nepali.', 'ok');
      } catch (err) {
        voiceStatus.textContent = errorMessage(err);
        showToast(errorMessage(err), 'error');
      } finally {
        voiceLabel.textContent = 'Record voice report';
        voiceBtn.disabled = false;
      }
    };

    mediaRecorder.start();
    recSeconds = 0;
    voiceTimer.textContent = '00:00';
    voiceTimer.style.display = 'inline';
    recTimer = setInterval(() => {
      recSeconds += 1;
      const m = String(Math.floor(recSeconds / 60)).padStart(2, '0');
      const s = String(recSeconds % 60).padStart(2, '0');
      voiceTimer.textContent = `${m}:${s}`;
    }, 1000);

    voiceBtn.classList.add('recording');
    voiceLabel.textContent = 'Stop recording';
    voiceStatus.textContent = 'Listening… click Stop recording when finished.';
  });

  translateBtn.addEventListener('click', async () => {
    const text = descEl.value.trim();
    if (!text) return;
    translateBtn.disabled = true;
    try {
      const res = await api('/api/translate', { method: 'POST', json: { text } });
      transPreview.style.display = 'block';
      if (res.status === 'completed' && res.translatedText) {
        transPreview.className = 'banner banner-ok';
        transPreview.innerHTML = `<strong>English preview:</strong> ${esc(res.translatedText)}`;
      } else {
        transPreview.className = 'banner banner-warn';
        transPreview.textContent = 'Azure Translator is not configured on this server; your Nepali report will still be triaged by Nepali keyword rules.';
      }
    } catch (err) {
      showToast(errorMessage(err), 'error');
    } finally {
      translateBtn.disabled = false;
    }
  });

  // --- Photos ---
  function renderPreviews() {
    previewsEl.innerHTML = selectedFiles
      .map((file, idx) => {
        const url = URL.createObjectURL(file);
        return `
          <div class="photo-tile">
            <img src="${url}" alt="${esc(file.name)}" />
            <button type="button" class="photo-remove" data-idx="${idx}" title="Remove photo">&times;</button>
          </div>
        `;
      })
      .join('');
    previewsEl.querySelectorAll('.photo-remove').forEach((btn) => {
      btn.addEventListener('click', () => {
        selectedFiles.splice(Number(btn.dataset.idx), 1);
        renderPreviews();
      });
    });
  }

  photosInput.addEventListener('change', () => {
    const added = Array.from(photosInput.files || []);
    selectedFiles = [...selectedFiles, ...added].slice(0, 4);
    photosInput.value = '';
    renderPreviews();
  });

  // --- Build & Submit ---
  function collectFields() {
    return {
      description: descEl.value.trim(),
      language,
      category: selectedCategory || null,
      municipalityId: Number(munEl.value),
      wardId: Number(wardEl.value),
      lat,
      lng,
      locationSource: lat != null ? locationSource : null,
      locationAccuracyM,
      locationLabel: document.getElementById('rep-landmark').value.trim() || null,
    };
  }

  async function executeSubmit() {
    errEl.style.display = 'none';
    const formEl = document.getElementById('report-form');
    if (!formEl.reportValidity()) return;

    submitBtn.disabled = true;
    const id = clientId();
    const fields = collectFields();

    if (!navigator.onLine) {
      try {
        await enqueueOfflineReport(id, fields, selectedFiles);
        showToast('Saved to offline outbox. Will upload automatically when online.', 'ok');
        if (onQueued) onQueued();
        else navigate('/');
      } catch (err) {
        errEl.textContent = errorMessage(err);
        errEl.style.display = 'block';
        submitBtn.disabled = false;
      }
      return;
    }

    const form = new FormData();
    form.append('clientReportId', id);
    form.append('description', fields.description);
    form.append('language', fields.language);
    if (fields.category) form.append('category', fields.category);
    form.append('municipalityId', String(fields.municipalityId));
    form.append('wardId', String(fields.wardId));
    if (fields.lat != null && fields.lng != null) {
      form.append('lat', String(fields.lat));
      form.append('lng', String(fields.lng));
      form.append('locationSource', fields.locationSource);
      if (fields.locationAccuracyM != null) form.append('locationAccuracyM', String(fields.locationAccuracyM));
    }
    if (fields.locationLabel) form.append('locationLabel', fields.locationLabel);
    selectedFiles.forEach((f) => form.append('images', f, f.name));

    try {
      const res = await api('/api/reports', { method: 'POST', body: form });
      showToast(`Report ${res.report.id} submitted.`, 'ok');
      navigate(`/reports/${res.report.id}`);
    } catch (err) {
      if (isNetworkError(err)) {
        await enqueueOfflineReport(id, fields, selectedFiles);
        showToast('Connection lost — report queued offline and will sync automatically.', 'ok');
        if (onQueued) onQueued();
        else navigate('/');
        return;
      }
      errEl.textContent = errorMessage(err);
      errEl.style.display = 'block';
      submitBtn.disabled = false;
    }
  }

  previewBtn.addEventListener('click', () => {
    const formEl = document.getElementById('report-form');
    if (!formEl.reportValidity()) return;
    const f = collectFields();
    const munName = munEl.options[munEl.selectedIndex]?.textContent || 'Selected municipality';
    const wardName = wardEl.options[wardEl.selectedIndex]?.textContent || 'Selected ward';
    const sectorText = f.category ? CATEGORY_META[f.category]?.label : 'Auto-detected by Aawaz AI';

    const modal = document.createElement('div');
    modal.className = 'modal-backdrop';
    modal.innerHTML = `
      <div class="preview-card stack-md">
        <div class="row-between">
          <h2>Preview report before submitting</h2>
          <button type="button" class="btn btn-sm btn-outline" id="pv-close">Close</button>
        </div>
        <div class="stack-sm small">
          <div><strong>Reporter:</strong> ${esc(state.profile?.publicDisplayName || state.user?.email)}</div>
          <div><strong>Sector:</strong> ${esc(sectorText)}</div>
          <div><strong>Language:</strong> ${f.language === 'ne' ? 'Nepali (नेपाली)' : 'English'}</div>
          <div><strong>Jurisdiction:</strong> ${esc(wardName)}, ${esc(munName)}</div>
          ${f.lat != null ? `<div><strong>Coordinates:</strong> ${f.lat}, ${f.lng} (${esc(f.locationSource)})</div>` : ''}
          ${f.locationLabel ? `<div><strong>Landmark:</strong> ${esc(f.locationLabel)}</div>` : ''}
          <div><strong>Photos attached:</strong> ${selectedFiles.length}</div>
        </div>
        <div class="banner ${f.language === 'ne' ? 'ne-text' : ''}" style="white-space:pre-wrap;">${esc(f.description)}</div>
        <div class="row-between">
          <button type="button" class="btn btn-outline" id="pv-edit">Back to edit</button>
          <button type="button" class="btn btn-primary" id="pv-confirm">Confirm &amp; submit</button>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    modal.querySelector('#pv-close').addEventListener('click', () => modal.remove());
    modal.querySelector('#pv-edit').addEventListener('click', () => modal.remove());
    modal.querySelector('#pv-confirm').addEventListener('click', () => {
      modal.remove();
      executeSubmit();
    });
  });

  document.getElementById('report-form').addEventListener('submit', (e) => {
    e.preventDefault();
    executeSubmit();
  });
}

export async function renderReportNewView(root) {
  root.innerHTML = `
    <div class="narrow-wrap stack-md">
      <div class="page-header">
        <div>
          <h1>Report a civic issue</h1>
          <p class="page-subtitle">Record Nepali voice or type details, select a problem sector, and confirm location.</p>
        </div>
        <a class="btn btn-outline" href="/">Back to dashboard</a>
      </div>
      <div id="composer-mount"></div>
    </div>
  `;
  await mountReportComposer(document.getElementById('composer-mount'));
}
