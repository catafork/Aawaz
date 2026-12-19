import { IS_STATIC_PREVIEW, api, apiUrl } from './api.js';
import { notify, showToast, state } from './state.js';

const DB_NAME = 'aawaz-offline';
const DB_VERSION = 1;
const SYNC_TAG = 'aawaz-sync';

function openDb() {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') {
      reject(new Error('IndexedDB unavailable'));
      return;
    }
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains('queue')) db.createObjectStore('queue', { keyPath: 'id' });
      if (!db.objectStoreNames.contains('meta')) db.createObjectStore('meta', { keyPath: 'key' });
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

function txDone(tx) {
  return new Promise((resolve, reject) => {
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error);
  });
}

function reqWrap(req) {
  return new Promise((resolve, reject) => {
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export async function loadOutbox() {
  try {
    const db = await openDb();
    const tx = db.transaction('queue', 'readonly');
    const all = await reqWrap(tx.objectStore('queue').getAll());
    state.outbox = all.sort((a, b) => (b.createdAt || 0) - (a.createdAt || 0));
    notify();
  } catch {
    state.outbox = [];
  }
}

export async function requestPersistentStorage() {
  if (typeof navigator === 'undefined' || !navigator.storage?.persist) {
    return { supported: false, persisted: false };
  }
  try {
    const already = navigator.storage.persisted ? await navigator.storage.persisted() : false;
    if (already) return { supported: true, persisted: true };
    const persisted = await navigator.storage.persist();
    return { supported: true, persisted };
  } catch {
    return { supported: true, persisted: false };
  }
}

export async function enqueueOfflineReport(id, fields, files) {
  await requestPersistentStorage();
  const images = await Promise.all(
    (files || []).map(async (file) => ({
      name: file.name,
      type: file.type,
      blob: file,
    })),
  );
  const item = {
    id,
    fields,
    images,
    status: 'pending',
    attempts: 0,
    lastError: null,
    createdAt: Date.now(),
    updatedAt: Date.now(),
  };
  const db = await openDb();
  const tx = db.transaction('queue', 'readwrite');
  tx.objectStore('queue').put(item);
  await txDone(tx);
  await loadOutbox();

  if ('serviceWorker' in navigator && 'SyncManager' in window) {
    try {
      const reg = await navigator.serviceWorker.ready;
      await reg.sync.register(SYNC_TAG);
    } catch {
      /* background sync optional */
    }
  }
}

export async function discardOutboxItem(id) {
  const db = await openDb();
  const tx = db.transaction('queue', 'readwrite');
  tx.objectStore('queue').delete(id);
  await txDone(tx);
  await loadOutbox();
}

function buildFormData(item) {
  const form = new FormData();
  const f = item.fields || {};
  form.append('clientReportId', item.id);
  form.append('description', f.description || '');
  form.append('language', f.language || 'en');
  if (f.category) form.append('category', f.category);
  form.append('municipalityId', String(f.municipalityId));
  form.append('wardId', String(f.wardId));
  if (f.lat != null && f.lng != null) {
    form.append('lat', String(f.lat));
    form.append('lng', String(f.lng));
    form.append('locationSource', f.locationSource || 'gps');
    if (f.locationAccuracyM != null) form.append('locationAccuracyM', String(f.locationAccuracyM));
    if (f.locationLabel) form.append('locationLabel', f.locationLabel);
  }
  (item.images || []).forEach((img, index) => {
    const blob = img.blob instanceof Blob ? img.blob : new Blob([img.blob], { type: img.type || 'image/jpeg' });
    form.append('images', blob, img.name || `photo-${index + 1}.jpg`);
  });
  return form;
}

export async function syncOutboxNow() {
  if (!navigator.onLine) {
    showToast('Still offline — queued reports will upload once connected.', 'error');
    return;
  }
  const db = await openDb();
  const txRead = db.transaction('queue', 'readonly');
  const items = await reqWrap(txRead.objectStore('queue').getAll());
  const due = items.filter((it) => it.status === 'pending' || it.status === 'failed');
  let syncedCount = 0;

  for (const item of due) {
    const claiming = { ...item, status: 'uploading', updatedAt: Date.now() };
    const txClaim = db.transaction('queue', 'readwrite');
    txClaim.objectStore('queue').put(claiming);
    await txDone(txClaim);
    await loadOutbox();

    try {
      const res = await fetch(apiUrl('/api/reports'), {
        method: 'POST',
        body: buildFormData(item),
        credentials: IS_STATIC_PREVIEW ? 'include' : 'same-origin',
      });
      const body = await res.json().catch(() => null);
      const txDonePut = db.transaction('queue', 'readwrite');
      if (res.ok) {
        txDonePut.objectStore('queue').put({
          ...claiming,
          status: 'synced',
          serverReportId: body?.report?.id || null,
          syncedAt: Date.now(),
          updatedAt: Date.now(),
          attempts: (item.attempts || 0) + 1,
          lastError: null,
        });
        syncedCount += 1;
      } else {
        txDonePut.objectStore('queue').put({
          ...claiming,
          status: res.status >= 500 ? 'pending' : 'failed',
          attempts: (item.attempts || 0) + 1,
          lastError: body?.error?.message || `Upload failed (${res.status}).`,
          updatedAt: Date.now(),
        });
      }
      await txDone(txDonePut);
    } catch {
      const txFail = db.transaction('queue', 'readwrite');
      txFail.objectStore('queue').put({
        ...claiming,
        status: 'pending',
        attempts: (item.attempts || 0) + 1,
        lastError: 'Waiting for connection.',
        updatedAt: Date.now(),
      });
      await txDone(txFail);
    }
  }

  await loadOutbox();
  if (syncedCount > 0) {
    showToast(`Uploaded ${syncedCount} queued report${syncedCount === 1 ? '' : 's'}.`, 'ok');
  }
}

export async function getLocationBundleCached() {
  if (state.locationBundle) return state.locationBundle;

  try {
    const db = await openDb();
    const tx = db.transaction('meta', 'readonly');
    const rec = await reqWrap(tx.objectStore('meta').get('locationBundle'));
    if (rec?.value && Date.now() - (rec.savedAt || 0) < 7 * 86400_000) {
      state.locationBundle = rec.value;
      return state.locationBundle;
    }
  } catch {
    /* ignore cache read error */
  }

  const fresh = await api('/api/locations/bundle');
  state.locationBundle = fresh;
  try {
    const db = await openDb();
    const tx = db.transaction('meta', 'readwrite');
    tx.objectStore('meta').put({ key: 'locationBundle', value: fresh, savedAt: Date.now() });
    await txDone(tx);
  } catch {
    /* ignore cache write error */
  }
  return fresh;
}

export function initOfflineAndPwa(onNavigate) {
  window.addEventListener('online', () => {
    state.online = true;
    notify();
    syncOutboxNow().catch(() => {});
  });
  window.addEventListener('offline', () => {
    state.online = false;
    notify();
  });

  if (!IS_STATIC_PREVIEW && 'serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js').catch(() => {});
    navigator.serviceWorker.addEventListener('message', (event) => {
      if (event.data?.type === 'aawaz:queue-updated') {
        loadOutbox().catch(() => {});
      } else if (event.data?.type === 'aawaz:navigate' && event.data.url && onNavigate) {
        onNavigate(event.data.url);
      }
    });
  }

  loadOutbox().catch(() => {});
}
