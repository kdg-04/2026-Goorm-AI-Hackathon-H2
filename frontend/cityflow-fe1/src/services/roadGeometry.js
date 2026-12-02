const API_BASE = import.meta.env.VITE_API_BASE || '';
const cache = new Map();
const pending = new Map();
const OFFSET_M = 50;

function offsetCoord(lat, lng, bearingDeg, distM) {
  const R = 6371000;
  const br = (bearingDeg * Math.PI) / 180;
  const lat1 = (lat * Math.PI) / 180;
  const lng1 = (lng * Math.PI) / 180;
  const d = distM / R;
  const lat2 = Math.asin(
    Math.sin(lat1) * Math.cos(d) + Math.cos(lat1) * Math.sin(d) * Math.cos(br)
  );
  const lng2 =
    lng1 +
    Math.atan2(
      Math.sin(br) * Math.sin(d) * Math.cos(lat1),
      Math.cos(d) - Math.sin(lat1) * Math.sin(lat2)
    );
  return [(lat2 * 180) / Math.PI, (lng2 * 180) / Math.PI];
}

function makeFallbackLine(lat, lng) {
  const [latA, lngA] = offsetCoord(lat, lng, 45, OFFSET_M);
  const [latB, lngB] = offsetCoord(lat, lng, 225, OFFSET_M);
  return [
    [lngB, latB],
    [lng, lat],
    [lngA, latA],
  ];
}

export function getCached(lat, lng) {
  return cache.get(`${lat.toFixed(6)},${lng.toFixed(6)}`) || null;
}

export function getLine(lat, lng) {
  return getCached(lat, lng) || makeFallbackLine(lat, lng);
}

async function fetchRoadGeometry(lat, lng) {
  const key = `${lat.toFixed(6)},${lng.toFixed(6)}`;
  if (cache.has(key)) return cache.get(key);
  if (pending.has(key)) return pending.get(key);

  const url = `${API_BASE}/api/v1/map/road-geometry?lat=${lat.toFixed(6)}&lng=${lng.toFixed(6)}`;

  const promise = fetch(url)
    .then((r) => r.json())
    .then((data) => {
      pending.delete(key);
      if (data.coordinates && data.coordinates.length > 0) {
        cache.set(key, data.coordinates);
        return data.coordinates;
      }
      const fb = makeFallbackLine(lat, lng);
      cache.set(key, fb);
      return fb;
    })
    .catch(() => {
      pending.delete(key);
      const fb = makeFallbackLine(lat, lng);
      cache.set(key, fb);
      return fb;
    });

  pending.set(key, promise);
  return promise;
}

export async function fetchBatchRoadGeometry(items, concurrency = 10) {
  const results = new Map();
  const toFetch = [];

  items.forEach((c) => {
    if (c.lat == null || c.lng == null) return;
    const cached = getCached(c.lat, c.lng);
    if (cached) {
      results.set(c.id, cached);
    } else {
      toFetch.push(c);
    }
  });

  for (let i = 0; i < toFetch.length; i += concurrency) {
    const batch = toFetch.slice(i, i + concurrency);
    await Promise.allSettled(
      batch.map((c) =>
        fetchRoadGeometry(c.lat, c.lng).then((coords) =>
          results.set(c.id, coords)
        )
      )
    );
  }

  return results;
}
