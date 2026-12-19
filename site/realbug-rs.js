/*
 * Rust "Real bug" example on live.html (?example=realbug-rs): semver's real regression
 * rs-semver-d92a4d8, which Blitz caught in the Dec 19 Rust rerun (strict, no-key replay). RECORDED:
 * cargo can't run in a browser, so the page shows the cargo test output stored by
 * scripts/build_realbug.py (Blitz's saved test, run with real cargo on both commits). No key, no
 * AI call, nothing executed here.
 */
(function () {
  if (new URLSearchParams(location.search).get("example") !== "realbug-rs") return;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function render(d) {
    const root = document.getElementById("realbug");
    const rb = d.recorded_runs.buggy, rf = d.recorded_runs.fixed;
    const found = rb.status === "fail" && rb.kind === "assertion" && rf.status === "pass";
    const rec = d.recorded;
    const recRows = rec.rows.map((k) => `<tr><td>${esc(k)}</td>
      <td>${rec.before[k] ? '<span class="ok">caught</span>' : "missed"}</td>
      <td>${rec.after[k] ? '<span class="ok">caught</span>' : "missed"}</td></tr>`).join("");
    const diffHtml = d.diff.split("\n").map((l) => `<span class="${l.startsWith("+") && !l.startsWith("+++") ? "add" : l.startsWith("-") && !l.startsWith("---") ? "del" : ""}">${esc(l)}</span>`).join("\n");
    const when = (d.recorded_at || "").replace("T", " ").replace("+00:00", " UTC");
    root.innerHTML = `
      <h1>Real bug (Rust): ${esc(d.repo)} — ${esc(d.title)}</h1>
      <div class="rb-card rb-found" style="border-width:2px">
        <div class="rb-verdict">Recorded run — cargo can't run in the browser</div>
        <div>The cargo test output below was recorded with real <code>cargo test</code> on both commits (${esc(when)}). Nothing runs on
          this page, no key, no AI call. <a href="live.html?example=realbug">Python real bug (runs live) →</a> ·
          <a href="live.html?example=realbug-ts">TypeScript real bug (runs live) →</a></div>
        <div class="rb-verdict" style="margin-top:10px">${found ? "✅ Verified finding (recorded): the project's tests miss a real bug, and Blitz's test catches it" : "No verified finding"}</div>
      </div>
      <div class="rb-card">
        <h2>Where this comes from and how it was chosen</h2>
        <div>From Blitz's 5 real Rust bug fixes (3 smoke cases + 2 held-out), rerun on Dec 19 after the Rust fixes (Blitz 0/5 → 3/5,
          strict, no-key replay). Of the 3 bugs Blitz caught there while both plain-AI arms missed, this is the one whose catch
          does not depend on the mutation operator added after the diagnosis (the planted bug that led to it existed before; a
          judging bug hid it) and has the shortest test. Recorded verdicts (strict rule):</div>
        <table style="margin-top:8px"><tr><th>Arm</th><th>Dec 18 run</th><th>Dec 19 rerun</th></tr>${recRows}</table>
        <div class="rb-note" style="margin-top:6px">Note the loss: plain AI with 6 calls caught this bug in the Dec 18 run, and missed it
          in the rerun. The 5 Rust cases were used to diagnose the fixes, so the rerun is not an unseen-data result; Rust stays beta.
          Details: docs/rust.md. ${esc(d.license)}.</div>
      </div>
      <div class="rb-card">
        <h2><span class="step">1</span>The real fix</h2>
        <div>Buggy commit <a href="${esc(d.buggy_url)}" target="_blank" rel="noopener"><code>${esc(d.buggy.slice(0, 7))}</code></a>
          → fixed commit <a href="${esc(d.fixed_url)}" target="_blank" rel="noopener"><code>${esc(d.fixed.slice(0, 7))}</code></a>.
          An empty string was reported as "unexpected end of input while parsing major version number" instead of the dedicated
          <code>ErrorKind::Empty</code> error.</div>
        <pre>${diffHtml}</pre>
      </div>
      <div class="rb-card">
        <h2><span class="step">2</span>The project's own tests missed it</h2>
        <div>semver's existing tests pass on the buggy commit (recorded in both benchmark runs: the "existing tests" arm missed the bug).</div>
      </div>
      <div class="rb-card">
        <h2><span class="step">3</span>The test Blitz wrote</h2>
        <div class="rb-note">${esc(d.blitz_test.source)} · placed in <code>${esc(d.file)}</code> inside
          <code>#[cfg(test)] mod blitz_tests { use super::*; … }</code></div>
        <pre>${esc(d.blitz_test.code)}</pre>
        <button class="btn sm primary" id="rb-download" type="button">Download test (blitz_tests.rs)</button>
      </div>
      <div class="rb-card ${found ? "rb-found" : ""}">
        <h2><span class="step">4</span>It catches the bug (recorded cargo output)</h2>
        <div><strong>Buggy commit <code>${esc(d.buggy.slice(0, 7))}</code></strong> · <code>${esc(rb.command)}</code> ·
          <span class="${rb.status === "fail" ? "ok" : "bad"}">❌ FAILED (assertion)</span></div>
        <pre>${esc(rb.output)}</pre>
        <div><strong>Fixed commit <code>${esc(d.fixed.slice(0, 7))}</code></strong> · <code>${esc(rf.command)}</code> ·
          <span class="${rf.status === "pass" ? "ok" : "bad"}">✅ PASSED</span></div>
        <pre>${esc(rf.output)}</pre>
      </div>
      <div class="rb-card ${rf.status === "pass" ? "rb-clean" : ""}">
        <h2>Control: the same check on the fixed commit (recorded)</h2>
        <div>Blitz reports a finding only when a test fails by assertion on the code being checked. On the fixed commit the same
          test passes (above), so: </div>
        <div class="rb-verdict">${rf.status === "pass" ? "No verified finding — nothing to fix." : "Unexpected: the test fails on the fixed commit."}</div>
        <div class="rb-note">What this shows: the check does not cry wolf on correct code. What it doesn't: it is not a fresh Blitz run
          on the fixed commit.</div>
      </div>`;
    document.getElementById("rb-download").onclick = () => {
      const body = `#[cfg(test)]\nmod blitz_tests {\n    use super::*;\n\n${d.blitz_test.code.split("\n").map((l) => (l.trim() ? "    " + l : l)).join("\n")}\n}\n`;
      const url = URL.createObjectURL(new Blob([body], { type: "text/x-rust" }));
      const a = Object.assign(document.createElement("a"), { href: url, download: "blitz_tests.rs" });
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    };
  }

  document.addEventListener("DOMContentLoaded", async () => {
    const style = document.createElement("style");
    style.textContent = window.BlitzRealbugCSS || "";
    document.head.appendChild(style);
    const ws = document.querySelector(".workspace");
    if (ws) ws.style.display = "none";
    const root = document.createElement("section");
    root.id = "realbug";
    root.innerHTML = '<div class="rb-note">Loading the recorded run…</div>';
    (ws ? ws.parentNode : document.body).insertBefore(root, ws || null);
    try { render(await (await fetch("realbug-rs.json")).json()); }
    catch (e) { root.innerHTML = `<div class="rb-card">Could not load realbug-rs.json: ${esc(e.message)}</div>`; }
  });
})();
