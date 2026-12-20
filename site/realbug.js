/*
 * "Real bug" example on live.html (?example=realbug): one real open-source regression from the
 * Python-10 set (bundled in realbug.json by scripts/build_realbug.py), checked in the browser with
 * NO key and NO AI call. The FIRST thing on the page is the full-runner proof:
 *   0. "Full pytest run (recorded) · replay with no key" — a real full-pytest execution from when
 *      the page was built (commit hashes, exact command, raw output): the project's own tests pass
 *      on the buggy commit, and Blitz's test FAILS by assertion on buggy / PASSES on fixed, plus
 *      the one command to replay it locally (benchmarks/replay_case.py --case <id>)
 * Then:
 *   1. the fix (buggy and fixed commits on GitHub, the diff)
 *   2. the project's own tests pass on the buggy commit (they missed it)
 *   3. Blitz's saved test from the benchmark run, with a Download button
 *   4. that exact test live in the browser: "Fast check (live, in your browser)" (MicroPython),
 *      with "Confirm with full pytest" re-running the full suite live (Pyodide)
 *   5. control: the same check on the fixed commit -> "No verified finding — nothing to fix"
 * The verdict follows pytest whenever pytest has run; the fast check is shown next to it.
 */
(function () {
  const CSS = `
  #realbug{max-width:1100px;margin:22px auto 60px;padding:0 24px;font-size:14.5px;color:var(--text-2)}
  #realbug h1{font-size:24px;color:var(--text);margin:0 0 6px}
  #realbug h2{font-size:16px;color:var(--text);margin:0 0 8px}
  #realbug .rb-card{border:1px solid var(--line);border-radius:var(--radius);background:var(--cell);padding:16px 18px;margin:14px 0}
  #realbug .rb-note{font-size:13px;color:var(--muted)}
  #realbug pre{background:var(--bg-2);border:1px solid var(--line);border-radius:8px;padding:10px 12px;overflow:auto;font:12.5px/1.5 var(--mono);margin:8px 0;max-height:340px}
  #realbug .add{color:var(--caught)} #realbug .del{color:var(--missed)}
  #realbug table{border-collapse:collapse;width:100%;font-size:13.5px}
  #realbug td,#realbug th{border-bottom:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top}
  #realbug .ok{color:var(--caught);font-weight:700} #realbug .bad{color:var(--missed);font-weight:700}
  #realbug .wait{color:var(--muted)}
  #realbug .rb-verdict{font-size:17px;font-weight:700;color:var(--text);margin:10px 0 4px}
  #realbug .rb-clean{border-color:#BBF7D0;background:#F0FDF4}
  #realbug .rb-found{border-color:var(--brand-border);background:var(--brand-soft)}
  #realbug .step{display:inline-block;min-width:22px;height:22px;border-radius:11px;background:var(--brand-strong);color:#fff;text-align:center;font:700 12.5px/22px var(--font);margin-right:6px}
  `;
  window.BlitzRealbugCSS = CSS;   // shared with realbug-ts.js
  if (new URLSearchParams(location.search).get("example") !== "realbug") return;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const S = { data: null, fast: {}, pytest: {}, pyErr: null, fastErr: null };


  const verdictCell = (r, want) => {
    if (!r) return `<span class="wait">running…</span>`;
    if (r.err) return `<span class="wait">could not run: ${esc(r.err)}</span>`;
    const failedOk = r.kind === "fail";
    const label = r.kind === "pass" ? `✅ PASSED · ${esc(r.summary)}` : r.kind === "fail" ? `❌ FAILED (assertion) · ${esc(r.summary)}`
      : `⚠️ ${esc(r.kind)} · ${esc(r.summary)}`;
    const good = want === "pass" ? r.kind === "pass" : failedOk;
    return `<span class="${good ? "ok" : "bad"}">${label}</span>`;
  };

  // normalise both runtimes to {kind: pass|fail|error|zero_tests, summary, output}
  const fromFast = (r) => ({ kind: r.status === "pass" ? "pass" : r.status === "fail" ? "fail" : r.status === "unknown" ? "error" : r.status,
    summary: `${r.failed ? r.failed + " failed, " : ""}${r.errors ? r.errors + " errors, " : ""}${r.passed || 0} passed`, output: r.output || "" });
  const fromPytest = (f) => {
    if (!f) return { kind: "error", summary: "no result", output: "" };
    const assertionOnly = f.exc_kinds.length > 0 && f.exc_kinds.every((k) => k === "AssertionError");
    const kind = f.errors ? "error" : f.failed ? (assertionOnly ? "fail" : "error") : f.passed >= 1 ? "pass" : "zero_tests";
    return { kind, summary: `${f.failed ? f.failed + " failed, " : ""}${f.errors ? f.errors + " errors, " : ""}${f.passed} passed`, output: f.output };
  };
  // a build-time recorded full-pytest run (real CPython pytest): {passed, failed, errors, exc_kinds, output}
  const recRun = (f) => {
    if (!f) return { kind: null, summary: "not recorded", output: "" };
    const isAssert = (f.exc_kinds || []).includes("AssertionError") || /AssertionError/.test(f.output || "");
    const kind = f.errors ? "error" : f.failed ? (isAssert ? "fail" : "error") : f.passed >= 1 ? "pass" : "zero_tests";
    return { kind, summary: `${f.failed ? f.failed + " failed, " : ""}${f.errors ? f.errors + " errors, " : ""}${f.passed} passed`, output: f.output || "" };
  };
  const recCell = (f, want) => {
    const r = recRun(f);
    if (r.kind == null) return "—";
    const label = r.kind === "pass" ? `✅ PASSED · ${esc(r.summary)}` : r.kind === "fail" ? `❌ FAILED (assertion) · ${esc(r.summary)}` : `⚠️ ${esc(r.kind)} · ${esc(r.summary)}`;
    return `<span class="${r.kind === want ? "ok" : "bad"}">${label}</span>`;
  };

  function render() {
    const d = S.data, root = document.getElementById("realbug");
    if (!root || !d) return;
    const T = d.blitz_test.path, E = d.existing_tests.path;
    const fb = S.fast.buggy, ff = S.fast.fixed, pb = S.pytest.buggy, pf = S.pytest.fixed;
    const pyB = pb && pb.blitz, pyF = pf && pf.blitz;
    const fastOk = fb && ff && !fb.err && !ff.err ? fb.kind === "fail" && ff.kind === "pass" : null;
    const pyOk = pyB && pyF ? pyB.kind === "fail" && pyF.kind === "pass" : null;
    const mark = (v) => (v == null ? "…" : v ? "✓" : "✗");
    // trust pytest when both have run and they differ
    const final = pyOk != null ? pyOk : fastOk;
    const live = window.BlitzLive || {};
    const pyReady = typeof live.pythonReady === "function" && live.pythonReady();
    const pyProgress = S.pyErr ? `pytest could not run: ${esc(S.pyErr)}`
      : S.pyRunning ? (pyReady ? "running full pytest…" : `full pytest starts when Python has loaded (${esc((document.getElementById("live-progress") || {}).textContent || "loading…")})`)
      : "not run yet — use “Confirm with full pytest”";
    const confirmBtn = S.pyDone ? "" : `<button class="btn sm${S.pyRunning ? "" : " primary"}" id="rb-confirm" type="button" ${S.pyRunning ? "disabled" : ""}>
        ${S.pyRunning ? "Confirming with full pytest…" : "Confirm with full pytest"}</button>
        <span class="rb-note">${pyReady ? "Python (Pyodide + pytest) is ready." : "Python (Pyodide + pytest, ~15 MB) is loading in the background; you can click now."}</span>`;
    const verdict = final == null ? `<div class="rb-verdict wait">Checking…</div>`
      : `<div class="rb-verdict">${final ? "✅ Verified finding: your tests miss a real bug, and this test catches it" : "No verified finding"}</div>
         <div>fast check ${mark(fastOk)} · full pytest ${mark(pyOk)}${pyOk == null ? ` <span class="rb-note">(${pyProgress})</span>` : ""}
         ${fastOk != null && pyOk != null && fastOk !== pyOk ? `<br><strong>The two checks disagree — the verdict follows pytest.</strong>` : ""}</div>
         ${pyOk ? `<div class="ok" style="margin-top:6px">Confirmed by pytest: the exact same test fails on the buggy commit and passes on the fixed one.</div>` : ""}`;
    const exB = pb && pb.existing;
    const rec = d.recorded;
    const recRows = Object.keys(rec.after).map((k) => `<tr><td>${esc(k)}</td>
      <td>${k in rec.before ? (rec.before[k] ? '<span class="ok">caught</span>' : "missed") : '<span class="rb-note">not run</span>'}</td>
      <td>${rec.after[k] ? '<span class="ok">caught</span>' : "missed"}</td></tr>`).join("");
    const diffHtml = d.diff.split("\n").map((l) => `<span class="${l.startsWith("+") && !l.startsWith("+++") ? "add" : l.startsWith("-") && !l.startsWith("---") ? "del" : ""}">${esc(l)}</span>`).join("\n");
    // control: the same check, run on the fixed commit (no failing test -> nothing to report)
    const ctrlEx = pf && pf.existing, ctrlBl = pyF;
    const ctrlFast = ff && !ff.err ? ff.kind === "pass" : null;
    const ctrlPy = ctrlEx && ctrlBl ? ctrlEx.kind === "pass" && ctrlBl.kind === "pass" : null;
    const ctrlFinal = ctrlPy != null ? ctrlPy : ctrlFast;
    // FIRST: the full-runner proof, recorded from a real full-pytest execution at build time
    // (commit hashes, exact command, raw output), with the one no-key command to replay it
    const bp = d.build_pytest || {}, cmd = d.pytest_cmd || "python -m pytest …";
    const bpB = bp.buggy || {}, bpF = bp.fixed || {};
    const fullCard = bpB[d.blitz_test.path] && bpF[d.blitz_test.path] ? `
      <div class="rb-card rb-found" id="rb-full">
        <h2>Full pytest run (recorded) · replay with no key</h2>
        <div class="rb-verdict">✅ Verified finding: the project's own tests pass on the buggy commit — they miss the bug —
          and Blitz's test FAILS by assertion on the buggy commit and PASSES on the fixed one.</div>
        <table style="margin-top:6px">
          <tr><th>Full pytest, recorded when this page was built</th><th>Result</th></tr>
          <tr><td>The project's own tests (<code>${esc(E)}</code>) on the buggy commit
            <a href="${esc(d.buggy_url)}" target="_blank" rel="noopener"><code>${esc(d.buggy.slice(0, 10))}</code></a><br>
            <span class="rb-note">they pass — so the bug ships</span></td>
            <td>${recCell(bpB[E], "pass")}</td></tr>
          <tr><td>Blitz's test on the buggy commit <code>${esc(d.buggy.slice(0, 10))}</code><br>
            <span class="rb-note">should FAIL by assertion</span></td>
            <td>${recCell(bpB[T], "fail")}</td></tr>
          <tr><td>Blitz's test on the fixed commit <a href="${esc(d.fixed_url)}" target="_blank" rel="noopener"><code>${esc(d.fixed.slice(0, 10))}</code></a><br>
            <span class="rb-note">should PASS</span></td>
            <td>${recCell(bpF[T], "pass")}</td></tr>
        </table>
        <div class="rb-note" style="margin-top:6px">Recorded from a real full-pytest execution (buggy
          <code>${esc(d.buggy)}</code> → fixed <code>${esc(d.fixed)}</code>), exact command per test file:
          <code>${esc(cmd)}</code>. Replay it locally, no key:
          <code>.venv/bin/python benchmarks/replay_case.py --case ${esc(d.id)}</code></div>
        <details style="margin-top:6px"><summary>Raw pytest output — Blitz's test on the buggy commit</summary>
          <pre>${esc((recRun(bpB[T]).output || "").trim())}</pre></details>
        <details><summary>Raw pytest output — Blitz's test on the fixed commit</summary>
          <pre>${esc((recRun(bpF[T]).output || "").trim())}</pre></details>
        <details><summary>Raw pytest output — the project's own tests on the buggy commit</summary>
          <pre>${esc((recRun(bpB[E]).output || "").trim())}</pre></details>
      </div>` : "";
    const top = final == null
      ? `<div class="rb-card"><h2>Fast check (live, in your browser)</h2><div class="rb-verdict wait">Checking Blitz's test on both commits (fast check, MicroPython)…</div></div>`
      : `<div class="rb-card ${final ? "rb-found" : ""}" id="rb-top">
          <h2>Fast check (live, in your browser)</h2>
          <div class="rb-verdict">${final ? "✅ Verified finding: the project's tests miss a real bug, and Blitz's test catches it" : "No verified finding"}</div>
          <div>Blitz's saved test, run just now in your browser: <strong>${fb && fb.kind === "fail" ? "❌ FAILED by assertion" : esc(fb && fb.kind || "…")}</strong>
            on the buggy commit, <strong>${ff && ff.kind === "pass" ? "✅ PASSED" : esc(ff && ff.kind || "…")}</strong> on the fixed commit
            <span class="rb-note">(${pyOk == null ? "fast check, MicroPython" : "full pytest"}${pyOk != null && fastOk != null ? ` · fast check ${mark(fastOk)} · full pytest ${mark(pyOk)}` : ""})</span>.</div>
          ${pyOk != null && fastOk != null && fastOk !== pyOk ? "<div><strong>The two checks disagree — the verdict follows pytest.</strong></div>" : ""}
          ${pyOk ? '<div class="ok" style="margin-top:6px">Confirmed by pytest: the exact same test fails on the buggy commit and passes on the fixed one.</div>' : `<div style="margin-top:8px">${confirmBtn}</div>`}
        </div>`;
    root.innerHTML = `
      <h1>Real bug: ${esc(d.repo)} — ${esc(d.title)}</h1>
      <div class="rb-note">No key, no AI call on this page: the test below was written by Blitz in an earlier benchmark run and is
        checked here, live, in your browser. <a href="live.html?example=realbug-ts">The TypeScript real bug (ufo) →</a></div>
      ${fullCard}
      ${top}
      <div class="rb-card">
        <h2>Where this comes from and how it was chosen</h2>
        <div>From Blitz's <strong>Python-10 set</strong>: 10 real bug fixes from more-itertools, toolz and boltons (buggy and fixed
          commits listed in <code>benchmarks/regressions.json</code>). Rule: show the case where the
          project's existing tests and <strong>every plain-AI baseline missed the bug in every run</strong>, and Blitz caught it in
          both runs. One case in the 10 meets it: <code>${esc(d.id)}</code>. Recorded verdicts (strict rule):</div>
        <table style="margin-top:8px"><tr><th>Arm</th><th>Earlier run</th><th>Dec 18 run</th></tr>${recRows}</table>
        <div class="rb-note" style="margin-top:6px">Across all 10 in the Dec 18 run: Blitz 4/10, plain AI 2/10 — different bugs (Blitz
          missed the 2 that plain AI caught). On the other 9 cases, either a plain-AI arm caught the bug in one of the runs or Blitz
          missed it. Full tables: docs/results.md. ${esc(d.license)}.</div>
      </div>
      <div class="rb-card">
        <h2><span class="step">1</span>The real fix</h2>
        <div>Buggy commit <a href="${esc(d.buggy_url)}" target="_blank" rel="noopener"><code>${esc(d.buggy.slice(0, 10))}</code></a>
          → fixed commit <a href="${esc(d.fixed_url)}" target="_blank" rel="noopener"><code>${esc(d.fixed.slice(0, 10))}</code></a>
          (<a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.url.replace("https://", ""))}</a>)</div>
        <pre>${diffHtml}</pre>
      </div>
      <div class="rb-card">
        <h2><span class="step">2</span>The project's own tests missed it</h2>
        <div><code>${esc(E)}</code> (the fix commit's file with the upstream regression tests removed — what the benchmark's
          "existing tests" arm ran) on the <strong>buggy</strong> commit, full pytest:
          ${exB ? verdictCell(exB, "pass") + " — green, so the bug ships." : (() => {
            const r = (d.build_pytest || {}).buggy && d.build_pytest.buggy[E];
            return r ? `<span class="ok">✅ PASSED · ${r.passed} passed</span> — green, so the bug ships. <span class="rb-note">(real pytest, recorded when this page was built; “Confirm with full pytest” re-runs it live)</span>`
              : `<span class="wait">${pyProgress}</span>`; })()}</div>
      </div>
      <div class="rb-card">
        <h2><span class="step">3</span>The test Blitz wrote</h2>
        <div class="rb-note">${esc(d.blitz_test.source)}</div>
        <pre>${esc(d.blitz_test.code)}</pre>
        <button class="btn sm primary" id="rb-download" type="button">Download test (${esc(T.split("/").pop())})</button>
      </div>
      <div class="rb-card ${final ? "rb-found" : ""}">
        <h2><span class="step">4</span>Watch it catch the bug</h2>
        <table>
          <tr><th>Same test, run on</th><th>Fast check (MicroPython, ~0.5 MB)</th><th>Full pytest (Pyodide)</th></tr>
          <tr><td>Buggy commit <code>${esc(d.buggy.slice(0, 10))}</code><br><span class="rb-note">should FAIL by assertion</span></td>
            <td>${verdictCell(fb, "fail")}</td><td>${pyB ? verdictCell(pyB, "fail") : `<span class="wait">${pyProgress}</span>`}</td></tr>
          <tr><td>Fixed commit <code>${esc(d.fixed.slice(0, 10))}</code><br><span class="rb-note">should PASS</span></td>
            <td>${verdictCell(ff, "pass")}</td><td>${pyF ? verdictCell(pyF, "pass") : `<span class="wait">${pyProgress}</span>`}</td></tr>
        </table>
        ${verdict}
        <details style="margin-top:8px"><summary>pytest output on the buggy commit</summary><pre>${esc((pyB && pyB.output) || "not run yet")}</pre></details>
        <div class="rb-note" style="margin-top:6px">The fast check runs only Blitz's test (MicroPython can't run this project's whole
          test file); MicroPython has no <code>collections.abc</code>, so the page maps those names to the built-in types for
          <code>isinstance</code>${Object.entries(d.fast_skip || {}).map(([f, why]) => `; it leaves out <code>${esc(f)}</code> (${esc(why)})`).join("")}. pytest runs the unmodified files in real CPython (Pyodide) and decides the verdict.</div>
      </div>
      <div class="rb-card ${ctrlFinal ? "rb-clean" : ""}">
        <h2>Control: the same check on the fixed commit</h2>
        <div>Blitz reports a finding only when a test fails by assertion on the code being checked. Here the code being checked is
          the <strong>fixed</strong> commit: existing tests ${ctrlEx ? verdictCell(ctrlEx, "pass") : (() => {
            const r = (d.build_pytest || {}).fixed && d.build_pytest.fixed[E];
            return r ? `<span class="ok">✅ PASSED · ${r.passed} passed</span> <span class="rb-note">(recorded at build)</span>` : `<span class="wait">…</span>`; })()},
          Blitz's test ${ctrlBl ? verdictCell(ctrlBl, "pass") : ff ? verdictCell(ff, "pass") + ' <span class="rb-note">(fast check; pytest pending)</span>' : `<span class="wait">…</span>`}.</div>
        <div class="rb-verdict">${ctrlFinal == null ? '<span class="wait">Checking…</span>'
          : ctrlFinal ? "No verified finding — nothing to fix." : "Unexpected: something fails on the fixed commit (see above)."}</div>
        <div class="rb-note">What this shows: the check does not cry wolf on correct code. What it doesn't: it is not a fresh Blitz
          run on the fixed commit (that would need AI calls).</div>
      </div>`;
    const cb = document.getElementById("rb-confirm");
    if (cb) cb.onclick = () => confirmPytest();
    const dl = document.getElementById("rb-download");
    if (dl) dl.onclick = () => {
      const url = URL.createObjectURL(new Blob([d.blitz_test.code], { type: "text/x-python" }));
      const a = Object.assign(document.createElement("a"), { href: url, download: T.split("/").pop() });
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    };
  }

  async function runAll() {
    const d = S.data, live = window.BlitzLive;
    const T = d.blitz_test.path, E = d.existing_tests.path;
    // fast check: Blitz's test only, buggy then fixed
    (async () => {
      for (const v of ["buggy", "fixed"]) {
        const files = Object.fromEntries(Object.entries(d.files[v]).filter(([rel]) => !(d.fast_skip || {})[rel]));
        try { S.fast[v] = fromFast(await live.runFast(files, d.blitz_test.code)); }
        catch (e) { S.fast[v] = { err: e.message }; }
        render();
      }
    })();
  }
  // full pytest on demand: the existing tests + Blitz's test, unmodified, buggy then fixed
  async function confirmPytest() {
    if (S.pyRunning || S.pyDone) return;
    const d = S.data, live = window.BlitzLive;
    const T = d.blitz_test.path, E = d.existing_tests.path;
    S.pyRunning = true;
    S.pyErr = null;
    render();
    const tick = setInterval(() => { if (S.pyRunning) render(); }, 1000);   // show the Python download progress
    for (const v of ["buggy", "fixed"]) {
      try {
        const r = await live.runPytest(d.files[v], { [E]: d.existing_tests.code, [T]: d.blitz_test.code });
        S.pytest[v] = { existing: fromPytest(r.per_file[E]), blitz: fromPytest(r.per_file[T]) };
      } catch (e) { S.pyErr = e.message; break; }
    }
    clearInterval(tick);
    S.pyRunning = false;
    S.pyDone = !S.pyErr;
    render();
  }

  document.addEventListener("DOMContentLoaded", async () => {
    const style = document.createElement("style");
    style.textContent = CSS;
    document.head.appendChild(style);
    const ws = document.querySelector(".workspace");
    if (ws) ws.style.display = "none";
    const root = document.createElement("section");
    root.id = "realbug";
    root.innerHTML = '<div class="rb-note">Loading the real bug…</div>';
    (ws ? ws.parentNode : document.body).insertBefore(root, ws || null);
    try {
      S.data = await (await fetch("realbug.json")).json();
    } catch (e) {
      root.innerHTML = `<div class="rb-card">Could not load realbug.json: ${esc(e.message)}</div>`;
      return;
    }
    render();
    runAll();
  });
})();
