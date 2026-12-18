/*
 * Blitz static-site replay layer.
 *
 * The static site has no backend. This script answers the page's /api/*
 * requests from recorded files in replays/ — real Blitz runs captured by
 * scripts/record_replays.py — and streams the recorded events back at their
 * real timing. The UI code is the same as the live app's.
 */
(function () {
  "use strict";
  const realFetch = window.fetch.bind(window);
  const page = document.documentElement.dataset.page; // "landing" | "demo"

  let indexPromise = null;
  const replayCache = {};
  const loadIndex = () => (indexPromise ||= realFetch("replays/index.json").then((r) => r.json()));
  const loadReplay = (id) => (replayCache[id] ||= realFetch(`replays/${encodeURIComponent(id)}.json`).then((r) => r.json()));

  const json = (obj, status = 200) =>
    new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json" } });

  async function currentId() {
    const idx = await loadIndex();
    const wanted = new URLSearchParams(location.search).get("example");
    const ex = idx.examples.find((e) => e.id === wanted) || idx.examples.find((e) => e.default) || idx.examples[0];
    return ex.id;
  }

  // ---- SSE playback ------------------------------------------------------
  const active = new Set(); // streams currently playing
  function cancelAll() {
    for (const s of active) s.stop();
    active.clear();
  }
  function sse(events) {
    const enc = new TextEncoder();
    let timers = [];
    let closed = false;
    let handle;
    const body = new ReadableStream({
      start(controller) {
        const close = () => {
          if (closed) return;
          closed = true;
          timers.forEach(clearTimeout);
          active.delete(handle);
          try { controller.close(); } catch (_) { /* already closed */ }
        };
        handle = { stop: close };
        active.add(handle);
        if (!events.length) return close();
        events.forEach((e, i) => {
          timers.push(setTimeout(() => {
            if (closed) return;
            controller.enqueue(enc.encode("data: " + JSON.stringify(e.event) + "\n\n"));
            if (i === events.length - 1) close();
          }, e.t));
        });
      },
      cancel() { if (handle) handle.stop(); },
    });
    return new Response(body, { headers: { "Content-Type": "text/event-stream" } });
  }

  // ---- fake /api ----------------------------------------------------------
  window.fetch = async function (input, init) {
    const url = new URL(typeof input === "string" ? input : input.url, location.href);
    if (url.origin !== location.origin || !url.pathname.startsWith("/api/")) return realFetch(input, init);
    const idx = await loadIndex();
    switch (url.pathname) {
      case "/api/examples":
        return json({ examples: idx.examples });
      case "/api/sandbox":
        return json(idx.sandbox || { sandboxed: null });
      case "/api/ai-status":
        return json({ enabled: true, message: null });
      case "/api/stats": {
        const s = idx.examples.map((e) => e.summary);
        if (!s.length) return json({ runs: 0, mutants_tested: null, tests_verified: null, avg_run_seconds: null });
        return json({
          runs: s.length,
          mutants_tested: s.reduce((a, x) => a + x.mutants, 0),
          tests_verified: s.reduce((a, x) => a + x.tests_verified, 0),
          avg_run_seconds: Math.round(s.reduce((a, x) => a + x.run_ms, 0) / s.length / 100) / 10,
        });
      }
      case "/api/run/stream":
        return sse((await loadReplay(await currentId())).run);
      case "/api/fix/stream":
        return sse((await loadReplay(await currentId())).fix);
      case "/api/race/stream": {
        const rep = await loadReplay(await currentId());
        if (rep.race) return sse(rep.race);
        return sse([{ t: 0, event: { type: "error", error: "No race was recorded for this example — try Password checker." } }]);
      }
      default:
        return json({ error: "Not available in the static demo." }, 404);
    }
  };

  if (page !== "demo") return;

  // ---- demo autoplay: run, then write missing tests ----------------------
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  let generation = 0;

  async function until(cond, gen, timeoutMs = 120000) {
    const t0 = Date.now();
    while (!cond()) {
      if (gen !== generation || Date.now() - t0 > timeoutMs) return false;
      await wait(100);
    }
    return gen === generation;
  }

  async function updateBanner() {
    const idx = await loadIndex();
    const ex = idx.examples.find((e) => e.id === (new URLSearchParams(location.search).get("example"))) ||
               idx.examples.find((e) => e.default) || idx.examples[0];
    const el = document.getElementById("replay-date");
    if (el && ex) {
      el.textContent = new Date(ex.recorded_at).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
    }
    const live = document.getElementById("run-live");
    if (live && ex) live.href = `live.html?example=${encodeURIComponent(ex.id)}&run=1`;   // same example, live
  }

  // tiny status check: is the free demo AI paused (cap reached)? Say so on the "Run it live" button.
  async function liveStatus() {
    const btn = document.getElementById("run-live"), note = document.getElementById("run-live-status");
    if (!btn) return;
    let d = null;
    try { const r = await realFetch("/api/demo-ai", { cache: "no-store" }); d = r.ok ? await r.json() : null; } catch (_) { d = null; }
    const when = (iso) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    if (d && d.enabled && d.paused && d.paused_until) {
      btn.textContent = `Live AI paused until ${when(d.paused_until)} · run the check live →`;
      if (note) note.textContent = "The live page still runs your tests in the browser; AI test writing uses this recorded run's replies until then.";
    } else if (d && d.enabled) {
      btn.textContent = "Run it live →";
      if (note) note.textContent = `Free demo AI: on (${d.remaining_day ?? "?"} calls left today)`;
    } else {
      btn.textContent = "Run the check live →";
      if (note) note.textContent = "Free demo AI is off on this host: the live check needs no key; AI test writing uses recorded replies or your own key.";
    }
  }

  async function play() {
    const gen = ++generation;
    cancelAll();
    updateBanner();
    const run = document.getElementById("run");
    const fix = document.getElementById("fix");
    const timing = document.getElementById("timing");
    // let any cancelled stream finish its cleanup in the app
    if (!(await until(() => !run.disabled && !fix.disabled, gen, 5000))) return;
    run.click();
    const finished = await until(
      () => !run.disabled && timing.textContent.startsWith("Mutation run:"), gen);
    if (!finished) return;
    await wait(1200);
    if (gen !== generation) return;
    if (getComputedStyle(fix).display !== "none") fix.click();
  }
  window.BlitzReplay = { play };

  document.addEventListener("click", (e) => {
    if (e.target.closest(".ex-card")) setTimeout(play, 0); // app's own handler has switched example
    if (e.target.closest("#replay-again")) play();
  });

  // replay.js runs in <head>: check once the banner exists, then every minute
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", liveStatus);
  else liveStatus();
  setInterval(liveStatus, 60000);
  // first play once the example cards are in
  (async () => {
    await until(() => document.querySelector(".ex-card.active"), generation, 15000);
    await wait(500);
    play();
  })();
})();
