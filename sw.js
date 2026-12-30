// Stockory: lets the site be installed on phones and open even with a weak connection.
// Always tries the network first, so players get the newest prices and features.
const CACHE = 'stockory-v1';
self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(['/', '/index.html', '/prices.json'])).catch(() => {}));
  self.skipWaiting();
});
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin) return;
  e.respondWith(
    fetch(e.request).then(r => {
      if (r.ok) { const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); }
      // If prices can't be fetched right now, use the last ones this browser got
      if (!r.ok && url.pathname === '/prices.json') return caches.match('/prices.json').then(m => m || r);
      return r;
    }).catch(() => caches.match(e.request).then(m => m || caches.match('/index.html')))
  );
});
