/*
 * "Referee for AI coding agents" demo on live.html (?example=agent-pr): the bundled agent-pr
 * example is a synthetic pull request written in an AI coding agent's style (code + the agent's
 * own tests + "All tests pass ✅ ready to merge"). This script adds the PR header, the recorded
 * full-pytest block (first verdict on the page, from a real full-pytest execution at build time —
 * scripts/build_realbug.py writes agentpr-pytest.json; scripts/replay_agent_pr.py replays it with
 * no key) and the live verdict banner; the run itself is the normal live flow (auto-started):
 *   - the agent's tests and the planted-bug verdicts: precomputed (deterministic, labelled) and
 *     then re-judged live in the browser (MicroPython), like every bundled example
 *   - the swarm writing tests: live AI (free demo key) or the recorded replies when the demo AI
 *     is busy (labelled), every test verified in the browser
 * The numbers in the banner come from the run: holes = lines where a planted bug survived the
 * agent's tests; proven tests = unique tests that failed on a planted bug and passed on the code.
 */
(function () {
  if (new URLSearchParams(location.search).get("example") !== "agent-pr") return;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const S = { ex: null, run: null, fix: null, rec: null, t0: performance.now() };

  const CSS = `
  #agentpr{max-width:1240px;margin:16px auto 0;padding:0 24px}
  #agentpr .ap-card{border:1px solid var(--line);border-radius:var(--radius);background:var(--cell);padding:14px 18px;margin-top:12px}
  #agentpr .ap-title{font-weight:700;color:var(--text);font-size:16px}
  #agentpr .ap-msg{margin-top:8px;padding:10px 12px;border-radius:10px;background:var(--bg-2);border:1px solid var(--line);white-space:pre-wrap;font-size:13.5px;color:var(--text-2)}
  #agentpr .ap-who{font-size:12px;color:var(--muted);margin-top:6px}
  #agentpr .ap-verdict{margin-top:12px;padding:12px 14px;border-radius:10px;font-size:16.5px;font-weight:700;color:var(--text);border:1px solid var(--line)}
  #agentpr .ap-verdict.found{background:var(--brand-soft);border-color:var(--brand-border)}
  #agentpr .ap-verdict.clean{background:#F0FDF4;border-color:#BBF7D0}
  #agentpr .ap-sub{font-size:12.5px;font-weight:500;color:var(--muted);margin-top:4px}
  #agentpr .ap-full{margin-top:14px;padding:12px 14px;border-radius:10px;background:var(--brand-soft);border:1px solid var(--brand-border);font-size:15px;font-weight:700;color:var(--text)}
  #agentpr table{border-collapse:collapse;width:100%;font-size:13px;margin-top:8px}
  #agentpr td,#agentpr th{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
  #agentpr .ok{color:var(--caught);font-weight:700} #agentpr .bad{color:var(--missed);font-weight:700}
  #agentpr pre{background:var(--bg-2);border:1px solid var(--line);border-radius:8px;padding:10px 12px;overflow:auto;font:12px/1.5 var(--mono);margin:6px 0;max-height:260px}
  #agentpr code{font:12.5px var(--mono)}
  `;

  // the recorded full-pytest block (agentpr-pytest.json, built by scripts/build_realbug.py from a
  // real full-pytest execution; replayed by scripts/replay_agent_pr.py with no key)
  function fullCard() {
    const r = S.rec;
    if (!r) return "";
    const row = (b) => {
      const t = b.blitz_test;
      return `<tr><td>Planted bug, line ${b.line}: <code>${esc(b.before.trim())}</code> → <code>${esc(b.after.trim())}</code></td>
        <td><span class="ok">✅ ${b.agent_tests_on_bug.passed} passed</span></td>
        <td>${t ? `<span class="bad">❌ FAILED (assertion)</span>` : '<span class="ap-who">no proven test</span>'}</td>
        <td>${t ? `<span class="ok">✅ PASSED</span>` : ""}</td></tr>
        ${t ? `<tr><td colspan="4"><details><summary>Raw pytest output — Blitz's test on this bug</summary>
          <pre>${esc((t.on_bug.output || "").trim())}</pre></details></td></tr>` : ""}`;
    };
    return `<div class="ap-card">
      <div class="ap-title">Full pytest run (recorded) · replay with no key</div>
      <div class="ap-full">✅ The agent's own tests pass on the bugged code — the bug ships — and every
        proven Blitz test FAILS by assertion on its bug and PASSES on the agent's code.</div>
      <table>
        <tr><th>Planted bug</th><th>Agent's own tests (on the bug)</th><th>Blitz's test on the bug</th><th>Blitz's test on the agent's code</th></tr>
        ${r.bugs.map(row).join("")}
      </table>
      <div class="ap-who">${esc(r.note)} Exact command, per test file:
        <code>${esc(r.command)}</code>. Replay all of it locally, no key:
        <code>${esc(r.replay_cmd)}</code>. The run below re-verifies every test live in your browser
        (fast check), and the swarm's AI replies are live or recorded, labelled.</div>
    </div>`;
  }

  function holes() {
    const ms = (S.run && S.run.mutants) || [];
    const missed = ms.filter((m) => m.status === "missed");
    return { lines: [...new Set(missed.map((m) => m.line))].sort((a, b) => a - b), bugs: missed.length, total: ms.length };
  }

  function render() {
    const root = document.getElementById("agentpr");
    if (!root || !S.ex) return;
    const a = S.ex.agent || {};
    const h = S.run ? holes() : null;
    const secs = ((performance.now() - S.t0) / 1000).toFixed(1);
    let verdict, cls = "", sub = "";
    if (!S.run) {
      verdict = "Blitz is checking the agent's tests…";
    } else if (!h.lines.length) {
      verdict = "Agent's tests: no holes found — every planted bug was caught";
      cls = "clean";
    } else if (!S.fix) {
      verdict = `Agent's tests: ${h.lines.length} hole${h.lines.length === 1 ? "" : "s"} found · writing tests…`;
      cls = "found";
      sub = `${h.bugs} of ${h.total} planted bugs survive the agent's tests (lines ${h.lines.join(", ")}). The swarm is writing tests now.`;
    } else {
      const n = S.fix.unique_tests;
      verdict = `Agent's tests: ${h.lines.length} hole${h.lines.length === 1 ? "" : "s"} found · ${n} proven test${n === 1 ? "" : "s"} added`;
      cls = "found";
      sub = `Each added test fails on a planted bug and passes on the agent's code, verified in your browser. ` +
        `AI replies: ${S.fix.recorded ? "recorded earlier for this example (the free demo AI was busy)" : "live (free demo key)"}. ` +
        `Mutation score ${S.fix.score_before}% → ${S.fix.score_after}%. Verdict after ${S.fixAt} s.`;
    }
    root.innerHTML = `<div class="ap-card">
      <div class="ap-title">🤖 Pull request: ${esc(a.title || S.ex.name)}</div>
      <div class="ap-msg">${esc(a.message || "")}</div>
      <div class="ap-who">${esc(a.note || "")} The code and the agent's tests are in the editor below. The planted-bug verdicts
        are precomputed for this bundled example (deterministic) and re-checked live in your browser.</div>
      ${fullCard()}
      <div class="ap-verdict ${cls}">${esc(verdict)}${sub ? `<div class="ap-sub">${esc(sub)}</div>` : ""}</div>
    </div>`;
    void secs;
  }

  window.addEventListener("blitz-run-done", (e) => {
    if (e.detail.example !== "agent-pr") return;
    S.run = e.detail;
    S.fix = null;
    render();
  });
  window.addEventListener("blitz-fix-done", (e) => {
    if (e.detail.example !== "agent-pr") return;
    S.fix = e.detail;
    S.fixAt = ((performance.now() - S.t0) / 1000).toFixed(1);
    render();
  });

  document.addEventListener("DOMContentLoaded", async () => {
    const style = document.createElement("style");
    style.textContent = CSS;
    document.head.appendChild(style);
    const ws = document.querySelector(".workspace");
    const root = document.createElement("section");
    root.id = "agentpr";
    (ws ? ws.parentNode : document.body).insertBefore(root, ws || null);
    try {
      const idx = await (await fetch("replays/index.json")).json();
      S.ex = idx.examples.find((x) => x.id === "agent-pr") || null;
    } catch (_) { S.ex = null; }
    try { S.rec = await (await fetch("agentpr-pytest.json")).json(); } catch (_) { S.rec = null; }
    if (!S.ex) { root.remove(); return; }
    render();
  });
})();
