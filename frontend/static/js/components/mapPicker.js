/* global L */

let iconConfigured = false;

function ensureLeafletIcons() {
  if (iconConfigured || typeof L === 'undefined') return;
  L.Icon.Default.imagePath = new URL('../../vendor/leaflet/images/', import.meta.url).href;
  iconConfigured = true;
}

export function createLocationPickerMap(containerId, { lat = 27.7172, lng = 85.324, zoom = 13, hasPin = false, onPick } = {}) {
  if (typeof L === 'undefined') return null;
  ensureLeafletIcons();
  const el = document.getElementById(containerId);
  if (!el) return null;

  const map = L.map(el).setView([lat, lng], zoom);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution: '&copy; OpenStreetMap contributors',
  }).addTo(map);

  let marker = hasPin ? L.marker([lat, lng], { draggable: Boolean(onPick) }).addTo(map) : null;

  const setPin = (newLat, newLng, pan = true) => {
    if (!marker) {
      marker = L.marker([newLat, newLng], { draggable: Boolean(onPick) }).addTo(map);
      if (onPick) {
        marker.on('dragend', () => {
          const pos = marker.getLatLng();
          onPick(pos.lat, pos.lng);
        });
      }
    } else {
      marker.setLatLng([newLat, newLng]);
    }
    if (pan) map.setView([newLat, newLng], Math.max(map.getZoom(), 15));
  };

  if (marker && onPick) {
    marker.on('dragend', () => {
      const pos = marker.getLatLng();
      onPick(pos.lat, pos.lng);
    });
  }

  if (onPick) {
    map.on('click', (e) => {
      setPin(e.latlng.lat, e.latlng.lng, false);
      onPick(e.latlng.lat, e.latlng.lng);
    });
  }

  return {
    map,
    setPin,
    centerOn(cLat, cLng, cZoom = 13) {
      map.setView([cLat, cLng], cZoom);
    },
    destroy() {
      map.remove();
    },
  };
}

export function createReportsMap(containerId, items, { esc }) {
  if (typeof L === 'undefined') return null;
  ensureLeafletIcons();
  const el = document.getElementById(containerId);
  if (!el) return null;

  const pinned = items.filter((r) => r.lat != null && r.lng != null);
  const center = pinned.length ? [pinned[0].lat, pinned[0].lng] : [27.7172, 85.324];
  const map = L.map(el).setView(center, pinned.length ? 12 : 7);

  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution: '&copy; OpenStreetMap contributors',
  }).addTo(map);

  const sevColor = { low: '#1f6e4a', medium: '#e08b1f', high: '#d9531e', critical: '#c8372d' };
  const bounds = [];

  for (const r of pinned) {
    bounds.push([r.lat, r.lng]);
    const color = sevColor[r.severity] || '#132a3e';
    const circle = L.circleMarker([r.lat, r.lng], {
      radius: 8,
      color: '#ffffff',
      weight: 2,
      fillColor: color,
      fillOpacity: 0.92,
    }).addTo(map);

    circle.bindPopup(`
      <div style="min-width:190px;">
        <strong>${esc(r.id)}</strong> · ${esc(r.severity.toUpperCase())}<br/>
        <span>${esc(r.summary || r.description.slice(0, 90))}</span><br/>
        <small>Ward ${r.wardNumber}, ${esc(r.municipalityName)}</small><br/>
        <a href="/reports/${esc(r.id)}" style="color:#c8372d;font-weight:600;">Open report →</a>
      </div>
    `);
  }

  if (bounds.length > 1) {
    map.fitBounds(bounds, { padding: [28, 28], maxZoom: 14 });
  }

  return map;
}
