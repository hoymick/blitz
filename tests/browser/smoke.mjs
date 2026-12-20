// Browser smoke test (Chrome via Playwright) for the static demo site, run in CI.
//
//   python tests/browser/site_server.py 8765 &      # site/ with production headers (CSP) + a demo-AI stub
//   node tests/browser/smoke.mjs http://127.0.0.1:8765
//
// It opens live.html's Python, TypeScript and Rust tabs, the agent-PR demo, and the three real-bug
// pages, and ASSERTS the actual verdicts each shows (not just that the page loaded), each within
// 60 s. No key and no AI: the demo-AI stub reports "paused", so pages use the recorded AI replies
// and verify every test live in the browser (the production fallback path). Exits 1 on any failure.
import { chromium } from "playwright";

const BASE = process.argv[2] || "http://127.0.0.1:8765";
const LIMIT = 60000;
const results = [];
const browser = await chromium.launch();

async function check(name, path, fn) {
  const ctx = await browser.newContext({ viewport: { width: 1300, height: 1000 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error" && /Content Security Policy|Refused to/.test(m.text())) errors.push(m.text()); });
  const t0 = Date.now();
  try {
    await page.goto(BASE + path);
    const detail = await fn(page);
    if (errors.length) throw new Error("page errors: " + errors.join(" | ").slice(0, 400));
    results.push({ name, ok: true, s: (Date.now() - t0) / 1000, detail });
  } catch (e) {
    results.push({ name, ok: false, s: (Date.now() - t0) / 1000, detail: String(e.message || e).slice(0, 600) });
  }
  await ctx.close();
}
const text = (page, sel) => page.evaluate((s) => (document.querySelector(s) || {}).innerText || "", sel);
const waitText = (page, sel, re, timeout = LIMIT) =>
  page.waitForFunction(([s, src]) => new RegExp(src).test((document.querySelector(s) || {}).innerText || ""), [sel, re.source], { timeout });

// Python tab: the bundled example runs on load; the proof card shows a test that FAILS on the
// planted bug and PASSES on the real code (verified in the browser)
await check("Python tab (vote): proof card", "/live.html?example=vote", async (page) => {
  // the fast check (MicroPython) and the pytest re-check finish in either order: wait for both
  // verdicts, not just the FAILED/PASSED lines (which the pytest event alone already shows)
  await waitText(page, "#proof-card", /fast check ✓[\s\S]*full pytest ✓/);
  const t = await text(page, "#proof-card");
  if (!/FAILED[\s\S]*PASSED/.test(t)) throw new Error("proof card without FAILED/PASSED: " + t.slice(0, 300));
  return t.split("\n").slice(0, 2).join(" · ");
});

// Real merged PR (unjs/pathe #241): recorded Blitz run — diff, mutant, verified test, raw verdicts
await check("Real merged PR (unjs/pathe #241, recorded)", "/live.html?example=realpr-pathe", async (page) => {
  await waitText(page, "#realpr", /Real merged PR · recorded Blitz run · Dec 20/);
  const t = await text(page, "#realpr");
  if (!/Mutation score 93% → 100% · 1 verified test/.test(t)) throw new Error("delivered line missing: " + t.slice(0, 300));
  if (!/blitz_7 preserves '.' as parse\(\)\.dir/.test(t)) throw new Error("verified test missing");
  if (!/1 passed \(1\)/.test(t)) throw new Error("PASS on PR code missing");
  if (!/AssertionError: expected '' to be '\.'/.test(t) || !/1 failed \(1\)/.test(t)) throw new Error("FAIL by assertion on mutant missing");
  if (!/413 passed \(413\)/.test(t)) throw new Error("PR's own tests passing on the mutant missing");
  if (!/No verified finding on the PR's code/.test(t)) throw new Error("clean control missing");
  if (!(await page.locator("#rp-download").count())) throw new Error("Download test button missing");
  const dl = page.waitForEvent("download", { timeout: 5000 });
  await page.click("#rp-download");
  const name = (await dl).suggestedFilename();
  if (name !== "blitz__path.test.ts") throw new Error("download name: " + name);
  return "recorded: 93% → 100%, 1 verified test, PASS on PR / FAIL (assertion) on mutant";
});

// the examples list: the real merged PR is first, the synthetic agent-PR demo is second and labelled
await check("Examples list: real PR first, synthetic agent-PR second", "/live.html?example=vote", async (page) => {
  await page.waitForFunction(() => document.querySelectorAll("#examples .ex-card").length >= 2, null, { timeout: LIMIT });
  const cards = await page.evaluate(() => [...document.querySelectorAll("#examples .ex-card")].slice(0, 2).map((c) => c.innerText.replace(/\s+/g, " ")));
  if (!/^Real merged PR · unjs\/pathe #241/.test(cards[0])) throw new Error("first example is not the real PR: " + cards[0]);
  if (!/^AI agent's PR \(synthetic\)/.test(cards[1])) throw new Error("second example is not the synthetic agent-PR demo: " + cards[1]);
  await page.locator("#examples .ex-card").first().click();
  await page.waitForURL(/example=realpr-pathe/, { timeout: 10000 });
  return cards[0].slice(0, 60) + " | " + cards[1].slice(0, 40);
});

// the referee demo: the agent's tests have holes; Blitz adds proven tests
await check("Agent PR demo: recorded full pytest + live verdict", "/live.html?example=agent-pr", async (page) => {
  // the recorded full-pytest block is up front: both labels and the recorded verdicts
  await waitText(page, "#agentpr", /Full pytest run \(recorded\) · replay with no key/);
  const rec = await text(page, "#agentpr");
  if (!/The agent's own tests pass on the bugged code/.test(rec)) throw new Error("recorded block verdict: " + rec.slice(0, 400));
  if (!/\d+ passed/.test(rec) || !/FAILED \(assertion\)/.test(rec) || !replayAgentOk(rec)) throw new Error("recorded block rows: " + rec.slice(0, 400));
  // wait for the live verdict banner too, THEN compare DOM order (indexOf is -1 before it renders)
  await waitText(page, "#agentpr", /Agent's tests: \d+ holes? found · \d+ proven tests? added/);
  const t = await text(page, "#agentpr");
  if (t.indexOf("Full pytest run (recorded)") > t.indexOf("Agent's tests:")) throw new Error("recorded block not up front");
  const m = t.match(/Agent's tests: (\d+) holes? found · (\d+) proven tests? added/);
  if (!m || +m[1] < 1 || +m[2] < 1) throw new Error("no holes / no proven tests: " + t.slice(0, 300));
  return m[0] + " · " + (t.match(/Full pytest run \(recorded\) · replay with no key/) || [])[0];
});
function replayAgentOk(rec) { return /replay_agent_pr\.py/.test(rec) && /python -m pytest/.test(rec); }

// TypeScript tab: real-Vitest verdicts shown, then re-judged live in the browser; they must agree
await check("TypeScript tab (checkout): live verdicts", "/live.html?example=checkout", async (page) => {
  await page.waitForFunction(() => document.querySelector(".ex-card.active") && !document.getElementById("run").disabled, null, { timeout: LIMIT });
  await page.click("#run");
  await waitText(page, "#timing", /judged live in your browser by the TypeScript compiler/);
  const t = await text(page, "#timing");
  if (!/same as the real Vitest result/.test(t)) throw new Error("live TypeScript verdicts differ from real Vitest: " + t);
  return t;
});

// Rust tab: the recorded cargo run, labelled, never a server call
await check("Rust tab (ratelimit): recorded cargo run", "/live.html?example=ratelimit", async (page) => {
  await page.waitForFunction(() => document.querySelector(".ex-card.active") && !document.getElementById("run").disabled, null, { timeout: LIMIT });
  await page.click("#run");
  await waitText(page, "#timing", /recorded cargo test run/);
  const t = await text(page, "#timing");
  const n = await page.evaluate(() => document.querySelectorAll("#grid .card").length);
  if (!/cargo can't run in the browser/.test(t) || n < 1) throw new Error(`not labelled / no verdicts (${n} cards): ${t}`);
  return `${t} · ${n} mutant cards`;
});

// Python real bug: the verdict at the top from the fast check (FAILED on buggy, PASSED on fixed)
await check("Real bug, Python (boltons): recorded full pytest first, then live fast check", "/live.html?example=realbug", async (page) => {
  // the recorded full-pytest proof is the FIRST card: both labels, the exact command, the replay command
  await waitText(page, "#rb-full", /Full pytest run \(recorded\) · replay with no key/);
  const rec = await text(page, "#rb-full");
  if (!/FAILS by assertion on the buggy commit and PASSES on the fixed one/.test(rec)) throw new Error("recorded headline: " + rec.slice(0, 400));
  if (!rec.includes("python -m pytest") || !rec.includes("replay_case.py --case boltons-76e92098de"))
    throw new Error("recorded commands: " + rec.slice(0, 400));
  if (!/\d+ passed[\s\S]*❌ FAILED \(assertion\)[\s\S]*✅ PASSED/.test(rec)) throw new Error("recorded rows: " + rec.slice(0, 400));
  const whole = await text(page, "#realbug");
  if (!(whole.indexOf("Full pytest run (recorded)") < whole.indexOf("Fast check (live, in your browser)")))
    throw new Error("recorded block is not first");
  // then the live fast check, labelled separately, and the clean control
  await waitText(page, "#rb-top", /Fast check \(live, in your browser\)/);
  await waitText(page, "#rb-top", /Verified finding/);
  const t = await text(page, "#rb-top");
  if (!/FAILED by assertion[\s\S]*buggy[\s\S]*PASSED[\s\S]*fixed/.test(t)) throw new Error("top verdict: " + t.slice(0, 300));
  await waitText(page, "#realbug", /No verified finding — nothing to fix/);
  return t.split("\n").slice(0, 2).join(" · ");
});

// TypeScript real bug: run live in the browser (TypeScript compiler + Vitest shim)
await check("Real bug, TypeScript (ufo)", "/live.html?example=realbug-ts", async (page) => {
  await waitText(page, "#realbug", /No verified finding — nothing to fix|Unexpected|could not run/);
  const t = await text(page, "#realbug");
  const failed = (t.match(/FAILED \(assertion\)/g) || []).length, passed = (t.match(/✅ PASSED · 1 passed/g) || []).length;
  if (!/Verified finding/.test(t) || failed < 1 || passed < 1) throw new Error(`verdicts: ${failed} failed, ${passed} passed`);
  return `${failed} FAILED (assertion) on buggy, ${passed} PASSED on fixed`;
});

// Rust real bug: recorded cargo output, labelled
await check("Real bug, Rust (semver, recorded)", "/live.html?example=realbug-rs", async (page) => {
  await waitText(page, "#realbug", /Recorded run — cargo can't run in the browser/);
  const t = await text(page, "#realbug");
  if (!/test result: FAILED\. 0 passed; 1 failed/.test(t) || !/test result: ok\. 1 passed/.test(t)) throw new Error("recorded cargo output missing");
  if (!/No verified finding — nothing to fix/.test(t)) throw new Error("no clean control");
  return "recorded: FAILED on buggy, PASSED on fixed";
});

// Run Blitz twice: a quick double click, and again after the AI step started; both runs finish
await check("Re-run safety (vote)", "/live.html?example=vote", async (page) => {
  await waitText(page, "#proof-card", /FAILED/);          // the first run's AI step is under way
  await page.click("#run");                                 // re-run while the old swarm is in flight
  await page.click("#run", { force: true }).catch(() => {}); // a quick second click
  await waitText(page, "#proof-card", /FAILED[\s\S]*PASSED/, 90000);
  return "second run produced its own proof card";
});

// ... and once more after a run has completed (the full engine re-verifies first: longer limit)
await check("Re-run after completion (vote)", "/live.html?example=vote", async (page) => {
  await waitText(page, "#live-progress", /^Done: \d+% → \d+%/, 240000);
  const first = await text(page, "#live-progress");
  await page.click("#run");
  await page.waitForFunction(() => !/^Done:/.test(document.getElementById("live-progress").innerText), null, { timeout: 30000 });
  await waitText(page, "#live-progress", /^Done: \d+% → \d+%/, 240000);
  return `first: ${first} · second: ${await text(page, "#live-progress")}`;
});

await browser.close();
let bad = 0;
for (const r of results) {
  console.log(`${r.ok ? "PASS" : "FAIL"}  ${r.name}  (${r.s.toFixed(1)} s)  ${r.detail || ""}`);
  if (!r.ok) bad++;
}
console.log(bad ? `${bad} failed` : "all browser checks passed");
process.exit(bad ? 1 : 0);
