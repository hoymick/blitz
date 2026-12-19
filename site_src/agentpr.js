/*
 * "Referee for AI coding agents" demo on live.html (?example=agent-pr): the bundled agent-pr
 * example is a synthetic pull request written in an AI coding agent's style (code + the agent's
 * own tests + "All tests pass ✅ ready to merge"). This script only adds the PR header and the
 * verdict banner; the run itself is the normal live flow (auto-started on page load):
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
  const S = { ex: null, run: null, fix: null, t0: performance.now() };

  const CSS = `
  #agentpr{max-width:1240px;margin:16px auto 0;padding:0 24px}
  #agentpr .ap-card{border:1px solid var(--line);border-radius:var(--radius);background:var(--cell);padding:14px 18px}
  #agentpr .ap-title{font-weight:700;color:var(--text);font-size:16px}
  #agentpr .ap-msg{margin-top:8px;padding:10px 12px;border-radius:10px;background:var(--bg-2);border:1px solid var(--line);white-space:pre-wrap;font-size:13.5px;color:var(--text-2)}
  #agentpr .ap-who{font-size:12px;color:var(--muted);margin-top:6px}
  #agentpr .ap-verdict{margin-top:12px;padding:12px 14px;border-radius:10px;font-size:16.5px;font-weight:700;color:var(--text);border:1px solid var(--line)}
  #agentpr .ap-verdict.found{background:var(--brand-soft);border-color:var(--brand-border)}
  #agentpr .ap-verdict.clean{background:#F0FDF4;border-color:#BBF7D0}
  #agentpr .ap-sub{font-size:12.5px;font-weight:500;color:var(--muted);margin-top:4px}
  `;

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
    if (!S.ex) { root.remove(); return; }
    render();
  });
})();
