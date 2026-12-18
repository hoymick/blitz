/*
 * Registers the service worker on every site page. On the landing page it also asks the worker to
 * prefetch the Pyodide runtime in the background (the same files live-worker.js loads), so that by
 * the time a visitor clicks through to live.html the Python download is already done or well under
 * way. The prefetch runs inside the service worker, so it survives navigating to live.html, and a
 * live-page request for a file still downloading waits for that download instead of starting a
 * second one. Nothing is shown here: the landing page stays quiet; live.html shows the real MB / %.
 */
(function () {
  "use strict";
  if (!("serviceWorker" in navigator)) return;
  navigator.serviceWorker.register("sw.js").catch(() => null);

  const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
  if (document.documentElement.dataset.page !== "landing") return;

  async function prefetch() {
    try {
      // wait for the SW to control this page (first visit: registration -> activation -> claim)
      for (let i = 0; i < 25 && !navigator.serviceWorker.controller; i++) {
        await navigator.serviceWorker.ready.catch(() => {});
        await new Promise((r) => setTimeout(r, 200));
      }
      const ctl = navigator.serviceWorker.controller;
      if (ctl) { ctl.postMessage({ type: "prefetch", base: PYODIDE }); return; }
      // no controller (SW blocked or failed): plain fetches still warm the HTTP cache
      const core = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip"];
      await Promise.allSettled(core.map((f) => fetch(PYODIDE + f, { cache: "force-cache" })));
    } catch (_) { /* live.html will download it itself */ }
  }

  const start = () => setTimeout(prefetch, 1200);
  if (document.readyState === "complete") start();
  else window.addEventListener("load", start);
})();
