/* Aawaz service worker — app shell precache, static asset cache, offline navigation fallback,
 * and Background Sync for the offline report outbox stored in IndexedDB.
 * API responses are never cached. Uploads are cached read-through for offline viewing.
 */
const SHELL_CACHE = 'aawaz-shell-v4';
const ASSET_CACHE = 'aawaz-assets-v4';
const MEDIA_CACHE = 'aawaz-media-v4';
const CURRENT_CACHES = new Set([SHELL_CACHE, ASSET_CACHE, MEDIA_CACHE]);

const SHELL_URLS = [
  '/',
  '/index.html',
  '/manifest.webmanifest',
  '/favicon.svg',
  '/icons/icon-192.png',
  '/icons/icon-512.png',
  '/icons/icon-maskable-512.png',
  '/icons/apple-touch-icon.png',
  '/static/css/styles.css',
  '/static/vendor/leaflet/leaflet.css',
  '/static/vendor/leaflet/leaflet.js',
  '/static/js/app.js',
];

const OFFLINE_QUEUE_DB = 'aawaz-offline';
const OFFLINE_QUEUE_VERSION = 1;
const SYNC_TAG = 'aawaz-sync';

self.addEventListener('install', (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(SHELL_CACHE);
      await Promise.allSettled(SHELL_URLS.map((url) => cache.add(new Request(url, { cache: 'reload' }))));
      await self.skipWaiting();
    })(),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys();
      await Promise.all(keys.filter((k) => !CURRENT_CACHES.has(k)).map((k) => caches.delete(k)));
      if (self.registration.navigationPreload) {
        try {
          await self.registration.navigationPreload.enable();
        } catch {
          /* not fatal */
        }
      }
      await self.clients.claim();
    })(),
  );
});

function isStaticAsset(url) {
  return (
    url.pathname.startsWith('/static/') ||
    url.pathname.startsWith('/icons/') ||
    /\.(?:js|css|woff2?|ttf|png|svg|webp|ico)$/i.test(url.pathname)
  );
}

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith('/api/')) return;

  if (request.mode === 'navigate') {
    event.respondWith(
      (async () => {
        try {
          const preloaded = await event.preloadResponse;
          const response = preloaded || (await fetch(request));
          if (response && response.ok) {
            const cache = await caches.open(SHELL_CACHE);
            cache.put('/index.html', response.clone()).catch(() => {});
          }
          return response;
        } catch {
          const cache = await caches.open(SHELL_CACHE);
          const cached = (await cache.match('/index.html')) || (await cache.match('/')) || (await caches.match('/index.html'));
          return (
            cached ||
            new Response(
              '<!doctype html><meta charset="utf-8"><title>Aawaz — offline</title><body style="font-family:system-ui;padding:2rem;background:#f4efe6;color:#14212e"><h1>Aawaz is offline</h1><p>Open this page once while connected to store the app on this device.</p></body>',
              { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } },
            )
          );
        }
      })(),
    );
    return;
  }

  if (url.pathname.startsWith('/uploads/')) {
    event.respondWith(
      (async () => {
        const cache = await caches.open(MEDIA_CACHE);
        const cached = await cache.match(request);
        if (cached) return cached;
        try {
          const response = await fetch(request);
          if (response.ok && response.status === 200) cache.put(request, response.clone()).catch(() => {});
          return response;
        } catch {
          return new Response('', { status: 504, statusText: 'Offline' });
        }
      })(),
    );
    return;
  }

  if (isStaticAsset(url)) {
    event.respondWith(
      (async () => {
        const cache = await caches.open(ASSET_CACHE);
        try {
          const response = await fetch(request);
          if (response.ok) cache.put(request, response.clone()).catch(() => {});
          return response;
        } catch {
          const cached = await cache.match(request);
          if (cached) return cached;
          const shell = await caches.open(SHELL_CACHE);
          const fallback = await shell.match(request, { ignoreSearch: true });
          return fallback || new Response('', { status: 504, statusText: 'Offline' });
        }
      })(),
    );
  }
});

