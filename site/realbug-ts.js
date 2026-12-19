/*
 * TypeScript "Real bug" example on live.html (?example=realbug-ts): ufo's real regression
 * ts-ufo-4d024df (bundled in realbug-ts.json by scripts/build_realbug.py), checked in the browser
 * with NO key and NO AI call:
 *   1. the fix (buggy and fixed commits on GitHub, the diff)
 *   2. the project's own tests pass on the buggy commit (they missed it)
 *   3. Blitz's saved Vitest tests from the benchmark run, each with a Download button
 *   4. those exact tests run here: ufo's TypeScript transpiled by the real TypeScript compiler,
 *      run against a minimal Vitest shim (ts-verify.js + ts_verify_harness.js): FAILED by
 *      assertion on the buggy commit, PASSED on the fixed one
 *   5. control: the same check on the fixed commit -> "No verified finding — nothing to fix"
 * Loads after realbug.js (which provides the shared styles).
 */
(function () {
  if (new URLSearchParams(location.search).get("example") !== "realbug-ts") return;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const S = { data: null, runs: {}, err: null, tsVersion: null, ms: null };

  // the TypeScript worker: one call at a time, killed after a timeout (a stuck test can't hang the page)
  let worker = null, seq = 0;
  const pending = new Map();
  function call(fn, args, timeout) {
    if (!worker) {
      worker = new Worker("ts-verify.js");
      worker.onmessage = (e) => {
        const p = pending.get(e.data.id);
        if (!p) return;
        pending.delete(e.data.id); clearTimeout(p.timer);
        e.data.ok ? p.resolve(e.data.result) : p.reject(new Error(e.data.error));
      };
      worker.onerror = (e) => { for (const p of pending.values()) p.reject(new Error(e.message || "worker error")); pending.clear(); };
    }
    return new Promise((resolve, reject) => {
      const id = ++seq;
      const timer = setTimeout(() => { pending.delete(id); worker.terminate(); worker = null; reject(new Error("timeout")); }, timeout);
      pending.set(id, { resolve, reject, timer });
      worker.postMessage({ id, fn, args });
    });
  }

  const kindOf = (r) => (!r ? null : r.import_error || r.errors ? "error" : r.failed ? "fail" : r.total >= 1 ? "pass" : "zero_tests");
  const summary = (r) => `${r.failed + r.errors ? r.failed + r.errors + " failed, " : ""}${r.passed} passed`;
  function cell(r, want) {
    if (!r) return `<span class="wait">${S.err ? "could not run: " + esc(S.err) : "running…"}</span>`;
    const k = kindOf(r);
    const label = k === "pass" ? `✅ PASSED · ${summary(r)}` : k === "fail" ? `❌ FAILED (assertion) · ${summary(r)}` : `⚠️ ${k} · ${summary(r)}`;
    return `<span class="${k === want ? "ok" : "bad"}">${label}</span>`;
  }

  function render() {
    const d = S.data, root = document.getElementById("realbug");
    if (!root || !d) return;
    const rb = S.runs.buggy, rf = S.runs.fixed;
    const E = d.existing_tests.path;
    const catches = rb && rf ? d.blitz_tests.map((t) => kindOf(rb[t.path]) === "fail" && kindOf(rf[t.path]) === "pass") : null;
    const found = catches ? catches.some(Boolean) : null;
    const ctrl = rf ? [E, ...d.blitz_tests.map((t) => t.path)].every((p) => kindOf(rf[p]) === "pass") : null;
    const rec = d.recorded;
    const recRows = rec.rows.map((k) => `<tr><td>${esc(k)}${rec.notes[k] ? `<br><span class="rb-note">${esc(rec.notes[k])}</span>` : ""}</td>
      <td>${k in rec.before ? (rec.before[k] ? '<span class="ok">caught</span>' : "missed") : '<span class="rb-note">not run</span>'}</td>
      <td>${k in rec.after ? (rec.after[k] ? '<span class="ok">caught</span>' : "missed") : '<span class="rb-note">not run</span>'}</td></tr>`).join("");
    const diffHtml = d.diff.split("\n").map((l) => `<span class="${l.startsWith("+") && !l.startsWith("+++") ? "add" : l.startsWith("-") && !l.startsWith("---") ? "del" : ""}">${esc(l)}</span>`).join("\n");
    const runtime = S.tsVersion ? `TypeScript ${esc(S.tsVersion)} compiler (transpile only) + a minimal Vitest shim, in your browser` : "loading the TypeScript compiler (~1.5 MB, once)…";
    root.innerHTML = `
      <h1>Real bug (TypeScript): ${esc(d.repo)} — ${esc(d.title)}</h1>
      <div class="rb-note">No key, no AI call on this page: the tests below were written by Blitz in an earlier benchmark run and are
        run here, live, in your browser. <a href="live.html?example=realbug">The Python real bug (boltons) →</a></div>
      <div class="rb-card">
        <h2>Where this comes from and how it was chosen</h2>
        <div>From Blitz's <strong>TypeScript smoke cases</strong>: 4 real bug fixes in <a href="${esc(d.url)}" target="_blank" rel="noopener">unjs/ufo</a>
          (listed in <code>benchmarks/smoke3_cases.json</code>). Rule: the case where Blitz caught the bug in both runs while the
          project's existing tests, plain one-shot AI and plain six-call AI all missed it. One of the 4 meets it:
          <code>${esc(d.id)}</code>. <strong>The token-matched arm was not run for this case</strong> (it was not run for TypeScript at
          all), so this page makes no same-tokens claim. Recorded verdicts (strict rule):</div>
        <table style="margin-top:8px"><tr><th>Arm</th><th>First run</th><th>Dec 18 run</th></tr>${recRows}</table>
        <div class="rb-note" style="margin-top:6px">Across the 4 TypeScript cases in the Dec 18 run: Blitz 2/4, plain one-shot 2/4, plain
          six-call 2/4 — on <code>ufo-5cd9e67</code> plain AI caught the bug and Blitz missed it. Full tables: docs/results.md.
          ${esc(d.license)}.</div>
      </div>
      <div class="rb-card">
        <h2><span class="step">1</span>The real fix</h2>
        <div>Buggy commit <a href="${esc(d.buggy_url)}" target="_blank" rel="noopener"><code>${esc(d.buggy.slice(0, 7))}</code></a>
          → fixed commit <a href="${esc(d.fixed_url)}" target="_blank" rel="noopener"><code>${esc(d.fixed.slice(0, 7))}</code></a>.
          <code>parseQuery</code> built its result on <code>{}</code>, so keys like <code>toString</code> or <code>constructor</code>
          collided with <code>Object.prototype</code>.</div>
        <pre>${diffHtml}</pre>
      </div>
      <div class="rb-card">
        <h2><span class="step">2</span>The project's own tests missed it</h2>
        <div><code>${esc(E)}</code> (the buggy commit's file — what the benchmark's "existing tests" arm ran) on the
          <strong>buggy</strong> commit: ${rb ? cell(rb[E], "pass") : cell(null)}${rb && kindOf(rb[E]) === "pass" ? " — green, so the bug ships." : ""}</div>
      </div>
      <div class="rb-card">
        <h2><span class="step">3</span>The tests Blitz wrote (Vitest)</h2>
        ${d.blitz_tests.map((t, i) => `<div class="rb-note">${esc(t.source)}</div><pre>${esc(t.code)}</pre>
          <button class="btn sm primary" data-dl="${i}" type="button">Download test (${esc(t.path.split("/").pop())})</button>`).join('<div style="height:12px"></div>')}
      </div>
      <div class="rb-card ${found ? "rb-found" : ""}">
        <h2><span class="step">4</span>Watch them catch the bug</h2>
        <table>
          <tr><th>Test</th><th>Buggy commit <code>${esc(d.buggy.slice(0, 7))}</code> <span class="rb-note">should FAIL by assertion</span></th>
            <th>Fixed commit <code>${esc(d.fixed.slice(0, 7))}</code> <span class="rb-note">should PASS</span></th></tr>
          ${d.blitz_tests.map((t) => `<tr><td><code>${esc(t.path)}</code></td><td>${cell(rb && rb[t.path], "fail")}</td><td>${cell(rf && rf[t.path], "pass")}</td></tr>`).join("")}
        </table>
        <div class="rb-verdict">${found == null ? '<span class="wait">Checking…</span>'
          : found ? "✅ Verified finding: your tests miss a real bug, and these tests catch it" : "No verified finding"}</div>
        ${found ? `<div class="ok">Run live in your browser: the exact saved tests fail by assertion on the buggy commit and pass on the
          fixed one — the same verdicts real Vitest gave in the recorded benchmark run.</div>` : ""}
        <details style="margin-top:8px"><summary>test output on the buggy commit</summary><pre>${esc(rb ? d.blitz_tests.map((t) => rb[t.path].output).join("\n\n") : "not run yet")}</pre></details>
        <div class="rb-note" style="margin-top:6px">Runtime: ${runtime}${S.ms != null ? ` · both commits checked in ${(S.ms / 1000).toFixed(1)} s` : ""}.
          It runs ufo's unmodified source; it is not real Vitest: the shim implements describe / test / expect with the matchers
          these tests use (toBe, toMatchObject, .not, …), and a failed expect counts as an assertion failure, anything else as a crash.</div>
      </div>
      <div class="rb-card ${ctrl ? "rb-clean" : ""}">
        <h2>Control: the same check on the fixed commit</h2>
        <div>Blitz reports a finding only when a test fails by assertion on the code being checked. Here the code being checked is
          the <strong>fixed</strong> commit: existing tests ${rf ? cell(rf[E], "pass") : cell(null)},
          Blitz's tests ${rf ? d.blitz_tests.map((t) => cell(rf[t.path], "pass")).join(", ") : cell(null)}.</div>
        <div class="rb-verdict">${ctrl == null ? '<span class="wait">Checking…</span>'
          : ctrl ? "No verified finding — nothing to fix." : "Unexpected: something fails on the fixed commit (see above)."}</div>
        <div class="rb-note">What this shows: the check does not cry wolf on correct code. What it doesn't: it is not a fresh Blitz
          run on the fixed commit (that would need AI calls).</div>
      </div>`;
    root.querySelectorAll("[data-dl]").forEach((b) => b.onclick = () => {
      const t = d.blitz_tests[+b.dataset.dl];
      const url = URL.createObjectURL(new Blob([t.code], { type: "text/typescript" }));
      const a = Object.assign(document.createElement("a"), { href: url, download: t.path.split("/").pop() });
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
  }

  async function runAll() {
    const d = S.data;
    const tests = { [d.existing_tests.path]: d.existing_tests.code };
    for (const t of d.blitz_tests) tests[t.path] = t.code;
    try {
      S.tsVersion = (await call("ready", [], 180000)).version;
      render();
      const t0 = performance.now();
      for (const v of ["buggy", "fixed"]) {
        const r = await call("run", [d.files[v], tests], 20000);
        S.runs[v] = r.per_file;
        render();
      }
      S.ms = Math.round(performance.now() - t0);
    } catch (e) { S.err = e.message; }
    render();
  }

  document.addEventListener("DOMContentLoaded", async () => {
    const style = document.createElement("style");
    style.textContent = window.BlitzRealbugCSS || "";
    document.head.appendChild(style);
    const ws = document.querySelector(".workspace");
    if (ws) ws.style.display = "none";
    const root = document.createElement("section");
    root.id = "realbug";
    root.innerHTML = '<div class="rb-note">Loading the real bug…</div>';
    (ws ? ws.parentNode : document.body).insertBefore(root, ws || null);
    try {
      S.data = await (await fetch("realbug-ts.json")).json();
    } catch (e) {
      root.innerHTML = `<div class="rb-card">Could not load realbug-ts.json: ${esc(e.message)}</div>`;
      return;
    }
    render();
    runAll();
  });
})();
