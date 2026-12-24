const SHELL = "rescue-grid-shell-v1";
const TILES = "rescue-grid-tiles-v1";

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(SHELL)
      .then((cache) => cache.addAll(["/", "/fixtures/replay.json"]))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((key) => key !== SHELL && key !== TILES).map((key) => caches.delete(key))),
      )
      .then(() => self.clients.claim()),
  );
});

function isTile(url) {
  return url.hostname.endsWith("openfreemap.org") || url.hostname.endsWith("openstreetmap.org");
}

function isShell(url) {
  if (url.origin !== self.location.origin) return false;
  if (url.pathname.startsWith("/api") || url.pathname.startsWith("/src") || url.pathname.startsWith("/@")) return false;
  return url.pathname === "/" || url.pathname.startsWith("/fixtures/") || url.pathname.startsWith("/assets/") || url.pathname.startsWith("/node_modules/@fontsource/");
}

async function networkFirst(request) {
  const cache = await caches.open(SHELL);
  try {
    const response = await fetch(request);
    if (response.ok) cache.put(request, response.clone());
    return response;
  } catch {
    const cached = await cache.match(request);
    if (cached) return cached;
    if (request.mode === "navigate") {
      const home = await cache.match("/");
      if (home) return home;
    }
    throw new Error("offline");
  }
}

async function tileCache(request) {
  const cache = await caches.open(TILES);
  const cached = await cache.match(request);
  const network = fetch(request)
    .then((response) => {
      if (response.ok) cache.put(request, response.clone());
      return response;
    })
    .catch(() => cached);
  return cached || network;
}

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  const url = new URL(event.request.url);
  if (isTile(url)) {
    event.respondWith(tileCache(event.request));
    return;
  }
  if (isShell(url)) event.respondWith(networkFirst(event.request));
});
