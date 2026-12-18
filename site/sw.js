/*
 * Blitz static site service worker: caches the Pyodide runtime (versioned URLs on jsdelivr,
 * immutable) so a repeat visit to live.html starts Python from the cache instead of downloading
 * ~15 MB again, and so the landing page's background prefetch (postMessage below) survives
 * navigating away. Only jsdelivr /pyodide/ requests are handled; everything else hits the network.
 */
const CACHE = "blitz-pyodide-v314.0.8-1";
const CORE = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip"];
const warming = new Map();   // url -> Promise (a download already running; no duplicate downloads)

self.addEventListener("install", (event) => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k.startsWith("blitz-pyodide-") && k !== CACHE).map((k) => caches.delete(k)));
    await self.clients.claim();   // control the landing page that just registered us
  })());
});

const cdn = (req) => {
  try { const u = new URL(req.url); return u.origin === "https://cdn.jsdelivr.net" && u.pathname.startsWith("/pyodide/"); }
  catch (_) { return false; }
};

// warm one URL into the cache; the promise is shared so a page request for the same file waits
// for this download instead of starting a second one (single flight)
function warm(url) {
  if (!warming.has(url)) {
    const p = (async () => {
      try {
        const res = await fetch(url);
        if (res.ok && res.type !== "opaque") await caches.open(CACHE).then((c) => c.put(url, res));
      } catch (_) { /* leave it to the next request */ }
    })().finally(() => warming.delete(url));
    warming.set(url, p);
  }
  return warming.get(url);
}

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET" || !cdn(req)) return;
  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const hit = await cache.match(req);
    if (hit) return hit;
    const pending = warming.get(req.url);
    if (pending) {           // a prefetch download is already running: wait, then serve from cache
      await pending.catch(() => {});
      const done = await cache.match(req);
      if (done) return done;
    }
    const res = await fetch(req);
    if (res.ok && res.type !== "opaque") cache.put(req, res.clone()).catch(() => {});
    return res;
  })());
});

// the landing page asks us to prefetch Pyodide in the background; running it here (not in the
// page) keeps the downloads alive across navigation, with waitUntil for the whole batch
self.addEventListener("message", (event) => {
  if (!event.data || event.data.type !== "prefetch") return;
  event.waitUntil((async () => {
    const base = event.data.base;
    try {
      const lock = await (await fetch(base + "pyodide-lock.json")).json();
      const files = new Set(CORE);
      const seen = new Set();
      const add = (name) => {
        if (seen.has(name)) return;
        seen.add(name);
        const p = lock.packages && lock.packages[name];
        if (!p) return;
        if (p.file_name) files.add(p.file_name);
        (p.depends || []).forEach(add);
      };
      add("pytest");
      // the big wasm first: if the visitor clicks through mid-prefetch, the largest file is done
      const ordered = [...files].sort((a, b) => (/\.wasm$/.test(b) ? 1 : 0) - (/\.wasm$/.test(a) ? 1 : 0));
      for (const f of ordered) await warm(base + f);
    } catch (_) { /* live.html downloads what it needs itself */ }
  })());
});
