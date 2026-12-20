/*
 * Real-PR example on live.html (?example=realpr-pathe): unjs/pathe PR #241, a real merged
 * pull request, from Blitz's recorded run on 10 recently merged open-source PRs (Dec 20,
 * benchmarks/real_prs_results.json + benchmarks/real_prs_logs/pathe-pr241.json).
 * RECORDED: nothing runs on this page, no key, no AI call. The diff, the mutant, the test
 * Blitz wrote and the run numbers are the recorded run's; the raw vitest output was captured
 * by replaying the recorded test and the recorded mutant on the PR's merge commit.
 */
(function () {
  if (new URLSearchParams(location.search).get("example") !== "realpr-pathe") return;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function diffHtml(diff) {
    return diff.split("\n").map((l) => {
      const cls = l.startsWith("+") && !l.startsWith("+++") ? "add"
        : l.startsWith("-") && !l.startsWith("---") ? "del"
        : l.startsWith("@@") || l.startsWith("diff --git") ? "hunk" : "";
      return `<span class="${cls}">${esc(l)}</span>`;
    }).join("\n");
  }

  function render(d) {
    const root = document.getElementById("realpr");
    const v = d.verdicts, s = d.run_summary, m = d.mutant;
    const prShort = d.merge_commit.slice(0, 7), baseShort = d.base_commit.slice(0, 7);
    const merged = (d.merged_at || "").slice(0, 10);
    const wall = s.wall_s != null ? `${s.wall_s.toFixed(1)} s` : "—";
    const first = s.first_verified_ms != null ? `${(s.first_verified_ms / 1000).toFixed(1)} s` : "—";
    root.innerHTML = `
      <h1>Real merged PR: ${esc(d.repo)} #${esc(d.pr)} — ${esc(d.title)}</h1>
      <div class="rb-card rb-found" style="border-width:2px">
        <div class="rb-verdict" style="margin-top:0">${esc(d.label)}</div>
        <div>A real pull request merged into <a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.repo)}#${esc(d.pr)}</a>
          (${esc(merged)}). Blitz ran on the PR's diff with the PR bot's default command, recorded on Dec 20.
          <strong>Nothing runs on this page, no key, no AI call.</strong></div>
        <div class="rb-verdict">✅ Mutation score ${esc(s.score_before)}% → ${esc(s.score_after)}% · ${esc(s.verified_tests)} verified test</div>
        <div>Blitz found 1 mutant the PR's own tests missed, wrote 1 test for it, and proved it: it
          <strong>fails by assertion on the planted regression</strong> and <strong>passes on the PR's code</strong>.
          Delivered: mutation score ${esc(s.score_before)}% → ${esc(s.score_after)}%, 1 verified test
          (<code>test/blitz__path.test.ts</code>, first verified at ${esc(first)}; complete run ${esc(wall)},
          ${esc(s.calls)} AI calls, ${Number(s.tokens).toLocaleString("en-US")} tokens, est. $${esc(Number(s.est_cost_usd).toFixed(2))}).</div>
        <div class="rb-note" style="margin-top:6px">Why this PR: from a frozen list of 10 recently merged open-source PRs
          (selection rule and the other 9 results: docs/real-prs.md). This was the clearest hit — one missed
          behaviour, one short test, and it reproduces in under a second. It is one case, not a benchmark average.</div>
      </div>
      <div class="rb-card">
        <h2><span class="step">1</span>The real PR diff</h2>
        <div><a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.repo)}#${esc(d.pr)}</a> ·
          base <code>${esc(baseShort)}</code> → merge commit <code>${esc(prShort)}</code> ·
          <code>src/_path.ts</code> + <code>test/index.spec.ts</code> (the PR's own tests are in the same diff).
          The PR aligned <code>dirname</code>/<code>parse</code>/<code>extname</code> with node for consecutive and trailing slashes.</div>
        <pre>${diffHtml(d.diff)}</pre>
      </div>
      <div class="rb-card">
        <h2><span class="step">2</span>The behaviour its tests missed</h2>
        <div>${esc(d.missed_behaviour.what)}</div>
        <div class="rb-note" style="margin-top:6px">Blitz's verdict on the missed mutant: ${esc(d.missed_behaviour.reason)}</div>
        <div class="rb-note">Why it matters: ${esc(d.missed_behaviour.why_matters)}</div>
        <div style="margin-top:8px">The difference, on one call — <code>parse("./myfile.html")</code>:</div>
        <table style="margin-top:6px">
          <tr><th>Code</th><th><code>parse("./myfile.html")</code></th></tr>
          <tr><td>PR's code (correct)</td><td><code>${esc(d.missed_behaviour.breaking.original)}</code></td></tr>
          <tr><td>Planted regression</td><td><code>${esc(d.missed_behaviour.breaking.mutant)}</code></td></tr>
        </table>
        <div style="margin-top:12px"><strong>${esc(v.own_tests_on_mutant.title)}</strong> ·
          <code>${esc(v.own_tests_on_mutant.command)}</code> ·
          <span class="ok">✅ ${v.own_tests_on_mutant.status === "pass" ? "PASSED — the project's tests miss it" : "FAILED"}</span></div>
        <pre>${esc(v.own_tests_on_mutant.output)}</pre>
      </div>
      <div class="rb-card">
        <h2><span class="step">3</span>The mutant Blitz planted</h2>
        <div><code>${esc(m.file)}:${esc(m.line)}</code> — one operator, <code>&amp;&amp;</code> → <code>||</code>, in <code>parse()</code>.
          The guard that clears <code>dir</code> only when the path has no directory segment now also fires when
          <code>dir === "."</code>, so every relative path starting with <code>./</code> gets <code>dir: ""</code> instead of <code>"."</code>.</div>
        <pre><span class="del">- ${esc(m.before)}</span>
<span class="add">+ ${esc(m.after)}</span></pre>
        <div class="rb-note">Smart mutant #7, requested from Nexus for the changed lines and judged missed by the PR's 413 tests
          (13 of 14 mutants were caught by the PR's tests: score ${esc(s.score_before)}%).</div>
      </div>
      <div class="rb-card rb-found">
        <h2><span class="step">4</span>The one verified test Blitz wrote</h2>
        <div class="rb-note">File <code>${esc(d.blitz_test.file)}</code> · written by <code>${esc(d.blitz_test.model)}</code> ·
          first verified at ${esc(first)} · verified: passes on the PR's code and fails by assertion on the planted bug.</div>
        <pre>${esc(d.blitz_test.code)}</pre>
        <button class="btn sm primary" id="rp-download" type="button">Download test (blitz__path.test.ts)</button>
      </div>
      <div class="rb-card rb-found">
        <h2><span class="step">5</span>The recorded verdicts (raw vitest output)</h2>
        <div class="rb-note">${esc(v.note)}</div>
        <div style="margin-top:10px"><strong>${esc(v.pr_code.title)}</strong> ·
          <code>${esc(v.pr_code.command)}</code> ·
          <span class="${v.pr_code.status === "pass" ? "ok" : "bad"}">${v.pr_code.status === "pass" ? "✅ PASSED" : "❌ FAILED"}</span></div>
        <pre>${esc(v.pr_code.output)}</pre>
        <div><strong>${esc(v.mutant.title)}</strong> ·
          <code>${esc(v.mutant.command)}</code> ·
          <span class="${v.mutant.status === "fail_assertion" ? "ok" : "bad"}">${v.mutant.status === "fail_assertion" ? "❌ FAILED (assertion)" : "unexpected"}</span></div>
        <pre>${esc(v.mutant.output)}</pre>
      </div>
      <div class="rb-card rb-clean">
        <h2>Control: the same test on the PR's code</h2>
        <div>Blitz reports a finding only when a test fails by assertion on the code being checked and passes on
          the code as written. On the PR's merge commit the same test passes (raw output above), so:
          <strong>No verified finding on the PR's code — nothing to fix there.</strong></div>
        <div class="rb-note">What this shows: the check does not cry wolf on the code as merged. What it doesn't:
          it is not a fresh Blitz run on the PR — it is the recorded Dec 20 run.</div>
      </div>
      <div class="rb-card">
        <h2>Where this comes from</h2>
        <div>Run command: <code>${esc(d.command)}</code>. Frozen list and selection rule:
          <code>benchmarks/real_prs_cases.json</code> (commit a21c6c4, before any run). Raw run output:
          <code>benchmarks/real_prs_results.json</code>, <code>benchmarks/real_prs_logs/pathe-pr241.log/.json</code>;
          all 10 PRs, including the weak outcomes: <code>docs/real-prs.md</code>.
          Models: ${esc((s.models || []).join(", "))} (Nexus Auto). pathe is MIT-licensed.</div>
      </div>`;
    document.getElementById("rp-download").onclick = () => {
      const url = URL.createObjectURL(new Blob([d.blitz_test.code], { type: "text/plain" }));
      const a = Object.assign(document.createElement("a"), { href: url, download: "blitz__path.test.ts" });
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    };
  }

  document.addEventListener("DOMContentLoaded", async () => {
    const style = document.createElement("style");
    style.textContent = (window.BlitzRealbugCSS || "").replaceAll("#realbug", "#realpr") +
      "\n#realpr .hunk{color:var(--muted)}\n";
    document.head.appendChild(style);
    const ws = document.querySelector(".workspace");
    if (ws) ws.style.display = "none";
    const root = document.createElement("section");
    root.id = "realpr";
    root.innerHTML = '<div class="rb-note">Loading the recorded run…</div>';
    (ws ? ws.parentNode : document.body).insertBefore(root, ws || null);
    try { render(await (await fetch("realpr-pathe.json")).json()); }
    catch (e) { root.innerHTML = `<div class="rb-card">Could not load realpr-pathe.json: ${esc(e.message)}</div>`; }
  });
})();
