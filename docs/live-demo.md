# The live demo site

## Live demo

**https://blitz-tests.pages.dev** — no install needed. Two modes, always labelled:

- **▶ Replay of a recorded run** (`demo.html`). Six real Blitz runs (five Python, one TypeScript,
  including the 🛡 fintech example) recorded with Fireworks Nexus Auto at their original timing:
  mutants, the 5-agent swarm racing per bug, breaking inputs, equivalence verdicts, Nexus calls
  and the score going up. They were recorded **without the Docker sandbox**, so they play back
  at full speed, and the badge says so. A recorded **⚔️ race** is at
  [`demo.html?example=password&race=1`](https://blitz-tests.pages.dev/demo.html?example=password&race=1)
  (swarm + parallel 29.3s vs one-at-a-time 77.0s of wall-clock, 12/12 verified each; Password checker, an example written for Blitz).
- **🧪 Live in your browser: [blitz-tests.pages.dev/live.html](https://blitz-tests.pages.dev/live.html).**
  It runs real mutation testing on your own Python code and pytest tests, in the page, with no server
  and no shared key. Blitz's own engine (mutator, security operators, prompts, verification rules)
  runs with pytest inside a Web Worker via [Pyodide](https://pyodide.org) (Python in WebAssembly).
  A stuck test is a timeout: the worker is killed and restarted. The AI steps (smart mutants, the
  test-writing swarm) are optional. Paste your own Fireworks key: it stays in the tab's memory and
  goes straight to `api.fireworks.ai`, which allows browser requests. Limits: Python only, 20 KB of
  code + tests, 40 mutants, one pytest run at a time, no equivalence check (that runs in the
  CLI/local app). Measured on examples written for Blitz: Voting age, 8 mutants in 1.4s (first load of Pyodide ≈ 10s); Shopping
  cart with your key, swarm 5: 40% → 100% in 44s, 🛡 security 0% → 100%. On the deployed site: the
  wallet example judged 40 mutants in 9.0s (🛡 security 8%); Voting age with a key 50% → 100% in 10.5s. The page always says which
  mode you're in: **"Live in your browser"** or **"Replay of a recorded run"**.

### Run it yourself

```bash
git clone https://github.com/hoymick/blitz && cd blitz
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # add FIREWORKS_API_KEY=... to enable the AI steps
.venv/bin/uvicorn app:app --reload
```

Then open http://127.0.0.1:8000/app and click **Run Blitz**. Without a key,
everything except the AI steps still works.

## Static demo site

`site/` is the deployable static build (used by the live demo):

```bash
.venv/bin/uvicorn app:app --port 8000        # the demo records from the real app
.venv/bin/python scripts/record_replays.py   # real runs -> site/replays/*.json
.venv/bin/python scripts/build_site.py       # -> site/index.html, demo.html, ...
npx wrangler pages deploy site --project-name blitz-tests
```

`demo.html` replays the recordings through the same UI code as `/app`; it
never calls a backend. Re-record after changing examples or the UI.

## Demo key for the bundled examples (capped)

`live.html` can write tests for the **bundled examples** without a key of your own, through a
Cloudflare Pages Function (`functions/api/demo-ai.js`) that holds a capped demo key:

- **It never forwards your text.** The browser sends only an example id and a mutant id. The
  function looks the prompt up in `functions/api/_demo_data.json`, which the build generates from
  Blitz's own templates, and calls Fireworks with `model="auto"` (max 900 output tokens).
- **Covers:** rule-based and 🛡 security mutants of the bundled Python examples, one agent per
  bug, no retries. Custom code and AI-proposed mutants need your own key.
- **Caps:** 5 calls per IP per 10 minutes and 300 calls per day for everyone, counted in Workers KV
  (eventually consistent, so the caps are approximate). There's a kill switch,
  `DEMO_AI_ENABLED`. When a cap is hit, you get a message and a "run it locally" pointer.
- **Status:** the key is a Cloudflare secret (`FIREWORKS_DEMO_KEY`), not in the repo. Until it's
  set, the function answers "demo key is off" and the page asks for your own key.
- **Loading:** the page shows Pyodide's loading progress, e.g. "Downloading Python (Pyodide,
  ~10 MB…)", then "Loading pytest…", then "Python ready ✓".

## Fast verifier: MicroPython, no waiting for Pyodide

The full engine (Pyodide + pytest) is a ~15 MB download; on a very slow link it may never finish
in time. So a fresh AI test is first verified by a **fast verifier**: MicroPython compiled to
WebAssembly (the PyScript variant from npm `@micropython/micropython-webassembly-pyscript`
1.29.0-6, MIT, ~0.56 MB, self-hosted at `/micropython/`) with a minimal pytest shim (plain
`assert`, `pytest.raises`, no-op fixture/mark). The rules are the same as the full engine's:
the new test must **pass on the original code with ≥ 1 test run** and **fail by assertion on the
planted bug** (an exception other than `AssertionError` is not a catch). The proof card shows
this verdict and says which runtime verified it. Pyodide keeps downloading in the background;
when it is ready every fast verdict (passes *and* rejects) is re-verified with real pytest and the
label changes to "verified by Pyodide + pytest". If MicroPython can't run a test (unsupported
syntax, a stuck test → its worker is killed after 8 s), that test simply waits for the full engine.
The harness is the same file in the browser and in `tests/js/fast_verify.test.mjs`, which runs it
on the real wasm build.

**Goal measurement** (Playwright, Voting age, first visit / cold profile, every request — page,
workers, wasm, Pyodide — delayed by 2 s + size / 50 KB/s ≈ 400 kbps, demo AI mocked with recorded
replies): page DOM 13.1 s, precomputed results 17.6 s, AI replies 22.0 s, **proof card 22.1 s,
verified by MicroPython** (goal < 30 s). With a lighter throttle (300 ms + 400 KB/s): proof card
4.5 s (MicroPython), all 4 tests re-verified by Pyodide + pytest and relabelled at 47.7 s.
Note: Chromium's DevTools network throttling (used for the table below) does not apply to Web
Worker downloads, so it under-states the Pyodide wait; this measurement throttles every request
at the Playwright route level instead.

## Fast path on a slow connection (bundled examples)

A judge should see Blitz working within seconds even on a slow link, so a bundled Python example
does not wait for the ~15 MB Pyodide download before anything happens:

- **Precomputed, deterministic mutation results.** For a bundled example the planted-bug verdicts
  are the same every time, so they ship with the page (`site/live-data/<id>.json`, built by
  `scripts/build_live_data.py` with the same engine the browser runs, and checked against the
  recorded runs in `tests/test_live_site.py`). The run appears instantly.
- **The AI swarm starts at once.** With the demo key the prompt is looked up by the server by
  example id + mutant id, so no local Python is needed to make the call: the swarm calls go out
  in parallel with the Pyodide download, and the Nexus panel shows them in flight immediately.
- **Candidate tests as they arrive.** Each reply is shown as a candidate test ("verifying when
  Python is ready"); the authoritative check and verification run as soon as Python is ready, and
  the score moves up with every verified test. Until then the progress line says
  "verification waiting for Python download (x%)" — the AI results stay on screen, never blank.
- **Proof card.** After the first verified test, a 3-step card at the top of the results shows
  ① the planted bug your tests missed (the mutant diff), ② the test Blitz just wrote, ③ that test
  run both ways in your browser: ❌ FAILED on the buggy version, ✅ PASSED on your real code.
- **Prefetch + service worker.** The landing page asks the service worker (`site/sw.js`) to
  download Pyodide in the background; the download survives navigating to live.html, a live-page
  request for a file still downloading waits for that download (single flight), and repeat visits
  come from the cache. Only the versioned jsdelivr `/pyodide/` URLs are cached.

Measured with Playwright, Chromium network throttling ("Slow 4G" = 1.6 Mbps down / 750 kbps up /
150 ms RTT, fresh browser profile so the cache is cold; local static server with the demo AI
mocked, then production with the real demo key):

| Scenario | Results shown | Live AI call | Proof card | Full result |
|---|---|---|---|---|
| Slow 4G, direct to live.html (cold, mocked AI) | 3.0 s | 6.0 s | 15.0 s | 16.9 s |
| Slow 4G, landing → 30 s prefetch → live.html (mocked AI) | 1.6 s* | 2.6 s* | 11.5 s* | 13.2 s* |
| Slow 3G (400 kbps, 2 s RTT), cold, mocked AI | 12.0 s | 21.8 s | 44.0 s | 45.8 s |
| **Production, real demo key, Slow 4G, cold, direct to live.html** | **2.4 s** | **4.4 s** (1.4 s Fireworks reply) | **17.8 s** | **19.4 s** |
| **Production, real demo key, Slow 4G, landing → 30 s prefetch → live.html** | **1.1 s*** | **3.3 s*** (1.3 s Fireworks reply) | **7.9 s*** | **10.0 s*** |

\* seconds after clicking through to live.html (the 30 s of prefetch happen while the visitor is
still on the landing page / watching the replay). A repeat visit in the same profile serves
Pyodide from the service-worker cache: proof card 8.2 s after navigation instead of 14.8 s.

## Real bug example (no key, no AI call): `live.html?example=realbug`

One real open-source regression from Blitz's Python-10 set: `boltons-76e92098de` (tableutils: iterator
`headers` were not materialized, `extend()` on a headerless table did not widen it, and
`to_html(with_metadata='bottom')` closed the table too early). Chosen by a fixed
rule, stated on the page: the only one of the 10 where the project's own tests and **every
plain-AI baseline missed the bug in every run** (existing tests, one-shot, six-call, token-matched)
and Blitz caught it in both runs. The page shows the buggy and fixed commits (links + diff), the
project's tests passing on the buggy commit (7 passed — the bug ships), Blitz's saved test with a
Download button, and that exact test run twice on each commit:

- **fast check** (MicroPython, ~0.5 MB): fails by assertion on the buggy commit, passes on the
  fixed one, in about 1 s; it runs Blitz's test only (MicroPython can't run boltons' whole test
  file, has no `collections.abc` — mapped to the built-in types for `isinstance` — and no
  `sys._getframe`, so `typeutils.py` is left out and tableutils uses its own fallback sentinel);
