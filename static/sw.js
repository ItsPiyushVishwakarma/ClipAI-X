// ClipAi-X service worker — lets phones "install" the app. Always uses the live server (no offline cache).
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", () => {});
