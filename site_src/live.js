/*
 * Blitz "Live in your browser": no server, no shared key, no cost to us.
 *
 * Answers the app's /api/* requests inside the page:
 *  - mutation testing runs in a Web Worker with Pyodide (Python in WebAssembly) + pytest,
 *    using Blitz's own Python modules (mutator, security, prompts, verification rules);
 *  - AI steps (smart mutants, the test-writing swarm) are optional: the user pastes their own
 *    Fireworks key, which stays in this page's memory and is sent only to api.fireworks.ai.
 * Event formats are the same as the local app's, so the UI code is unchanged.
 */
(function () {
  "use strict";
  const realFetch = window.fetch.bind(window);
  const FIREWORKS = "https://api.fireworks.ai/inference/v1/chat/completions";
  const MAX_BYTES = 20 * 1024;
  const MAX_MUTANTS = 40;
  const RUN_TIMEOUT_MS = 8000;      // one pytest run (an infinite loop -> worker restarted -> "timeout")
  const INIT_TIMEOUT_MS = 180000;   // first load of Pyodide + pytest
  const AI_CONCURRENCY = 8;

  const live = (window.BlitzLive = { key: null, model: "auto", language: "python", exampleId: null, lastRun: null,
                                     demo: { enabled: false }, gen: 0 });
  // A new Run supersedes the previous one (app.html calls this on every Run click): its swarm
  // makes no further AI calls or verifications, emits nothing, and its stream closes at once.
  const cancelWaiters = new Set();
  window.BlitzCancel = () => {
    live.gen++;
    for (const r of cancelWaiters) r();
    cancelWaiters.clear();
  };
  const cancelled = () => new Promise((r) => cancelWaiters.add(r));
  const LIVE_EXAMPLE = { python: "vote", typescript: "checkout", rust: "ratelimit" };   // bundled example per language
  const DEMO_URL = "/api/demo-ai";
  const DEMO_BUSY = "Free demo AI is busy right now — the Python check still runs; try again later or use your own key.";
  const RECORDED_NOTE = "Recorded run — free demo AI is busy, live check still runs. The AI replies below were " +
    "recorded earlier for this same example; each test is verified live in your browser.";
  const DEMO_TIMEOUT_MS = 15000;     // no reply from the demo AI within 15 s -> recorded replies
  // demo-key status: fetched once at load; /api/ai-status and the auto-started run both wait for
  // it, so the app knows whether AI is enabled before the (instant) precomputed run finishes
  const demoStatusP = realFetch(DEMO_URL).then((r) => (r.ok ? r.json() : { enabled: false }))
    .catch(() => ({ enabled: false }))
    .then((d) => { live.demo = d || { enabled: false }; return d; });
  const fmtTime = (iso) => { try { return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }); } catch (_) { return ""; } };
  function markDemoBusy(pausedUntil) {
    live.demo.busy = true;
    if (pausedUntil) live.demo.paused_until = pausedUntil;
    const badge = document.getElementById("live-demo-badge");
    if (badge) {
      badge.textContent = live.demo.paused_until
        ? `Live AI paused until ${fmtTime(live.demo.paused_until)} — recorded AI replies, live check`
        : "Free demo AI: busy — recorded AI replies, live check";
      badge.style.color = "#92400E"; badge.style.borderColor = "#FDE68A"; badge.style.background = "#FFFBEB";
    }
  }
  // recorded AI replies for a bundled example (replays/<id>.json), keyed by line + before + after
  const recordedCache = {};
  function recordedFor(exampleId) {
    return (recordedCache[exampleId] ||= realFetch(`replays/${encodeURIComponent(exampleId)}.json`)
      .then((r) => (r.ok ? r.json() : null)).catch(() => null)
      .then((rep) => {
        const map = new Map();
        for (const e of (rep && rep.fix) || []) {
          const r = e.event && e.event.type === "result" ? e.event.result : null;
          if (r && r.verified && r.test_code) map.set(`${r.line}|${String(r.before).trim()}|${String(r.after).trim()}`, r);
        }
        return { map, recorded_at: rep && rep.recorded_at };
      }));
  }
  async function recordedChat(exampleId, m, step) {
    const { map } = await recordedFor(exampleId);
    const r = map.get(`${m.line}|${String(m.before).trim()}|${String(m.after).trim()}`);
    if (!r) {
      const err = new Error("no recorded AI reply for this bug (recorded runs cover the bundled examples' rule-based bugs)");
      err.noRecording = true;
      throw err;
    }
    // pace like a live call so the swarm stays readable (recorded duration, capped at 1.5 s)
    await new Promise((res) => setTimeout(res, Math.min(1500, Math.max(300, (r.ms || 800) / 4))));
    const reply = `REASON: ${r.reason || "Recorded reply."}\n\n\`\`\`python\n${r.test_code}\n\`\`\``;
    return [reply, { step, group: "swarm", requested_model: "auto", model: `${r.model_used || "auto"} (recorded)`,
      ms: r.ms || null, tokens: { prompt: null, completion: null, total: null }, tokens_per_second: null,
      temperature: null, note: "recorded run — free demo AI busy" }];
  }

  // ---- worker with per-call timeouts ------------------------------------------------
  let worker = null, ready = null, seq = 0, pythonReadyFlag = false;
  const pending = new Map();
  let chain = Promise.resolve();

  // a ticking progress line: never a silent screen while Python loads
  const progressState = { text: "Loading Python…", t0: performance.now(), ready: false, pct: 0, timer: null };
  function setProgress(text) {
    progressState.text = text;
    const el = document.getElementById("live-progress");
    if (el) el.textContent = progressState.ready ? text
      : `${text} · ${Math.round((performance.now() - progressState.t0) / 1000)} s`;
  }
  live.setProgress = setProgress;
  const pyPct = () => (pythonReadyFlag ? "ready" : `${progressState.pct || 0}%`);
  function startTicker() {
    progressState.t0 = performance.now();
    progressState.ready = false;
    clearInterval(progressState.timer);
    progressState.timer = setInterval(() => { if (!progressState.ready) setProgress(progressState.text); }, 1000);
  }
  function startWorker() {
    worker = new Worker("live-worker.js", { type: "module" });
    startTicker();
    setProgress("Starting Python in your browser…");
    worker.onmessage = (e) => {
      if (e.data.progress) {
        if (e.data.pct != null) progressState.pct = e.data.pct;
        if (e.data.ready) { progressState.ready = true; pythonReadyFlag = true; clearInterval(progressState.timer); }
        setProgress(e.data.progress);
        if (e.data.ready && window.console) console.info(`[blitz] Pyodide bytes downloaded: ${e.data.bytes}`);
        return;
      }
      const p = pending.get(e.data.id);
      if (!p) return;
      pending.delete(e.data.id);
      clearTimeout(p.timer);
      e.data.ok ? p.resolve(e.data.result) : p.reject(new Error(e.data.error));
    };
    ready = rawCall("init", [], INIT_TIMEOUT_MS).then((r) => { pythonReadyFlag = true; return r; });
    return ready;
  }
  function rawCall(fn, args, timeout) {
    return new Promise((resolve, reject) => {
      const id = ++seq;
      const timer = setTimeout(() => {
        pending.delete(id);
        worker.terminate();   // user code may be stuck in a loop: kill it, start fresh
        worker = null;
        reject(new Error("timeout"));
      }, timeout);
      pending.set(id, { resolve, reject, timer });
      worker.postMessage({ id, fn, args });
    });
  }
  // one Python call at a time (Pyodide is single-threaded); AI calls run in parallel outside
  function py(fn, args = [], timeout = RUN_TIMEOUT_MS) {
    const run = async () => {
      if (!worker) await startWorker();
      else await ready;
      return rawCall(fn, args, timeout);
    };
    const p = chain.then(run, run);
    chain = p.catch(() => {});
    return p;
  }
  async function judge(code, tests) {
    try {
      return (await py("run_tests", [code, tests]))[0];
    } catch (err) {
      if (String(err.message) === "timeout") return "timeout";
      throw err;
    }
  }

  // ---- fast verifier (MicroPython in WebAssembly, ~0.5 MB): verifies a fresh AI test
  // without waiting for the ~15 MB Pyodide download. Its own worker, so a stuck test (no
  // interrupts in browser MicroPython) only kills this worker; the full engine takes over.
  const fast = { worker: null, seq: 0, pending: new Map(), broken: false, ready: null, wasm: null };
  // the wasm download starts the moment live.js runs, in parallel with the page and the worker
  // script, and the bytes are handed to the worker (no extra serial round trip on a slow link)
  const fastWasm = () => (fast.wasm ||= realFetch("micropython/micropython.wasm")
    .then((r) => (r.ok ? r.arrayBuffer() : null)).catch(() => null));
  function fastWorker() {
    if (fast.worker) return fast.worker;
    const w = (fast.worker = new Worker("fast-verify.js", { type: "module" }));
    w.onmessage = (e) => {
      const p = fast.pending.get(e.data.id);
      if (!p) return;
      fast.pending.delete(e.data.id);
      clearTimeout(p.timer);
      e.data.ok ? p.resolve(e.data.result) : p.reject(new Error(e.data.error));
    };
    w.onerror = () => { fast.broken = true; };
    fastWasm().then((buf) => { if (fast.worker === w) w.postMessage({ fn: "wasm", bytes: buf ? buf.slice(0) : null }); });
    fast.ready = fastCall("ready", [], 180000);   // loading MicroPython: a long timeout of its own
    fast.ready.catch(() => { fast.broken = true; });
    return w;
  }
  function fastCall(fn, args, timeout) {
    const w = fastWorker();
    return new Promise((resolve, reject) => {
      const id = ++fast.seq;
      const timer = setTimeout(() => {
        fast.pending.delete(id);
        const err = new Error("fast verifier timeout");
        err.fastTimeout = true;
        if (fast.worker === w) { w.terminate(); fast.worker = null; }   // stuck test: restart clean next time
        reject(err);
      }, timeout);
      fast.pending.set(id, { resolve, reject, timer });
      w.postMessage({ id, fn, args });
    });
  }
  async function fastVerify(code, tests, testCode, mutantCode) {
    if (fast.broken) return { verdict: "fallback" };
    try {
      fastWorker();
      await fast.ready;   // MicroPython itself loaded: the 8 s below is only for running the test
      return await fastCall("verify", [code, tests, testCode, mutantCode], 8000);
    } catch (e) {
      if (!e.fastTimeout) fast.broken = true;
      return { verdict: "fallback", feedback: "fast verifier unavailable: " + e.message };
    }
  }
  // the Real bug example (realbug.js) runs a bundled real project in both verifiers; no AI
  // (realbug-ts.js runs the TypeScript one in its own worker); neither page auto-starts the AI swarm
  live.realbug = /^realbug/.test(new URLSearchParams(location.search).get("example") || "") ||
    /^realpr-/.test(new URLSearchParams(location.search).get("example") || "");   // realpr-pathe.js (recorded real PR)
  live.runFast = async (files, tests) => {
    if (fast.broken) throw new Error("fast verifier unavailable in this browser");
    fastWorker();
    await fast.ready;
    return fastCall("files", [files, tests], 15000);
  };
  live.runPytest = (files, tests) => py("run_project", [files, tests], INIT_TIMEOUT_MS);
  live.pythonReady = () => pythonReadyFlag;
  // start both now (live.js runs in <head>): the wasm download and the worker
  if (typeof Worker === "function" && !["realbug-ts", "realbug-rs", "realpr-pathe"].includes(new URLSearchParams(location.search).get("example"))) {
    try { fastWasm(); fastWorker(); } catch (_) { fast.broken = true; }
  }

  // ---- Fireworks (user's own key) -----------------------------------------------------
  // read a streamed (SSE) chat completion: text, served model, usage (last chunk) and time to first token
  async function readSSE(res, t0) {
    const reader = res.body.getReader(), dec = new TextDecoder();
    let buf = "", reply = "", model = null, usage = null, ttft = null;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n")) !== -1) {
        const line = buf.slice(0, i).trim();
        buf = buf.slice(i + 1);
        if (!line.startsWith("data:")) continue;
        const d = line.slice(5).trim();
        if (!d || d === "[DONE]") continue;
        let c;
        try { c = JSON.parse(d); } catch (_) { continue; }
        if (c.model) model = c.model;
        if (c.usage) usage = c.usage;
        for (const ch of c.choices || []) {
          const delta = ch.delta || {};
          if ((delta.content || delta.reasoning_content) && ttft == null) ttft = Math.round(performance.now() - t0);
          if (delta.content) reply += delta.content;
        }
      }
    }
    return { reply, model, usage, ttft };
  }

  async function chat(prompt, step, temperature, group) {
    const t0 = performance.now();
    const body = { model: live.model || "auto", messages: [{ role: "user", content: prompt }],
                   stream: true, stream_options: { include_usage: true } };
    if (temperature != null) body.temperature = temperature;
    const res = await realFetch(FIREWORKS, {
      method: "POST",
      headers: { Authorization: `Bearer ${live.key}`, "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(`Fireworks ${res.status}: ${(data.error && data.error.message) || data.message || res.statusText}`);
    }
    let out;
    if (/event-stream/.test(res.headers.get("Content-Type") || "")) out = await readSSE(res, t0);
    else {
      const data = await res.json().catch(() => ({}));
      out = { reply: ((data.choices || [])[0] || {}).message?.content || "", model: data.model, usage: data.usage, ttft: null };
    }
    const ms = Math.round(performance.now() - t0);
    const u = out.usage || {};
    const record = {
      step, group: group || step, requested_model: body.model, model: out.model || body.model, ms,
      tokens: { prompt: u.prompt_tokens ?? null, completion: u.completion_tokens ?? null, total: u.total_tokens ?? null },
      tokens_per_second: u.completion_tokens && ms ? Math.round((u.completion_tokens / (ms / 1000)) * 10) / 10 : null,
      ttft_ms: out.ttft,
      decode_tps: out.ttft != null && u.completion_tokens && ms > out.ttft
        ? Math.round((u.completion_tokens / ((ms - out.ttft) / 1000)) * 10) / 10 : null,
      temperature: temperature ?? null, note: null,
    };
    return [out.reply, record];
  }
  // the capped demo key: the server looks the prompt up by example + mutant id (no text is sent)
  async function demoChat(example, mutantId, step) {
    const t0 = performance.now();
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), DEMO_TIMEOUT_MS);
    let res, data;
    try {
      res = await realFetch(DEMO_URL, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ example, mutant_id: mutantId }), signal: ctl.signal });
      data = await res.json().catch(() => ({}));
    } catch (e) {
      const err = new Error(DEMO_BUSY);
      err.busy = true;           // nothing arrived within 15 s (or the network failed)
      err.timeout = e && e.name === "AbortError";
      throw err;
    } finally {
      clearTimeout(timer);
    }
    if (!res.ok) {
      const busy = !!data.busy || res.status === 429 || res.status === 402 || res.status === 503;
      const err = new Error(busy ? DEMO_BUSY : (data.error || `demo key: HTTP ${res.status}`));
      err.capped = res.status === 429;
      err.busy = busy;
      err.pausedUntil = data.paused_until || null;
      throw err;
    }
    if (typeof data.remaining_ip === "number") live.demo.remaining_ip = data.remaining_ip;
    const u = data.usage || {}, ms = Math.round(performance.now() - t0);
    // ttft and decode rate are measured at the edge function (server-side), around the Fireworks call
    const ttft = typeof data.ttft_ms === "number" ? data.ttft_ms : null;
    const upMs = typeof data.ms === "number" ? data.ms : null;
    return [data.reply || "", { step, group: "swarm", requested_model: data.requested_model || "auto", model: data.model || "auto", ms,
      tokens: { prompt: u.prompt_tokens ?? null, completion: u.completion_tokens ?? null, total: u.total_tokens ?? null },
      tokens_per_second: u.completion_tokens && ms ? Math.round((u.completion_tokens / (ms / 1000)) * 10) / 10 : null,
      ttft_ms: ttft,
      decode_tps: ttft != null && upMs && u.completion_tokens && upMs > ttft
        ? Math.round((u.completion_tokens / ((upMs - ttft) / 1000)) * 10) / 10 : null,
      temperature: null, note: data.fallback_note || "demo key, capped" }];
  }
  // resolves once the full engine (Pyodide) is ready; restarts it once if the first load failed.
  // Returns false if it never comes up (very slow link): the fast verifier's verdicts then stand.
  async function pythonReady() {
    for (let i = 0; i < 2 && !pythonReadyFlag; i++) {
      try { await py("init", [], INIT_TIMEOUT_MS + 60000); }
      catch (_) { if (worker) { worker.terminate(); worker = null; } }
    }
    return pythonReadyFlag;
  }

  async function exampleIdFor(code, tests) {
    const idx = await loadIndex();
    const ex = idx.examples.find((e) => e.code === code && e.tests === tests);
    return ex ? ex.id : null;
  }

  function limit(n) {
    let active = 0;
    const q = [];
    const next = () => { if (active < n && q.length) { active++; const [f, r, j] = q.shift(); f().then(r, j).finally(() => { active--; next(); }); } };
    return (f) => new Promise((r, j) => { q.push([f, r, j]); next(); });
  }

  // ---- SSE plumbing ----------------------------------------------------------------------
  function sseFrom(worker_fn) {
    const enc = new TextEncoder();
    const body = new ReadableStream({
      async start(controller) {
        const emit = (ev) => controller.enqueue(enc.encode("data: " + JSON.stringify(ev) + "\n\n"));
        try { await worker_fn(emit); } catch (err) { emit({ type: "error", error: String(err.message || err) }); }
        controller.close();
      },
    });
    return new Response(body, { headers: { "Content-Type": "text/event-stream" } });
  }
  const json = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json" } });
  // Python's round(): half to even, so a score computed here is the same number the server's
  // Python round() gives for the same caught/total (e.g. 1/8 = 12.5% -> 12, not 13)
  const pyRound = (x) => { const f = Math.floor(x), d = x - f; return d > 0.5 ? f + 1 : d < 0.5 ? f : (f % 2 === 0 ? f : f + 1); };
  const pct = (a, b) => (b ? pyRound((a / b) * 100) : 0);
  const percentile = (v, p) => {
    if (!v.length) return null;
    const s = [...v].sort((a, b) => a - b), k = (s.length - 1) * p / 100, lo = Math.floor(k), hi = Math.min(lo + 1, s.length - 1);
    return Math.round(s[lo] + (s[hi] - s[lo]) * (k - lo));
  };

  // ---- /api/run/stream -------------------------------------------------------------------
  // Bundled example, no personal key: the planted-bug results ship with the page (deterministic —
  // the same code + tests always give the same verdicts; built by scripts/build_live_data.py with
  // the same engine), so the run is instant and the AI swarm below starts while Python downloads.
  const liveDataCache = {};
  function liveDataFor(id) {
    return (liveDataCache[id] ||= realFetch(`live-data/${encodeURIComponent(id)}.json`)
      .then((r) => (r.ok ? r.json() : null)).catch(() => null));
  }
  async function bundledPrecomputed(code, tests, security) {
    const idx = await loadIndex();
    const ex = idx.examples.find((e) => e.language === "python" && e.code === code && e.tests === tests);
    if (!ex) return null;
    const pre = await liveDataFor(ex.id);
    return pre && pre.security === security ? { ex, pre } : null;
  }
  async function precomputedRun({ ex, pre }, req, emit) {
    emit({ type: "language", language: "python" });
    const pub = (m) => ({ id: m.id, line: m.line, before: m.before, after: m.after, smart: !!m.smart,
      why: m.why || null, security: !!m.security, kind: m.kind || null, impact: m.impact || null });
    emit({ type: "status", message: "Bundled example: the planted-bug results are precomputed (deterministic — the same every time). The AI test-writing below is live, and every test is verified live in your browser." });
    emit({ type: "start", total: pre.mutants.length, mutants: pre.mutants.map(pub) });
    for (const m of pre.mutants) emit({ type: "mutant", mutant: { ...pub(m), status: m.status } });
    live.lastRun = { code: ex.code, tests: ex.tests, mutants: pre.mutants, security: !!pre.security,
      example: ex.id, precomputed: true };
    const p = document.getElementById("live-progress");
    const aiOn = !!live.key || !!(live.demo && live.demo.enabled);
    if (p) p.textContent = `Precomputed: ${pre.score}% (${pre.caught}/${pre.total} caught)` +
      (pre.missed && aiOn ? " · AI test writing starts now (fresh, live)" : pre.missed ? " · AI test writing needs the demo AI or your own key" : "");
    emit({ type: "done", score: pre.score, total: pre.total, caught: pre.caught, missed: pre.missed,
      timeouts: pre.timeouts || 0, smart: 0, run_ms: pre.run_ms, language: "python", precomputed: true });
    const gen = live.gen;
    window.dispatchEvent(new CustomEvent("blitz-run-done", { detail: { example: ex.id, mutants: pre.mutants.map(pubM).map((m, i) => ({ ...m, status: pre.mutants[i].status })), score: pre.score } }));
    liveJudge(ex, pre, gen);   // not awaited: the swarm starts now; the live verdicts replace these as they land
    if (pre.missed && aiOn) chainFix(gen);   // every run of a bundled example, not only the first
  }
  // start the AI test writing once the app shows the Fix button for THIS run (any Run click)
  async function chainFix(gen) {
    const fix = () => document.getElementById("fix"), run = () => document.getElementById("run");
    const t = Date.now();
    while (Date.now() - t < 20000) {
      if (gen !== live.gen) return;   // superseded by a newer run
      const f = fix(), r = run();
      if (f && getComputedStyle(f).display !== "none" && !f.disabled && r && !r.disabled) {
        await new Promise((res) => setTimeout(res, 300));
        if (gen === live.gen) f.click();
        return;
      }
      await new Promise((res) => setTimeout(res, 100));
    }
  }

  // Run the example's existing tests against every planted bug LIVE in the fast verifier
  // (MicroPython). The precomputed verdicts stay only as a fallback: for the whole run if the
  // existing tests can't run there, or for a single bug MicroPython can't load. The app is told
  // which source each verdict came from (window.BlitzLiveJudge).
  async function liveJudge(ex, pre, gen = live.gen) {
    const tell = (ev) => { if (gen === live.gen && typeof window.BlitzLiveJudge === "function") window.BlitzLiveJudge(ev); };
    const fallback = (reason) => tell({ type: "judge_done", source: "precomputed", reason });
    if (fast.broken) return fallback("the fast verifier is not available in this browser");
    tell({ type: "judge_start", total: pre.mutants.length });
    try {
      fastWorker();
      await fast.ready;
    } catch (_) { return fallback("the fast verifier did not load"); }
    const t0 = performance.now();
    let base;
    try { base = await fastCall("run", [ex.code, ex.tests], 8000); }
    catch (_) { return fallback("the existing tests timed out in the fast verifier"); }
    if (base.status !== "pass") return fallback("the existing tests don't run in the fast verifier (MicroPython)");
    let nLive = 0, kept = 0, changed = [];
    for (const m of pre.mutants) {
      if (gen !== live.gen) return;   // a newer run took over: stop judging this one
      let status = null;
      try {
        const r = await fastCall("run", [m.code, ex.tests], 8000);
        if (r.status === "pass") status = "missed";
        else if (r.status === "fail") status = "caught";
      } catch (e) { status = e.fastTimeout ? "timeout" : null; }
      if (status === null) { kept++; tell({ type: "judge_mutant", id: m.id, status: m.status, source: "precomputed" }); continue; }
      nLive++;
      if (status !== m.status) changed.push({ id: m.id, precomputed: m.status, live: status });
      tell({ type: "judge_mutant", id: m.id, status, source: "micropython" });
    }
    tell({ type: "judge_done", source: kept ? "mixed" : "micropython", live: nLive, kept, changed,
           ms: Math.round(performance.now() - t0) });
  }

  async function runFlow(req, emit) {
    const { code, tests } = req;
    if (new Blob([code + tests]).size > MAX_BYTES) throw new Error(`Live mode accepts up to ${MAX_BYTES / 1024} KB of code + tests.`);
    if (!live.key) {
      const b = await bundledPrecomputed(code, tests, !!req.security);
      if (b) return precomputedRun(b, req, emit);
    }
    if (!worker) emit({ type: "status", message: "Loading Python (Pyodide + pytest) in your browser — the first time takes ~10–20 s…" });
    const err = await py("syntax_error", [code, tests], INIT_TIMEOUT_MS);
    if (err) throw new Error(err);
    emit({ type: "language", language: "python" });
    let mutants = await py("mutants", [code, !!req.security], 30000);
    if (!mutants.length) throw new Error("No mutants could be generated from your code.");
    setProgress("Running your tests on the original code…");
    emit({ type: "status", message: "Running your tests on the original code…" });
    const original = await judge(code, tests);
    if (original !== "pass") throw new Error(original === "timeout"
      ? "Your tests timed out on the original code. Blitz only works when the tests pass."
      : "Your tests fail on the original code. Fix the tests first, then run Blitz again.");
    if (mutants.length > MAX_MUTANTS) {
      const keep = mutants.filter((m) => m.security);
      mutants = [...keep, ...mutants.filter((m) => !m.security).slice(0, Math.max(0, MAX_MUTANTS - keep.length))]
        .sort((a, b) => a.id - b.id);
      emit({ type: "status", message: `Capped at ${MAX_MUTANTS} mutants in live mode.` });
    }
    // the smart-mutant call runs while the rule-based mutants are judged; AI ones are added after
    let smartMs = null, smartP = null;
    if (req.smart && live.key) {
      emit({ type: "status", message: "Asking Fireworks for smart mutants (your key) — judging the others meanwhile…" });
      const t0 = performance.now();
      const existing = mutants.map((m) => m.code), startId = Math.max(...mutants.map((m) => m.id)) + 1;
      smartP = (async () => {
        try {
          const prompt = await py("smart_prompt", [code, !!req.security]);
          const [reply, rec] = await chat(prompt, "smart mutants", null, "smart mutants");
          emit({ type: "ai_call", call: rec });
          return { reply, t0 };
        } catch (e) {
          emit({ type: "status", message: `Smart mutants unavailable: ${e.message}` });
          return { reply: null, t0 };
        }
      })();
    }
    const pub = (m) => ({ id: m.id, line: m.line, before: m.before, after: m.after, smart: !!m.smart, why: m.why || null,
      security: !!m.security, kind: m.kind || null, impact: m.impact || null });
    emit({ type: "start", total: mutants.length, mutants: mutants.map(pub) });
    const t0 = performance.now();
    const judged = [];
    let nJudged = 0;
    const judgeAll = async (list) => {
      for (const m of list) {
        setProgress(`Running your tests against planted bug ${++nJudged} of ${mutants.length}…`);
        const status = { fail: "caught", pass: "missed", timeout: "timeout" }[await judge(m.code, tests)];
        const jm = { ...m, status };
        judged.push(jm);
        const { code: _c, ...visible } = jm;
        emit({ type: "mutant", mutant: visible });
      }
    };
    const astDone = judgeAll(mutants);
    if (smartP) {
      const { reply, t0: st } = await smartP;
      if (reply) {
        const [extra, smartErr] = await py("smart_parse", [code, reply, startId, existing, !!req.security], 30000);
        smartMs = Math.round(performance.now() - st);
        if (extra.length) {
          emit({ type: "add", total: mutants.length + extra.length, mutants: extra.map(pub) });
          emit({ type: "status", message: `Fireworks proposed ${extra.length} smart mutant(s).` });
          await astDone;
          mutants.push(...extra);
          await judgeAll(extra);
        } else if (smartErr) emit({ type: "status", message: smartErr });
      }
    }
    await astDone;
    const caught = judged.filter((m) => m.status === "caught").length;
    const sec = judged.filter((m) => m.security);
    const secCaught = sec.filter((m) => m.status === "caught").length;
    live.lastRun = { code, tests, mutants: judged, security: !!req.security, example: await exampleIdFor(code, tests) };
    const progEl = document.getElementById("live-progress");
    if (progEl) progEl.textContent = `Done: ${pct(caught, judged.length)}% (${caught}/${judged.length} caught) in ` +
      `${((performance.now() - t0) / 1000).toFixed(1)} s · Python in your browser (Pyodide)`;
    emit({ type: "done", score: pct(caught, judged.length), total: judged.length, caught,
      missed: judged.filter((m) => m.status === "missed").length,
      timeouts: judged.filter((m) => m.status === "timeout").length,
      smart: judged.filter((m) => m.smart).length, run_ms: Math.round(performance.now() - t0), smart_ms: smartMs,
      language: "python",
      ...(sec.length ? { security_caught: secCaught, security_total: sec.length, security_score: pct(secCaught, sec.length) } : {}) });
  }

  // ---- TypeScript / Rust: no server. TypeScript runs in this browser (the TypeScript compiler +
  // a Vitest shim, the same worker as the TypeScript Real bug page); Rust shows the RECORDED cargo
  // run of the bundled example (cargo can't run in a browser). Nothing here waits on a server.
  const pubM = (m) => ({ id: m.id, line: m.line, before: m.before, after: m.after, smart: !!m.smart, why: m.why || null,
    security: !!m.security, kind: m.kind || null, impact: m.impact || null });
  let tsWorker = null, tsSeq = 0;
  const tsPending = new Map();
  function tsCall(fn, args, timeout) {
    if (!tsWorker) {
      tsWorker = new Worker("ts-verify.js");
      tsWorker.onmessage = (e) => {
        const p = tsPending.get(e.data.id);
        if (!p) return;
        tsPending.delete(e.data.id); clearTimeout(p.timer);
        e.data.ok ? p.resolve(e.data.result) : p.reject(new Error(e.data.error));
      };
      tsWorker.onerror = (e) => { for (const p of tsPending.values()) p.reject(new Error(e.message || "worker error")); tsPending.clear(); tsWorker = null; };
    }
    return new Promise((resolve, reject) => {
      const id = ++tsSeq;
      const timer = setTimeout(() => {   // a stuck test can't hang the page: kill the worker
        tsPending.delete(id);
        if (tsWorker) { tsWorker.terminate(); tsWorker = null; }
        reject(new Error("timeout"));
      }, timeout);
      tsPending.set(id, { resolve, reject, timer });
      tsWorker.postMessage({ id, fn, args });
    });
  }
  live.tsCall = tsCall;
  async function bundledExample(lang, code, tests) {
    const idx = await loadIndex();
    const exId = live.exampleId && live.language === lang ? live.exampleId : LIVE_EXAMPLE[lang];
    const ex = idx.examples.find((e) => e.id === exId) || idx.examples.find((e) => e.language === lang);
    if (!ex) throw new Error(`No bundled ${lang} example on this page.`);
    if ((code != null && code !== ex.code) || (tests != null && tests !== ex.tests)) {
      throw new Error(lang === "rust"
        ? "Live mode shows the bundled Rust example's recorded cargo run (cargo can't run in a browser). Run your own Rust code with the Blitz CLI or local app."
        : "Live mode runs the bundled TypeScript example in your browser. Run your own TypeScript with the Blitz CLI or local app (Vitest/Jest).");
    }
    return ex;
  }
  async function remoteRun(req, emit) {
    const lang = req.language === "rust" ? "rust" : "typescript";
    const prog = document.getElementById("live-progress");
    const ex = await bundledExample(lang, req.code, req.tests);
    emit({ type: "language", language: lang });
    if (lang === "rust") return rustRecorded(ex, emit, prog);
    const pre = await liveDataFor(ex.id);
    if (!pre) throw new Error("The TypeScript example's data didn't load (live-data/" + ex.id + ".json).");
    emit({ type: "status", message: "TypeScript example: verdicts from real Vitest (recorded when this page was built) are shown now; every planted bug is then re-judged live in your browser (TypeScript compiler + a Vitest shim)." });
    emit({ type: "start", total: pre.mutants.length, mutants: pre.mutants.map(pubM) });
    for (const m of pre.mutants) emit({ type: "mutant", mutant: { ...pubM(m), status: m.status } });
    live.lastRun = { code: ex.code, tests: ex.tests, mutants: pre.mutants, language: lang, example: ex.id, precomputed: true };
    emit({ type: "done", score: pre.score, total: pre.total, caught: pre.caught, missed: pre.missed,
      timeouts: pre.timeouts || 0, smart: 0, run_ms: pre.run_ms, language: lang, precomputed: true });
    if (prog) prog.textContent = `TypeScript · ${ex.name || ex.id}: ${pre.score}% (${pre.caught}/${pre.total} caught, real Vitest at build time) · re-judging live in your browser…`;
    tsJudge(ex, pre, live.gen, prog);   // not awaited: the run is done, live verdicts replace these as they land
  }
  async function tsJudge(ex, pre, gen, prog) {
    const tell = (ev) => { if (gen === live.gen && typeof window.BlitzLiveJudge === "function") window.BlitzLiveJudge({ runtime: "typescript", ...ev }); };
    const T = "blitz.test.ts", M = pre.module_file || "code_under_test.ts";
    tell({ type: "judge_start", total: pre.mutants.length });
    const t0 = performance.now();
    try {
      await tsCall("ready", [], 60000);
      const base = (await tsCall("run", [{ [M]: ex.code }, { [T]: ex.tests }], 20000)).per_file[T];
      if (!(base.total >= 1 && base.passed === base.total)) throw new Error("the example's tests don't pass in the browser runner");
    } catch (e) {
      tell({ type: "judge_done", source: "precomputed", reason: e.message });
      if (prog && gen === live.gen) prog.textContent += " · live check unavailable: " + e.message;
      return;
    }
    let live_ = 0, kept = 0;
    const changed = [];
    for (const m of pre.mutants) {
      if (gen !== live.gen) return;
      let status = null;
      try {
        const r = (await tsCall("run", [{ [M]: m.code }, { [T]: ex.tests }], 10000)).per_file[T];
        status = r.failed || r.errors ? "caught" : r.total >= 1 && r.passed === r.total ? "missed" : null;
      } catch (e) { status = e.message === "timeout" ? "timeout" : null; }
      if (status === null) { kept++; tell({ type: "judge_mutant", id: m.id, status: m.status, source: "precomputed" }); continue; }
      live_++;
      if (status !== m.status) changed.push({ id: m.id, precomputed: m.status, live: status });
      tell({ type: "judge_mutant", id: m.id, status, source: "typescript" });
    }
    tell({ type: "judge_done", source: kept ? "mixed" : "typescript", live: live_, kept, changed, ms: Math.round(performance.now() - t0) });
    if (prog && gen === live.gen) {
      prog.textContent = `TypeScript · judged live in your browser: ${live_} of ${pre.mutants.length} planted bugs in ` +
        `${((performance.now() - t0) / 1000).toFixed(1)} s · ${changed.length ? changed.length + " differ from real Vitest" : "same verdicts as real Vitest"}`;
    }
  }
  async function rustRecorded(ex, emit, prog) {
    const rep = await realFetch(`replays/${encodeURIComponent(ex.id)}.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
    if (!rep || !Array.isArray(rep.run)) throw new Error("The recorded Rust run didn't load.");
    const when = rep.recorded_at ? new Date(rep.recorded_at).toISOString().slice(0, 10) : "earlier";
    emit({ type: "status", message: `Recorded run — cargo can't run in the browser. These verdicts are the real cargo test results recorded on ${when} for this bundled example.` });
    let done = null;
    const mutants = [];
    for (const e of rep.run) {
      const ev = e.event || {};
      if (ev.type === "status" || ev.type === "language") continue;
      if (ev.type === "mutant" && ev.mutant) mutants.push(ev.mutant);
      if (ev.type === "done") { done = ev; continue; }
      emit(ev);
    }
    live.lastRun = { code: ex.code, tests: ex.tests, mutants, language: "rust", example: ex.id, recorded: true };
    emit({ ...(done || {}), type: "done", language: "rust", recorded: true });
    if (prog) prog.textContent = `Rust (beta) · recorded cargo test run (${when}) — cargo can't run in the browser · ` +
      (done ? `${done.score}% (${done.caught}/${done.total} caught)` : "");
  }

  // ---- /api/fix/stream -------------------------------------------------------------------
  // quick JS-side parse so a candidate test can be shown the moment its reply arrives; the
  // authoritative check (naming, no inspecting the implementation, metrics) still runs in Python
  function parseReplyJs(reply) {
    const text = String(reply || "");
    const reason = (text.match(/REASON:\s*(.+)/i) || [])[1] || null;
    const matters = (text.match(/MATTERS:\s*(.+)/i) || [])[1] || null;
    const block = text.match(/```(?:python|py)?\s*\n([\s\S]*?)```/);
    const code = block ? block[1].trim() : (/(^|\n)\s*def test_/.test(text) ? text.trim() : null);
    return { reason: reason ? reason.trim() : null, test_code: code, why_matters: matters ? matters.trim() : null };
  }

  async function fixFlow(req, emitRaw) {
    const gen = live.gen;
    const alive = () => gen === live.gen;
    const emit = (ev) => { if (alive()) emitRaw(ev); };
    const run = live.lastRun;
    if (run && run.language && run.language !== "python") {
      throw new Error("AI test writing in live mode is Python-only for now. The TypeScript and Rust examples run the real mutation check here.");
    }
    if (!run || run.code !== req.code || run.tests !== req.tests) throw new Error("Run Blitz first (the code changed).");
    const useDemo = !live.key;
    const hasRecording = !!run.example && (await recordedFor(run.example)).map.size > 0;
    // recorded fallback: demo key off / busy / capped on a bundled example
    let recorded = useDemo && hasRecording && (!live.demo.enabled || live.demo.busy || live.demo.paused ||
      (live.demo.remaining_ip ?? 5) <= 0);
    if (useDemo && !recorded && !(live.demo.enabled && run.example && (live.demo.examples || []).includes(run.example))) {
      throw new Error(live.demo.enabled
        ? "The demo key covers the bundled examples only. Paste your own Fireworks key for custom code."
        : "Paste your Fireworks key above to let the AI write tests (the demo key is off).");
    }
    const announceRecorded = () => {
      if (announceRecorded.done) return;
      announceRecorded.done = true;
      markDemoBusy();
      emit({ type: "notice", message: RECORDED_NOTE });
      emit({ type: "status", message: "Recorded run — free demo AI is busy, live check still runs." });
    };
    if (recorded) announceRecorded();
    const byId = Object.fromEntries(run.mutants.map((m) => [m.id, m]));
    let targets = req.mutants.map((m) => byId[m.id]).filter(Boolean);
    let nLanes = Math.max(1, Math.min(5, Number(req.swarm) || 1));
    if (useDemo) {   // capped: one agent per bug, no smart mutants, no retries. The server refuses
      nLanes = 1;    // calls past the cap (429 busy) and the recorded replies take over for the rest
      targets = targets.filter((m) => !m.smart);
      if (!targets.length) {   // nothing to write and nothing recorded: a calm notice, not an error
        markDemoBusy();
        emit({ type: "notice", message: DEMO_BUSY });
        emit({ type: "done", results: [], new_tests_text: run.tests, score_before: req.score_before,
          score_after: req.score_before, total_mutants: run.mutants.length, total_ms: 0,
          swarm: { agents: 0, bugs: 0, attempts: 0, verified_candidates: 0, wall_ms: 0, sum_call_ms: 0 },
          phases: { swarm_ms: 0, explain_ms: 0, rescore_ms: 0 }, ai_calls: [], ai_notice: DEMO_BUSY, ai_error: null });
        return;
      }
      if (!recorded) emit({ type: "status", message: `Demo key, capped: writing tests for ${targets.length} bug(s), one agent each.` });
    }
    const scoreBefore = req.score_before;
    const caughtBefore = run.mutants.filter((m) => m.status === "caught").length;
    let verifiedCount = 0, proofShown = false, proofId = null, replies = 0;
    const totalCalls = targets.length * nLanes;
    const earlyEmit = useDemo && nLanes === 1;   // one agent per bug: the result shows the moment it is known
    const swarmProgress = () => setProgress(recorded
      ? `Recorded AI replies: ${replies} of ${totalCalls} · verifying each test live in your browser`
      : `AI replies: ${replies} of ${totalCalls} · ${pythonReadyFlag
        ? "verifying each test in your browser…"
        : `fast verifier (MicroPython) at work · re-verification waiting for Python download (${pyPct()}%)`}`);
    swarmProgress();
    emit({ type: "start", missed: targets.length, score_before: scoreBefore, swarm: nLanes });
    const tStart = performance.now(), calls = [];
    const ai = limit(AI_CONCURRENCY);
    const verifying = new Set();
    const tSwarm = performance.now();

    // one result object per target, emitted the moment its outcome is known (from the fast
    // verifier if the full engine is still downloading), and re-emitted after re-verification
    const results = targets.map((m) => ({
      id: m.id, line: m.line, before: m.before, after: m.after, file: null, module: "code_under_test",
      smart: !!m.smart, security: !!m.security, kind: m.kind || null, impact: m.impact || null,
      verified: false, runtime: null, test_code: null, reason: null, why_matters: null, attempts: 0, model_used: null,
      ms: null, detail: null, lanes: [], winner: null, breaking: null, equivalence: null,
      counted: false, _reply: null, _fast: false,
    }));
    const assertLine = (code) => {
      const lines = String(code || "").split("\n");
      for (let i = lines.length - 1; i >= 0; i--) if (/^\s*assert\b/.test(lines[i])) return lines[i].trim();
      return null;
    };
    const emitResult = (res, proof) => {
      emit({ type: "result", result: { ...res, lanes: res.lanes.map(({ calls: _c, reason: _r, _detail: _d, ...l }) => l) } });
      if (res.verified && !res.counted) {
        // provisional: one more distinct bug's test is verified. The final score is the re-score
        // in "done" (a test can catch more than its own bug, duplicates count once).
        res.counted = true;
        emit({ type: "score", provisional: true, score_after: pct(caughtBefore + ++verifiedCount, run.mutants.length),
               verified_tests: verifiedCount });
      }
      if (proof && res.verified && (!proofShown || proofId === res.id)) {
        proofShown = true;
        proofId = res.id;
        res._proofShown = true;
        emit({ type: "proof", ok: true, id: res.id, line: res.line, before: res.before, after: res.after,
               security: res.security, kind: res.kind || null, impact: res.impact || null,
               test_code: res.test_code, reason: res.reason, why_matters: res.why_matters || null,
               model: proof.model, call_ms: proof.call_ms,
               fail_line: assertLine(res.test_code), buggy: proof.buggy, fixed: proof.fixed, runtime: res.runtime });
      }
    };

    async function lane(m, i, res) {
      // demo key: the server looks the prompt up by example + mutant id, so the call goes out
      // with no local Python at all — while Python is still downloading
      const lp = useDemo ? { prompt: null, angle: null, temperature: null, retry: "" }
        : await py("lane_prompt", [run.code, run.tests, m, i, nLanes]);
      const cand = { lane: i, angle: lp.angle, temperature: lp.temperature, model: null, note: null, ms: null,
        verified: false, detail: null, metrics: null, test_code: null, reason: null, calls: 0, _detail: null };
      const st = (s) => emit({ type: "lane", id: m.id, lane: i, state: s, model: cand.model, ms: cand.ms, angle: cand.angle });
      const t0 = performance.now();
      let feedback = "";
      const attempts = nLanes === 1 && !useDemo ? 2 : 1;
      for (let a = 1; a <= attempts; a++) {
        if (!alive()) { cand.detail = "superseded by a newer run"; break; }   // no AI call for a cancelled run
        st("writing");
        let reply, rec;
        try {
          const step = nLanes > 1 ? `swarm #${m.id} lane ${i + 1}` : `write test for mutant #${m.id} (attempt ${a})`;
          const viaDemo = async () => {
            if (recorded) return recordedChat(run.example, m, step);
            try {
              return await demoChat(run.example, m.id, step);
            } catch (e) {
              if (!e.busy || !hasRecording) throw e;
              recorded = true;               // demo AI refused or silent for 15 s: switch to the recording
              markDemoBusy(e.pausedUntil);
              announceRecorded();
              return recordedChat(run.example, m, step);
            }
          };
          [reply, rec] = await ai(() => useDemo ? viaDemo()
            : chat(lp.prompt + (feedback ? lp.retry.replace("{error}", feedback) : ""), step, lp.temperature, "swarm"));
        } catch (e) {
          if (e.busy) { markDemoBusy(e.pausedUntil); cand.detail = DEMO_BUSY; cand.busy = true; break; }
          cand.detail = e.noRecording ? e.message : `AI call failed: ${e.message}`;
          break;
        }
        calls.push(rec);
        replies++;
        cand.calls++;
        cand.model = rec.model;
        res.model_used = rec.model;
        res.attempts += 1;
        res._reply = reply;
        swarmProgress();
        emit({ type: "ai_call", call: rec });
        // the candidate test shows up the moment it arrives ("verifying when Python is ready" if
        // the download is still running); the authoritative check + verification follow
        const early = parseReplyJs(reply);
        if (early.test_code) {
          cand.test_code = early.test_code;
          cand.reason = early.reason;
          res.test_code = early.test_code;
          res.reason = early.reason;
          if (early.why_matters) res.why_matters = early.why_matters;
          emit({ type: "candidate", id: m.id, lane: i, test_code: early.test_code, reason: early.reason,
                 why_matters: early.why_matters, model: rec.model, ms: rec.ms, waiting_python: !pythonReadyFlag });
        }
        // fast verifier (MicroPython, ~0.5 MB): a test can be verified — and the proof card
        // shown — long before the full Pyodide download finishes; re-verified below once ready
        if (!alive()) { cand.detail = "superseded by a newer run"; break; }
        if (!pythonReadyFlag && early.test_code) {
          if (!verifying.has(m.id)) { verifying.add(m.id); emit({ type: "state", id: m.id, state: "verifying" }); }
          st("verifying");
          const fv0 = performance.now();
          const fv = await fastVerify(run.code, run.tests, early.test_code, m.code);
          if (fv.verdict === "pass" || fv.verdict === "reject") {
            emit({ type: "verify_time", id: m.id, ms: Math.round(performance.now() - fv0), runtime: "micropython" });
          }
          if (fv.verdict === "pass") {
            cand.verified = true; cand.detail = null; cand._detail = fv.detail;
            cand.ms = Math.round(performance.now() - t0);
            res.verified = true; res.runtime = "micropython"; res.detail = null; res._fast = true;
            res.ms = cand.ms;
            res.lanes.push(cand);
            if (earlyEmit) { st("verified"); emitResult(res, { model: rec.model, call_ms: rec.ms, buggy: fv.detail.buggy, fixed: fv.detail.fixed }); }
            return cand;
          }
          if (fv.verdict === "reject") {
            cand.detail = fv.feedback;
            cand.ms = Math.round(performance.now() - t0);
            res.detail = fv.feedback; res._fast = true; res.verified = false;
            res.ms = cand.ms;
            res.lanes.push(cand);
            if (earlyEmit) { st("failed"); emitResult(res); }
            return cand;   // also re-checked with the full engine below
          }
          // the fast verifier could not run it: fall through to the full engine
        }
        let chk;
        try { chk = await py("check_reply", [reply, m.id]); }
        catch (e) { cand.detail = `check failed: ${e.message}`; break; }
        cand.test_code = chk.test_code; cand.reason = chk.reason;
        res.test_code = chk.test_code; res.reason = chk.reason;
        if (!chk.ok) { cand.detail = chk.detail; res.detail = chk.detail; feedback = chk.feedback; continue; }
        if (!verifying.has(m.id)) { verifying.add(m.id); emit({ type: "state", id: m.id, state: "verifying" }); }
        st("verifying");
        let ok, fb, detail = null;
        const pv0 = performance.now();
        try { [ok, fb, detail] = await py("verify_detail", [run.code, run.tests, chk.test_code, m.code], RUN_TIMEOUT_MS * 2); }
        catch (e) { ok = false; fb = e.message === "timeout" ? "The test timed out." : e.message; }
        emit({ type: "verify_time", id: m.id, ms: Math.round(performance.now() - pv0), runtime: "pyodide" });
        if (ok) {
          cand.verified = true; cand.detail = null; cand.metrics = chk.metrics; cand._detail = detail;
          res.verified = true; res.runtime = "pyodide"; res.detail = null;
          res.ms = Math.round(performance.now() - t0);
          res.lanes.push(cand);
          if (earlyEmit) { st("verified"); emitResult(res, { model: rec.model, call_ms: rec.ms, buggy: detail.buggy, fixed: detail.fixed }); }
          break;
        }
        cand.detail = (fb || "failed verification").split("\n")[0];
        res.detail = cand.detail;
        feedback = fb;
      }
      cand.ms = Math.round(performance.now() - t0);
      if (!res.lanes.includes(cand)) res.lanes.push(cand);
      res.ms = res.ms || cand.ms;
      st(cand.verified ? "verified" : "failed");
      return cand;
    }

    const swarmDone = Promise.all(targets.map(async (m, ti) => {
      emit({ type: "state", id: m.id, state: "writing" });
      const res = results[ti];
      const lanes = await Promise.all(Array.from({ length: nLanes }, (_, i) => lane(m, i, res)));
      if (earlyEmit) return res;   // already emitted from inside the lane, the moment it was known
      const ok = lanes.filter((l) => l.verified);
      const winner = ok.length ? ok.reduce((b, c) => {
        const k = (x) => [x.metrics.nondeterministic ? 1 : 0, x.metrics.lines, x.metrics.asserts, x.metrics.clear_name ? 0 : 1, x.ms];
        const kb = k(b), kc = k(c);
        for (let j = 0; j < kb.length; j++) if (kb[j] !== kc[j]) return kc[j] < kb[j] ? c : b;
        return b;
      }) : null;
      res.verified = !!winner;
      res.test_code = winner ? winner.test_code : (lanes[lanes.length - 1] || {}).test_code;
      res.reason = winner ? winner.reason : (lanes.find((l) => l.reason) || {}).reason || null;
      res.attempts = lanes.reduce((s, l) => s + l.calls, 0);
      res.model_used = winner ? winner.model : null;
      res.detail = winner ? null : (lanes.find((l) => l.detail) || {}).detail || null;
      res.lanes = lanes;
      res.winner = winner ? winner.lane : null;
      emitResult(res, winner && winner._detail
        ? { model: winner.model, call_ms: null, buggy: winner._detail.buggy, fixed: winner._detail.fixed } : null);
      return res;
    }));
    // a newer run cancels this one: return at once (lanes still in flight emit nothing and make
    // no further calls), so the stream closes and the new run starts with a free verifier
    await Promise.race([swarmDone, cancelled()]);
    if (!alive()) return;
    const swarmMs = Math.round(performance.now() - tSwarm);

    // re-verify what the fast verifier judged (both its passes and its rejects) with the full
    // engine — Pyodide + pytest — once it is ready; the result then says which runtime verified
    // it. If the full engine never comes up, the fast verdicts stand, labelled MicroPython.
    const toRecheck = results.filter((r) => r._fast);
    if (toRecheck.length && !pythonReadyFlag) {
      setProgress("Fast verdicts shown · re-verifying with the full engine (Pyodide + pytest) once it is ready…");
    }
    if (toRecheck.length && (pythonReadyFlag || await pythonReady())) {
      setProgress(`Re-verifying ${toRecheck.length} test(s) with the full engine (Pyodide + pytest)…`);
      for (const res of toRecheck) {
        if (!alive()) return;
        const m = byId[res.id];
        try {
          const chk = await py("check_reply", [res._reply, res.id]);
          if (!chk.ok) {
            if (res.verified) { res.verified = false; res.runtime = null; }
            res.detail = chk.detail;
            emitResult(res);
            continue;
          }
          let ok, fb, detail = null;
          try { [ok, fb, detail] = await py("verify_detail", [run.code, run.tests, chk.test_code, m.code], RUN_TIMEOUT_MS * 2); }
          catch (e) { ok = false; fb = e.message === "timeout" ? "The test timed out." : e.message; }
          res.test_code = chk.test_code;
          res.reason = chk.reason;
          if (ok) {
            res.verified = true; res.runtime = "pyodide"; res.detail = null;
            res._recheck = true;
            emitResult(res, { model: res.model_used, call_ms: null, buggy: detail.buggy, fixed: detail.fixed });
          } else {
            res.verified = false; res.runtime = null;
            res.detail = (fb || "failed verification").split("\n")[0];
            emitResult(res);
            if (res._proofShown) {   // the proof card's test: the full engine rejected it
              emit({ type: "proof", ok: false, id: res.id, line: res.line, before: res.before, after: res.after,
                     security: res.security, kind: res.kind || null, test_code: res.test_code, reason: res.reason,
                     why_matters: res.why_matters || null, runtime: "pyodide", detail: res.detail });
            }
          }
        } catch (_) { /* the fast verdict stands, labelled MicroPython */ }
      }
    }

    // duplicates: two verified tests that are the same code (any name) or check the same inputs and
    // outputs (e.g. two bugs on one line, one test catches both) -> keep the first, count it once
    const verifiedRes = results.filter((r) => r.verified);
    if (verifiedRes.length > 1) {
      let dups = null;
      if (pythonReadyFlag) {
        try { dups = await py("duplicates", [verifiedRes.map((r) => ({ id: r.id, verified: true, test_code: r.test_code }))]); }
        catch (_) { dups = null; }
      }
      if (!dups) {   // the full engine is not here: a plain-text fallback (same asserts, names ignored)
        dups = {};
        const key = (code) => String(code || "").split("\n").map((l) => l.trim())
          .filter((l) => /^assert\b/.test(l)).map((l) => l.replace(/\s+/g, "").replace(/(isTrue|==True)$/, ""))
          .sort().join("|");
        const seen = {};
        for (const r of verifiedRes) {
          const k = key(r.test_code);
          if (k && seen[k] !== undefined) dups[r.id] = seen[k]; else if (k) seen[k] = r.id;
        }
      }
      for (const r of verifiedRes) {
        const of = dups[r.id] ?? dups[String(r.id)];
        if (of !== undefined && of !== null) {
          r.duplicate = true;
          r.duplicate_of = of;
          emitResult(r);
        }
      }
    }

    if (!alive()) return;
    const tExplain = performance.now();
    for (const r of results.filter((x) => x.verified)) {
      try {
        const br = await py("breaking", [run.code, r.test_code, byId[r.id].code]);
        if (br) { r.breaking = br; emit({ type: "breaking", id: r.id, breaking: br }); }
      } catch (_) { /* no breaking input for this one */ }
    }
    const explainMs = Math.round(performance.now() - tExplain);

    const tRescore = performance.now();
    const winners = results.filter((r) => r.verified && !r.duplicate).map((r) => r.test_code);
    const allTests = await py("combine", [run.tests, winners]);
    let after = scoreBefore, secAfter = null, caughtAfter = caughtBefore;
    const sec = run.mutants.filter((m) => m.security);
    if (winners.length) {
      let caught = 0, secCaught = 0;
      for (const m of run.mutants) {
        if (!alive()) return;
        const c = (await judge(m.code, allTests)) === "fail";
        caught += c; if (m.security) secCaught += c;
      }
      caughtAfter = caught;
      after = pct(caught, run.mutants.length);
      secAfter = sec.length ? { caught_after: secCaught, score_after: pct(secCaught, sec.length) } : null;
    }
    const rescoreMs = Math.round(performance.now() - tRescore);
    const secBefore = sec.filter((m) => m.status === "caught").length;
    const swarmCalls = calls.filter((c) => c.group === "swarm");
    // recorded replies: their durations are from the recording, so no live fan-out / speed-up claim
    const sum = recorded ? 0 : swarmCalls.reduce((s, c) => s + c.ms, 0);
    const nDup = results.filter((r) => r.verified && r.duplicate).length;
    setProgress(`Done: ${scoreBefore}% → ${after}% · ${new Set(winners).size} unique test(s) verified in your browser` +
      (nDup ? ` · ${nDup} duplicate${nDup === 1 ? "" : "s"} removed` : "") +
      (recorded ? " · AI replies from the recorded run (free demo AI busy)" : ""));
    const uniqueTests = new Set(winners).size;
    window.dispatchEvent(new CustomEvent("blitz-fix-done", { detail: {
      example: run.example, unique_tests: uniqueTests, recorded: !!recorded, score_before: scoreBefore, score_after: after,
      verified: results.filter((r) => r.verified && !r.duplicate).map((r) => ({ id: r.id, line: r.line, runtime: r.runtime })) } }));
    emit({ type: "done",
      results: results.map(({ _reply, _fast, counted, _proofShown, _recheck, ...r }) => r),
      duplicates_removed: results.filter((r) => r.verified && r.duplicate).length,
      new_tests_text: allTests, score_before: scoreBefore, score_after: after,
      caught_before: caughtBefore, caught_after: caughtAfter,
      unique_tests: uniqueTests, unique_test_bugs: caughtAfter - caughtBefore,
      adjusted_score_before: null, adjusted_score_after: null, likely_equivalent: 0, total_mutants: run.mutants.length,
      total_ms: Math.round(performance.now() - tStart),
      swarm: { agents: nLanes, bugs: targets.length, attempts: swarmCalls.length,
        verified_candidates: results.reduce((s, r) => s + r.lanes.filter((l) => l.verified).length, 0),
        wall_ms: swarmMs, sum_call_ms: sum, speedup: swarmMs ? Math.round((sum / swarmMs) * 10) / 10 : null,
        p50_ms: percentile(swarmCalls.map((c) => c.ms), 50), p95_ms: percentile(swarmCalls.map((c) => c.ms), 95),
        ultrafast_requested: false, fallback_note: null },
      phases: { swarm_ms: swarmMs, explain_ms: explainMs, rescore_ms: rescoreMs }, ai_calls: calls,
      security: sec.length ? { total: sec.length, caught_before: secBefore, caught_after: secAfter ? secAfter.caught_after : secBefore,
        score_before: pct(secBefore, sec.length), score_after: secAfter ? secAfter.score_after : pct(secBefore, sec.length) } : null,
      ai_notice: recorded ? RECORDED_NOTE : (results.some((r) => r.lanes.some((l) => l.busy)) ? DEMO_BUSY : null),
      recorded: !!recorded,
      ai_error: swarmCalls.length ? null : (results.flatMap((r) => r.lanes).find((l) => (l.detail || "").startsWith("AI call failed")) || {}).detail || null });
  }

  // ---- fetch interception -------------------------------------------------------------------
  let indexPromise = null;
  const loadIndex = () => (indexPromise ||= realFetch("replays/index.json").then((r) => r.json()));
  window.fetch = async function (input, init) {
    const url = new URL(typeof input === "string" ? input : input.url, location.href);
    if (url.origin !== location.origin || !url.pathname.startsWith("/api/")) return realFetch(input, init);
    const body = init && init.body ? JSON.parse(init.body) : {};
    switch (url.pathname) {
      case "/api/examples": {
        const idx = await loadIndex();
        return json({ examples: idx.examples });   // Python and TypeScript in the browser; Rust: the recorded cargo run
      }
      case "/api/ai-status":
        if (live.language !== "python") {
          return json({ enabled: false, message: "AI steps in live mode are Python-only for now; TypeScript and Rust run the real mutation check." });
        }
        if (live.key) return json({ enabled: true, message: null });
        await demoStatusP.catch(() => {});   // answer only once the demo-key status is known
        if (live.demo.enabled) return json({ enabled: true, demo: true, message: null });
        return json({ enabled: false, message: "Paste your Fireworks key above to enable the AI steps (kept in this page only)." });
      case "/api/sandbox":
        return json({ sandboxed: null });
      case "/api/stats":
        return json({ runs: 0, mutants_tested: null, tests_verified: null, avg_run_seconds: null });
      case "/api/run/stream":
        if ((body.language || "python") !== "python") return sseFrom((emit) => remoteRun(body, emit));
        return sseFrom((emit) => runFlow(body, emit));
      case "/api/fix/stream":
        return sseFrom((emit) => fixFlow(body, emit));
      default:
        return json({ error: "Not available in live mode (run Blitz locally for repos, races and the PR bot)." }, 404);
    }
  };

  // ---- language selector + example sync ---------------------------------------------------------
  window.BlitzPicked = (ex) => {     // called by the app whenever an example card is picked
    live.language = ex.language || "python";
    live.exampleId = ex.id;
    document.querySelectorAll("#live-langs button").forEach((b) =>
      b.classList.toggle("primary", b.dataset.lang === live.language));
    const prog = document.getElementById("live-progress");
    if (prog && live.language !== "python") {
      prog.textContent = live.language === "rust"
        ? "Rust (beta) · Rate limiter example · recorded cargo test run (cargo can't run in the browser)"
        : "TypeScript · Checkout example · runs in your browser (TypeScript compiler + a Vitest shim)";
    }
  };
  function pickLanguage(lang) {
    live.language = lang;
    if (typeof window.BlitzPickExample === "function") window.BlitzPickExample(LIVE_EXAMPLE[lang] || "vote");
    if (typeof window.initAiStatus === "function") window.initAiStatus();
  }

  // ---- key panel ------------------------------------------------------------------------------
  document.addEventListener("DOMContentLoaded", () => {
    const keyEl = document.getElementById("live-key"), modelEl = document.getElementById("live-model");
    const btn = document.getElementById("live-use-key"), note = document.getElementById("live-key-note");
    if (!keyEl) return;
    btn.addEventListener("click", () => {
      live.key = keyEl.value.trim() || null;
      live.model = (modelEl.value || "auto").trim();
      keyEl.value = "";
      note.textContent = live.key ? `✓ key held in memory for this tab · model "${live.model}"` : "No key: AI steps off.";
      if (typeof window.initAiStatus === "function") window.initAiStatus();
    });
    document.querySelectorAll("#live-langs button").forEach((b) => b.addEventListener("click", () => pickLanguage(b.dataset.lang)));
    // the TypeScript and Rust real-bug pages need no Python (no Pyodide, no MicroPython download)
    const tsOnly = ["realbug-ts", "realbug-rs", "realpr-pathe"].includes(new URLSearchParams(location.search).get("example"));
    if (!tsOnly) startWorker().catch(() => {});   // warm up the full engine (Pyodide) while the user reads
    if (!tsOnly && !fast.broken) { try { fastWorker(); } catch (_) { fast.broken = true; } }   // and the fast verifier (MicroPython)
    if (!live.realbug) autoStart();  // bundled example: precomputed results at once, AI swarm right away
    demoStatusP.then((d) => {
      const badge = document.getElementById("live-demo-badge");
      if (live.demo.enabled && live.demo.paused) {
        markDemoBusy(live.demo.paused_until);     // "Live AI paused until …": recorded replies from the start
      } else if (badge) {
        if (live.demo.enabled) {
          badge.textContent = `Free demo AI: on (${live.demo.remaining_day ?? "?"} left today)`;
          badge.style.color = "var(--caught)"; badge.style.borderColor = "#BBF7D0"; badge.style.background = "#F0FDF4";
        } else {
          badge.textContent = "Free demo AI: off on this host — the check still needs no key";
          badge.style.color = "var(--muted-2)";
        }
      }
      const n = document.getElementById("live-demo-note");
      if (n) n.textContent = live.demo.enabled
        ? `Bundled examples: free demo AI key (${live.demo.remaining_ip} of 5 AI calls left in this 10-minute window, ${live.demo.remaining_day} left today for everyone). Planted-bug results are precomputed (deterministic); the AI writes fresh tests and every test is verified live in your browser. Only custom code needs your own key.`
        : "No demo key on this host right now: the mutation check needs no key (precomputed for the bundled examples); AI test writing needs your own key (or run Blitz locally).";
      if (typeof window.initAiStatus === "function") window.initAiStatus();
    });
  });

  // Auto-start (also ?run=1 from "Run it live"): a bundled Python example runs itself on page
  // load — the precomputed mutation results show at once, then the AI test-writing swarm starts
  // immediately, in parallel with the Pyodide download. Nothing here waits for Python.
  let autoStarted = false;
  function autoStart() {
    if (autoStarted) return;
    autoStarted = true;
    (async () => {
      const wait = (ms) => new Promise((r) => setTimeout(r, ms));
      const until = async (cond, ms) => { const t = Date.now(); while (!cond()) { if (Date.now() - t > ms) return false; await wait(100); } return true; };
      const run = () => document.getElementById("run"), fix = () => document.getElementById("fix");
      await demoStatusP.catch(() => {});   // so the app knows whether AI is on before the instant run ends
      if (!(await until(() => document.querySelector(".ex-card.active") && run() && !run().disabled, 20000))) return;
      if (live.language !== "python") return;
      run().click();   // the bundled run then starts the AI test writing itself (chainFix)
    })();
  }
})();