function openOfflineDb() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(OFFLINE_QUEUE_DB, OFFLINE_QUEUE_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains('queue')) db.createObjectStore('queue', { keyPath: 'id' });
      if (!db.objectStoreNames.contains('meta')) db.createObjectStore('meta', { keyPath: 'key' });
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

function idbRequest(req) {
  return new Promise((resolve, reject) => {
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function idbGetAll(db, store) {
  const tx = db.transaction(store, 'readonly');
  return idbRequest(tx.objectStore(store).getAll());
}

async function idbPut(db, store, value) {
  const tx = db.transaction(store, 'readwrite');
  await idbRequest(tx.objectStore(store).put(value));
  await new Promise((resolve, reject) => {
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error);
  });
}

async function notifyClients() {
  const clients = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
  for (const client of clients) client.postMessage({ type: 'aawaz:queue-updated' });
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

async function syncQueue() {
  if (!self.navigator.onLine) throw new Error('offline');
  let db;
  try {
    db = await openOfflineDb();
  } catch {
    return;
  }
  const items = await idbGetAll(db, 'queue');
  const now = Date.now();
  const due = items.filter(
    (it) => (it.status === 'pending' || it.status === 'failed') && !(it.status === 'uploading' && now - (it.updatedAt || 0) < 120000),
  );
  let retryableFailure = false;

  for (const item of due) {
    const claimed = { ...item, status: 'uploading', updatedAt: Date.now() };
    await idbPut(db, 'queue', claimed);
    await notifyClients();
    try {
      const response = await fetch('/api/reports', {
        method: 'POST',
        body: buildFormData(item),
        credentials: 'same-origin',
        headers: { 'X-Aawaz-Sync': 'background' },
      });
      let body = null;
      try {
        body = await response.json();
      } catch {
        body = null;
      }
      if (response.ok) {
        await idbPut(db, 'queue', {
          ...claimed,
          status: 'synced',
          serverReportId: body && body.report ? body.report.id : null,
          syncedAt: Date.now(),
          updatedAt: Date.now(),
          attempts: (item.attempts || 0) + 1,
          lastError: null,
        });
      } else if (response.status >= 500) {
        await idbPut(db, 'queue', {
          ...claimed,
          status: 'pending',
          attempts: (item.attempts || 0) + 1,
          lastError: 'The server is unavailable right now. We will retry automatically.',
          updatedAt: Date.now(),
        });
        retryableFailure = true;
      } else {
        const message = body && body.error && body.error.message ? body.error.message : `Upload was rejected (${response.status}).`;
        const code = body && body.error && body.error.code ? body.error.code : 'upload_failed';
        await idbPut(db, 'queue', {
          ...claimed,
          status: 'failed',
          attempts: (item.attempts || 0) + 1,
          lastError: message,
          errorCode: code,
          updatedAt: Date.now(),
        });
      }
    } catch {
      await idbPut(db, 'queue', {
        ...claimed,
        status: 'pending',
        attempts: (item.attempts || 0) + 1,
        lastError: 'Waiting for a connection. We will retry automatically.',
        updatedAt: Date.now(),
      });
      retryableFailure = true;
    }
    await notifyClients();
  }

  if (retryableFailure) throw new Error('retry-later');
}

self.addEventListener('sync', (event) => {
  if (event.tag === SYNC_TAG) event.waitUntil(syncQueue());
});

self.addEventListener('message', (event) => {
  const data = event.data || {};
  if (data.type === 'SKIP_WAITING') self.skipWaiting();
  if (data.type === 'SYNC_NOW') event.waitUntil(syncQueue().catch(() => {}));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const target = (event.notification.data && event.notification.data.url) || '/';
  event.waitUntil(
    (async () => {
      const all = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
      for (const client of all) {
        if ('focus' in client) {
          client.postMessage({ type: 'aawaz:navigate', url: target });
          return client.focus();
        }
      }
      return self.clients.openWindow(target);
    })(),
  );
});
