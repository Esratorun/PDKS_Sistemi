const CACHE_NAME = 'pdks-cache-v1';
const urlsToCache = [
  '/',
  '/static/manifest.json'
];

// Kurulum aşaması: Temel dosyaları önbelleğe al
self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(cache => {
        return cache.addAll(urlsToCache);
      })
  );
});

// Fetch aşaması: İnternet kopsa bile cache'den yanıt ver
self.addEventListener('fetch', event => {
  event.respondWith(
    caches.match(event.request)
      .then(response => {
        if (response) {
          return response; // Cache'de varsa onu döndür
        }
        return fetch(event.request); // Yoksa ağdan çek
      })
  );
});