const CACHE_NAME = 'bharat-intraday-ai-shell-v2';
const APP_BASE = '/Bharat-Intraday-AI/';
const APP_SHELL = [APP_BASE, APP_BASE + 'index.html', APP_BASE + 'manifest.webmanifest', APP_BASE + 'icons/app-icon.svg'];

self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(APP_SHELL)));
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter(key => key.startsWith('bharat-intraday-ai-') && key !== CACHE_NAME).map(key => caches.delete(key)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', event => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin) return;
  // Never cache API responses, credentials, sessions or private user data.
  if (url.pathname.includes('/api/')) return;
  if (request.mode === 'navigate') {
    event.respondWith(fetch(request).then(response => {
      if (response.ok) caches.open(CACHE_NAME).then(cache => cache.put(APP_BASE, response.clone()));
      return response;
    }).catch(async () => (await caches.match(APP_BASE)) || Response.error()));
    return;
  }
  if (url.pathname.startsWith(APP_BASE)) {
    event.respondWith(caches.match(request).then(cached => cached || fetch(request).then(response => {
      if (response.ok) caches.open(CACHE_NAME).then(cache => cache.put(request, response.clone()));
      return response;
    })));
  }
});