- **full pytest** (Pyodide + real CPython): the unmodified files, both test files; "Confirmed by
  pytest: the exact same test fails on the buggy commit and passes on the fixed one" — 11.7 s
  after page load on a warm cache in the local check.

**Control:** the same check on the fixed commit (existing tests 7 passed, Blitz's test 1 passed)
ends in "No verified finding — nothing to fix." It shows the check does not cry wolf on correct
code; it is not a fresh AI run on the fixed commit (that would need AI calls).

Bundled by `scripts/build_realbug.py` into `blitz/static/realbug.json` from files that already
exist (no AI call, no new benchmark run): the benchmark's checkouts, Blitz's saved test and every
arm's recorded verdict. boltons files are bundled unmodified (BSD 3-clause). Playwright (local,
`?example=realbug`): fast verdict 1.3 s, pytest verdict 11.7 s, 0 AI calls, 0 page errors, download
`test_blitz_tableutils.py`. `node tests/js/realbug.test.mjs` runs the shipped MicroPython harness
on the bundled files (buggy fails by assertion, fixed passes, twice each, fresh import).

## Real bug example, TypeScript (no key, no AI call): `live.html?example=realbug-ts`

`ts-ufo-4d024df` from the 4 TypeScript smoke cases (unjs/ufo): `parseQuery` built its result on
`{}`, so query keys like `toString` collided with `Object.prototype`; the fix uses a
null-prototype object. Chosen by a rule stated on the page: the only TypeScript case Blitz caught
in both runs while the existing tests, plain one-shot and plain six-call (first run: min(6,
Blitz's calls)) all missed. **The token-matched arm was not run for this case** (nor for any
TypeScript case); the page says so and makes no same-tokens claim. In the Dec 18 run Blitz,
one-shot and six-call each caught 2/4 TypeScript bugs (plain AI caught `ufo-5cd9e67`, Blitz did not).

The page bundles ufo's `src/*.ts` at both commits (unmodified, MIT), the existing tests (the
buggy commit's `test/query.test.ts`, as the benchmark ran them) and Blitz's 2 saved catching Vitest
tests (each with a Download button). In a Web Worker (`site_src/ts-verify.js`) the real
TypeScript compiler (typescript@5.9.3 from jsDelivr, ~1.5 MB compressed, transpile only — no type
check) turns every file into CommonJS, a small loader resolves the relative imports (ufo's modules
import each other in cycles), and a minimal Vitest shim (`site_src/ts_verify_harness.js`:
describe / test / expect with toBe, toEqual, toStrictEqual, toMatchObject, … and `.not`) runs
the tests. A failed `expect` is an assertion failure; any other exception is a crash, so the
strict rule still applies. It is not real Vitest; the verdicts match what real Vitest recorded in
the benchmark run. The page doesn't load Pyodide or MicroPython.

Playwright (local): existing tests 30 passed on the buggy commit; both Blitz tests FAILED
(assertion) on the buggy commit and PASSED on the fixed one; control on the fixed commit: "No
verified finding — nothing to fix"; all verdicts 2.3 s after page load; 0 AI calls; both
downloads work. `node tests/js/ts_verify.test.mjs` runs the shipped harness with the same pinned
compiler (shim self-test + the bundled ufo files). The site's Content-Security-Policy forbids
eval on every page; `site_src/_headers` gives only `/ts-verify.js` (the worker, which evaluates the
transpiled bundled files, never page input) its own policy with `'unsafe-eval'`. Production
check after that fix: same verdicts, 5.2 s, 0 AI calls.

## The referee demo: `live.html?example=agent-pr`

A synthetic pull request written for this demo in the style of an AI coding agent (labelled as such
on the page): free shipping for members and from $50, a SAVE10 promo ($10 off from $30), the agent's
own 5 tests and its message "All tests pass ✅ ready to merge". It runs like every bundled Python
example: the planted-bug verdicts are precomputed (deterministic) and re-judged live in the browser
(MicroPython); the swarm writes tests with the free demo key, or the recorded replies
(`site/replays/agent-pr.json`, labelled) when the demo AI is busy; every test is verified in the
browser. The banner's numbers come from the run: holes = lines where a planted bug survived the
agent's tests, proven tests = unique verified tests. Measured (local, recorded replies): "Agent's
tests: 2 holes found · 2 proven tests added" at 19.5 s.

## TypeScript and Rust tabs: no server

The TypeScript tab runs the bundled `checkout` example in the browser: the verdicts from real Vitest
(recorded when the page is built, `scripts/build_live_data.py`) are shown at once, then every planted
bug is re-judged live with the TypeScript compiler + the Vitest shim (the same worker as the
TypeScript real-bug page), and the page says whether the two agree (they do: 23/23). The Rust tab
shows the recorded cargo test run of the bundled `ratelimit` example, labelled "recorded — cargo
can't run in the browser". Edited TypeScript or Rust code fails fast with a clear message.

## Rust real bug (recorded): `live.html?example=realbug-rs`

semver `d92a4d8` (empty version string → `ErrorKind::Empty`), caught by Blitz in the Dec 19 Rust
rerun while both plain-AI arms missed it (plain AI with 6 calls caught it in the Dec 18 run — shown
on the page). The page shows the commits, the diff, Blitz's saved test (Download), and the cargo test
output recorded with real cargo on both commits: FAILED (assertion) on the buggy commit, PASSED on
the fixed one, plus the clean control. Labelled throughout as a recorded run.

## Python real bug: verdict first, pytest on demand

The boltons page now shows the definitive verdict from the fast check (MicroPython) at the top as
soon as it lands (~1.3 s); full pytest (Pyodide) is a separate "Confirm with full pytest" button that
can be clicked while Python is still downloading. The project's existing tests show the real pytest
result recorded at build time until confirmed live.

## Browser smoke test (CI)

`tests/browser/smoke.mjs` (Chrome via Playwright, job `browser-smoke`) opens the Python, TypeScript
and Rust tabs, the agent-PR demo and the three real-bug pages and asserts the verdicts each shows,
within 60 s each, plus re-running. `tests/browser/site_server.py` serves `site/` with the production
headers (incl. the CSP) and stubs the demo AI as "paused" (recorded replies; no key, no AI calls).

---
[← Back to the README](../README.md)
