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
                                     demo: { enabled: false } });
  const LIVE_EXAMPLE = { python: "vote", typescript: "checkout", rust: "ratelimit" };   // bundled example per language
  const DEMO_URL = "/api/demo-ai";
  const DEMO_BUSY = "Free demo AI is busy right now — the Python check still runs; try again later or use your own key.";
  function markDemoBusy() {
    live.demo.busy = true;
    const badge = document.getElementById("live-demo-badge");
    if (badge) {
      badge.textContent = "Free demo AI: busy right now — the check still runs";
      badge.style.color = "#92400E"; badge.style.borderColor = "#FDE68A"; badge.style.background = "#FFFBEB";
    }
  }

  // ---- worker with per-call timeouts ------------------------------------------------
  let worker = null, ready = null, seq = 0;
  const pending = new Map();
  let chain = Promise.resolve();

  function startWorker() {
    worker = new Worker("live-worker.js", { type: "module" });
    worker.onmessage = (e) => {
      if (e.data.progress) {
        const el = document.getElementById("live-progress");
        if (el) el.textContent = e.data.progress;
        return;
      }
      const p = pending.get(e.data.id);
      if (!p) return;
      pending.delete(e.data.id);
      clearTimeout(p.timer);
      e.data.ok ? p.resolve(e.data.result) : p.reject(new Error(e.data.error));
    };
    ready = rawCall("init", [], INIT_TIMEOUT_MS);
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

  // ---- Fireworks (user's own key) -----------------------------------------------------
  async function chat(prompt, step, temperature, group) {
    const t0 = performance.now();
    const body = { model: live.model || "auto", messages: [{ role: "user", content: prompt }] };
    if (temperature != null) body.temperature = temperature;
    const res = await realFetch(FIREWORKS, {
      method: "POST",
      headers: { Authorization: `Bearer ${live.key}`, "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(`Fireworks ${res.status}: ${(data.error && data.error.message) || data.message || res.statusText}`);
    const ms = Math.round(performance.now() - t0);
    const u = data.usage || {};
    const record = {
      step, group: group || step, requested_model: body.model, model: data.model || body.model, ms,
      tokens: { prompt: u.prompt_tokens ?? null, completion: u.completion_tokens ?? null, total: u.total_tokens ?? null },
      tokens_per_second: u.completion_tokens && ms ? Math.round((u.completion_tokens / (ms / 1000)) * 10) / 10 : null,
      temperature: temperature ?? null, note: null,
    };
    return [((data.choices || [])[0] || {}).message?.content || "", record];
  }
  // the capped demo key: the server looks the prompt up by example + mutant id (no text is sent)
  async function demoChat(example, mutantId, step) {
    const t0 = performance.now();
    const res = await realFetch(DEMO_URL, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ example, mutant_id: mutantId }) });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const busy = !!data.busy || res.status === 429 || res.status === 402 || res.status === 503;
      const err = new Error(busy ? DEMO_BUSY : (data.error || `demo key: HTTP ${res.status}`));
      err.capped = res.status === 429;
      err.busy = busy;
      throw err;
    }
    if (typeof data.remaining_ip === "number") live.demo.remaining_ip = data.remaining_ip;
    const u = data.usage || {}, ms = Math.round(performance.now() - t0);
    return [data.reply || "", { step, group: "swarm", requested_model: "auto", model: data.model || "auto", ms,
      tokens: { prompt: u.prompt_tokens ?? null, completion: u.completion_tokens ?? null, total: u.total_tokens ?? null },
      tokens_per_second: u.completion_tokens && ms ? Math.round((u.completion_tokens / (ms / 1000)) * 10) / 10 : null,
      temperature: null, note: "demo key, capped" }];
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
  const pct = (a, b) => (b ? Math.round((a / b) * 100) : 0);
  const percentile = (v, p) => {
    if (!v.length) return null;
    const s = [...v].sort((a, b) => a - b), k = (s.length - 1) * p / 100, lo = Math.floor(k), hi = Math.min(lo + 1, s.length - 1);
    return Math.round(s[lo] + (s[hi] - s[lo]) * (k - lo));
  };

  // ---- /api/run/stream -------------------------------------------------------------------
  async function runFlow(req, emit) {
    const { code, tests } = req;
    if (new Blob([code + tests]).size > MAX_BYTES) throw new Error(`Live mode accepts up to ${MAX_BYTES / 1024} KB of code + tests.`);
    if (!worker) emit({ type: "status", message: "Loading Python (Pyodide + pytest) in your browser — the first time takes ~10–20 s…" });
    const err = await py("syntax_error", [code, tests], INIT_TIMEOUT_MS);
    if (err) throw new Error(err);
    emit({ type: "language", language: "python" });
    let mutants = await py("mutants", [code, !!req.security], 30000);
    if (!mutants.length) throw new Error("No mutants could be generated from your code.");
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
    const judgeAll = async (list) => {
      for (const m of list) {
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

  // ---- TypeScript / Rust: the bundled example runs on the Blitz server (POST /api/live-run) -----
  // Only the allowlisted example id is sent; no code, tests, paths or commands.
  async function remoteRun(req, emit) {
    const lang = req.language === "rust" ? "rust" : "typescript";
    const exId = live.exampleId && live.language === lang ? live.exampleId : LIVE_EXAMPLE[lang];
    const prog = document.getElementById("live-progress");
    if (prog) prog.textContent = lang === "rust"
      ? "Running the Rust example with cargo test on the Blitz server…"
      : "Running the TypeScript example with Vitest on the Blitz server…";
    emit({ type: "language", language: lang });
    const res = await realFetch("/api/live-run", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ example: exId }) });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      if (prog) prog.textContent = `Not available on this host: ${lang === "rust" ? "Rust needs Cargo" : "TypeScript needs Node.js"}.`;
      throw new Error(data.error || `live-run: HTTP ${res.status}`);
    }
    const run = data.run || {}, mutants = data.mutants || [];
    const pub = (m) => ({ id: m.id, line: m.line, before: m.before, after: m.after, smart: !!m.smart, why: m.why || null,
      security: !!m.security, kind: m.kind || null, impact: m.impact || null });
    emit({ type: "start", total: run.total != null ? run.total : mutants.length, mutants: mutants.map(pub) });
    for (const m of mutants) emit({ type: "mutant", mutant: { ...pub(m), status: m.status } });
    const idx = await loadIndex();
    const ex = idx.examples.find((e) => e.id === exId);
    live.lastRun = { code: ex ? ex.code : "", tests: ex ? ex.tests : "", mutants, language: lang, example: exId };
    emit({ type: "done", ...run, language: lang });
    if (prog) prog.textContent = `Done: ${run.score}% (${run.caught}/${run.total} caught) in ${(run.run_ms / 1000).toFixed(1)} s · ` +
      `${lang === "rust" ? "cargo test" : "Vitest"} on the Blitz server`;
  }

  // ---- /api/fix/stream -------------------------------------------------------------------
  async function fixFlow(req, emit) {
    const run = live.lastRun;
    if (run && run.language && run.language !== "python") {
      throw new Error("AI test writing in live mode is Python-only for now. The TypeScript and Rust examples run the real mutation check here.");
    }
    if (!run || run.code !== req.code || run.tests !== req.tests) throw new Error("Run Blitz first (the code changed).");
    const useDemo = !live.key;
    if (useDemo && !(live.demo.enabled && run.example && (live.demo.examples || []).includes(run.example))) {
      throw new Error(live.demo.enabled
        ? "The demo key covers the bundled examples only. Paste your own Fireworks key for custom code."
        : "Paste your Fireworks key above to let the AI write tests (the demo key is off).");
    }
    const byId = Object.fromEntries(run.mutants.map((m) => [m.id, m]));
    let targets = req.mutants.map((m) => byId[m.id]).filter(Boolean);
    let nLanes = Math.max(1, Math.min(5, Number(req.swarm) || 1));
    if (useDemo) {   // capped: one agent per bug, no retries, at most the calls left in this window
      nLanes = 1;
      targets = targets.filter((m) => !m.smart).slice(0, Math.max(0, live.demo.remaining_ip ?? 5));
      if (!targets.length || live.demo.busy) {   // nothing left on the shared key: a calm notice, not an error
        markDemoBusy();
        emit({ type: "notice", message: DEMO_BUSY });
        emit({ type: "done", results: [], new_tests_text: run.tests, score_before: req.score_before,
          score_after: req.score_before, total_mutants: run.mutants.length, total_ms: 0,
          swarm: { agents: 0, bugs: 0, attempts: 0, verified_candidates: 0, wall_ms: 0, sum_call_ms: 0 },
          phases: { swarm_ms: 0, explain_ms: 0, rescore_ms: 0 }, ai_calls: [], ai_notice: DEMO_BUSY, ai_error: null });
        return;
      }
      emit({ type: "status", message: `Demo key, capped: writing tests for ${targets.length} bug(s), one agent each.` });
    }
    const scoreBefore = req.score_before;
    emit({ type: "start", missed: targets.length, score_before: scoreBefore, swarm: nLanes });
    const tStart = performance.now(), calls = [];
    const ai = limit(AI_CONCURRENCY);
    const verifying = new Set();
    const tSwarm = performance.now();

    async function lane(m, i) {
      const lp = await py("lane_prompt", [run.code, run.tests, m, i, nLanes]);
      const cand = { lane: i, angle: lp.angle, temperature: lp.temperature, model: null, note: null, ms: null,
        verified: false, detail: null, metrics: null, test_code: null, reason: null, calls: 0 };
      const st = (s) => emit({ type: "lane", id: m.id, lane: i, state: s, model: cand.model, ms: cand.ms, angle: cand.angle });
      const t0 = performance.now();
      let feedback = "";
      const attempts = nLanes === 1 && !useDemo ? 2 : 1;
      for (let a = 1; a <= attempts; a++) {
        st("writing");
        let reply, rec;
        try {
          const step = nLanes > 1 ? `swarm #${m.id} lane ${i + 1}` : `write test for mutant #${m.id} (attempt ${a})`;
          [reply, rec] = await ai(() => useDemo ? demoChat(run.example, m.id, step)
            : chat(lp.prompt + (feedback ? lp.retry.replace("{error}", feedback) : ""), step, lp.temperature, "swarm"));
        } catch (e) {
          if (e.busy) { markDemoBusy(); cand.detail = DEMO_BUSY; cand.busy = true; break; }
          cand.detail = `AI call failed: ${e.message}`;
          break;
        }
        calls.push(rec);
        emit({ type: "ai_call", call: rec });
        cand.calls++;
        cand.model = rec.model;
        const chk = await py("check_reply", [reply, m.id]);
        cand.test_code = chk.test_code; cand.reason = chk.reason;
        if (!chk.ok) { cand.detail = chk.detail; feedback = chk.feedback; continue; }
        st("verifying");
        if (!verifying.has(m.id)) { verifying.add(m.id); emit({ type: "state", id: m.id, state: "verifying" }); }
        let ok, fb;
        try { [ok, fb] = await py("verify", [run.code, run.tests, chk.test_code, m.code], RUN_TIMEOUT_MS * 2); }
        catch (e) { ok = false; fb = e.message === "timeout" ? "The test timed out." : e.message; }
        if (ok) { cand.verified = true; cand.detail = null; cand.metrics = chk.metrics; break; }
        cand.detail = (fb || "failed verification").split("\n")[0];
        feedback = fb;
      }
      cand.ms = Math.round(performance.now() - t0);
      st(cand.verified ? "verified" : "failed");
      return cand;
    }

    const results = await Promise.all(targets.map(async (m) => {
      emit({ type: "state", id: m.id, state: "writing" });
      const t0 = performance.now();
      const lanes = await Promise.all(Array.from({ length: nLanes }, (_, i) => lane(m, i)));
      const ok = lanes.filter((l) => l.verified);
      const winner = ok.length ? ok.reduce((b, c) => {
        const k = (x) => [x.metrics.nondeterministic ? 1 : 0, x.metrics.lines, x.metrics.asserts, x.metrics.clear_name ? 0 : 1, x.ms];
        const kb = k(b), kc = k(c);
        for (let j = 0; j < kb.length; j++) if (kb[j] !== kc[j]) return kc[j] < kb[j] ? c : b;
        return b;
      }) : null;
      const res = {
        id: m.id, line: m.line, before: m.before, after: m.after, file: null, module: "code_under_test",
        smart: !!m.smart, security: !!m.security, kind: m.kind || null, impact: m.impact || null,
        verified: !!winner, test_code: winner ? winner.test_code : (lanes[lanes.length - 1] || {}).test_code,
        reason: winner ? winner.reason : (lanes.find((l) => l.reason) || {}).reason || null,
        attempts: lanes.reduce((s, l) => s + l.calls, 0), model_used: winner ? winner.model : null,
        ms: Math.round(performance.now() - t0), detail: winner ? null : (lanes.find((l) => l.detail) || {}).detail || null,
        lanes: lanes.map(({ calls: _c, reason: _r, ...l }) => l), winner: winner ? winner.lane : null,
        breaking: null, equivalence: null,
      };
      emit({ type: "result", result: res });
      return res;
    }));
    const swarmMs = Math.round(performance.now() - tSwarm);

    const tExplain = performance.now();
    for (const r of results.filter((x) => x.verified)) {
      try {
        const br = await py("breaking", [run.code, r.test_code, byId[r.id].code]);
        if (br) { r.breaking = br; emit({ type: "breaking", id: r.id, breaking: br }); }
      } catch (_) { /* no breaking input for this one */ }
    }
    const explainMs = Math.round(performance.now() - tExplain);

    const tRescore = performance.now();
    const winners = results.filter((r) => r.verified).map((r) => r.test_code);
    const allTests = await py("combine", [run.tests, winners]);
    let after = scoreBefore, secAfter = null;
    const sec = run.mutants.filter((m) => m.security);
    if (winners.length) {
      let caught = 0, secCaught = 0;
      for (const m of run.mutants) {
        const c = (await judge(m.code, allTests)) === "fail";
        caught += c; if (m.security) secCaught += c;
      }
      after = pct(caught, run.mutants.length);
      secAfter = sec.length ? { caught_after: secCaught, score_after: pct(secCaught, sec.length) } : null;
    }
    const rescoreMs = Math.round(performance.now() - tRescore);
    const secBefore = sec.filter((m) => m.status === "caught").length;
    const swarmCalls = calls.filter((c) => c.group === "swarm"), sum = swarmCalls.reduce((s, c) => s + c.ms, 0);
    emit({ type: "done", results, new_tests_text: allTests, score_before: scoreBefore, score_after: after,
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
      ai_notice: results.some((r) => r.lanes.some((l) => l.busy)) ? DEMO_BUSY : null,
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
        return json({ examples: idx.examples });   // Python in the browser; TypeScript / Rust on the Blitz server
      }
      case "/api/ai-status":
        if (live.language !== "python") {
          return json({ enabled: false, message: "AI steps in live mode are Python-only for now; TypeScript and Rust run the real mutation check." });
        }
        if (live.key) return json({ enabled: true, message: null });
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
        ? "Rust (beta) · Rate limiter example · cargo test on the Blitz server"
        : "TypeScript · Checkout example · Vitest on the Blitz server";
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
    startWorker().catch(() => {});   // warm up Python while the user reads
    realFetch(DEMO_URL).then((r) => (r.ok ? r.json() : { enabled: false })).catch(() => ({ enabled: false }))
      .then((d) => {
        live.demo = d || { enabled: false };
        const badge = document.getElementById("live-demo-badge");
        if (badge) {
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
          ? `Bundled examples: free demo AI key (${live.demo.remaining_ip} of 5 AI calls left in this 10-minute window, ${live.demo.remaining_day} left today for everyone). Only custom code needs your own key.`
          : "No demo key on this host right now: the mutation check needs no key; AI test writing needs your own key (or run Blitz locally).";
        if (typeof window.initAiStatus === "function") window.initAiStatus();
      });
  });
})();
