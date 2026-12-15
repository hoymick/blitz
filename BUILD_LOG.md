# Blitz — build log

Running log for the BLITZ_ALL.md plan. Numbers are real measurements from the
runs described; commit hashes are filled in as each part lands.

## Task 1 — Deploy (BLITZ_DEPLOY.md)

| Part | What changed | Measured | Commit |
|---|---|---|---|
| Replays + static site + screenshots + Cloudflare | `scripts/record_replays.py`, `scripts/build_site.py`, `site/`, `docs/*.png`, Pages project `blitz-tests` | 4 replays: cart 50→100% (10 tests), vote 50→100% (7), password 28→100% (13), bank 47→100% (8) | d59c9e7 |

## Task 2 — Swarm + honest score (BLITZ_F1_SWARM.md)

Parts A–D share one fix pipeline (`fixer.fix_flow`), so they landed in one commit
instead of four (see the commit message for the per-part breakdown).

| Part | What changed | Measured |
|---|---|---|
| Security (rule) | `runner.safe_env()` — every user-code subprocess gets a whitelisted env; `FIREWORKS_API_KEY` / `GITHUB_TOKEN` etc. never reach user code (test added) | — |
| A. Swarm | N lanes per missed mutant (temperature 0.2→0.9, 5 angle hints), every candidate verified, simplest deterministic test wins; global cap of 24 concurrent AI calls; backoff on 429/5xx; UI race lanes + 🏆 | Password checker, N=5: 11 bugs × 5 = **55 attempts in 18.8s**, 54/55 candidates verified, 39% → **100%** |
| B. Speed routing | `ai.chat(model=…)`; "⚡ Ultra-fast first" asks for `accounts/fireworks/routers/deepseek-v4p1-flash-1017-ultrafast` and falls back to `auto` on error. This key's plan returns **403** for that id ("plan includes the Nexus router … and Claude and GPT models"), so it falls back; Nexus `auto` itself routed swarm calls to `deepseek-v4p1-flash-1017-ultrafast`. Nexus panel groups calls by step with p50/p95 ms and tok/s; phase wall-clock + parallelism speedup | Password: swarm p50 2372 ms, p95 10897 ms; 226.7s of calls in 18.8s = **12.1× speedup**; phases: smart 13.8s · run 3.1s · swarm 18.8s · explain 0.5s · re-score 3.3s |
| C. Equivalent mutants | AI equivalence check for survivors with no verified test; a proposed distinguishing input is *executed* on original vs mutant (running beats the AI's claim); raw + adjusted score; ≡ badge. Found and fixed: the swarm "caught" an unused-local mutant with bytecode/frame introspection (`__code__.co_consts`, `sys.settrace`, `sys._getframe().f_locals`) — such tests are now rejected as not behavioural | `debug_level = 3 → 4` (unused): raw 67%, **adjusted 100%**, verdict "likely equivalent" |
| D. Breaking inputs | Winning test's call extracted via `ast` (literals inlined, `pytest.raises` handled), run on original vs mutant | Password: 11/11 fixed cards show one, e.g. `password_ok('Abcdefg1') → original True, bug False` |

Commit: 85a90b7 (F1 A–D).

## Task 3 — Real-repo mode, CLI, diff mode (BLITZ_F2_REPO.md)

| Part | What changed | Measured | Commit |
|---|---|---|---|
| A. Engine: project mode (+ B. diff mode) | Modules moved into the `blitz/` package (`app.py` shim keeps `uvicorn app:app`); `blitz/project.py`: detection (src/flat, tests, configs, pytest `testpaths`), cached venvs in `~/.blitz/venvs` (deps only; project on PYTHONPATH so mutated copies shadow it), baseline gate, per-file mutation, relevant tests via static import scan, one workspace copy per worker, limits; `ProjectTarget` reuses swarm/verify/equivalence/breaking inputs; diff mode via `git diff -U0` | mini src-layout project: venv 8.7s (then cached), 12 mutants judged in 1.7s on 8 workers; swarm fix 33% → 100% (24/24 candidates verified) | 0264227 |
| C. CLI | `pyproject.toml` (console script `blitz`): `run` / `fix` / `serve` / `badge`, rich live UI, JSON + HTML report, `--min-score` exit 1 | `blitz fix` on the mini project: 22 mutants (10 AI), 41% → 100%, 13 tests written; the project's own pytest then passes 14/14 | c55b938 |
| D. Web repo mode | Project tab in `/app`: public GitHub URL (+branch/subfolder/globs) or `.zip`; shallow clone (github.com only, ≤ 50 MB, timeouts, no tokens), safe zip extraction, results grouped by file, fix via session | boltons `strutils.py` from the browser: baseline 621 tests in 5.4s, 15 mutants in 5.1s, 67% → 100% (5/5). Swarm was slow here (116s) because `strutils.py` is large → long prompts | 81806b7 |
| Fix found by benchmarks | Detection honours pytest `testpaths` (toolz's suite is `toolz/`; its `bench/` tests need a data file that isn't in the repo) | — | (with E) |
| Fix found by benchmarks | **False timeouts:** on more-itertools, 36/62 mutants were reported "timeout" — 8 workers each running an 18s, 21k-subtest suite starved each other past the 3× limit; one such mutant passed in 18.4s alone (a real *miss*). Now: per-mutant limit 5× file baseline + 10s (≥ 30s), and every timeout is re-run alone with a 10× limit before it counts | — | (with E) |
| Fix found by benchmarks | toolz's `test_has_version` reads installed package metadata → venv now also gets `pip install --no-deps <project>` (code still shadowed by the workspace on PYTHONPATH); venv cache key includes the project name | — | (with E) |
| E. Benchmarks | `benchmarks/run_benchmarks.py` clones boltons, toolz, more-itertools at pinned commits and runs `blitz run --fix --swarm 3 --max-mutants 25`; table in `benchmarks/results.md`, JSON per project | boltons 66% → **94%** (19 tests, 368s); toolz 89% → **96%** (6 tests, 678s); more-itertools 73% → **79%** (7 tests, 2517s; slow 18s suite). Totals: 211 mutants, 41 missed, 32 verified tests | 1d8ea1f |
| Fix found by benchmarks | The benchmarks used up the Nexus plan's rolling 5-hour usage cap; Blitz then silently reported "0 attempts". Now a usage-cap 429 is not retried, and the reason ("Fireworks usage cap reached (resets …)") shows in the UI error bar and the CLI summary | vote example with cap hit: fails in 3.3s (was 15.3s of useless retries) | 1d8ea1f |

## Task 4 — PR bot (BLITZ_F3_PRBOT.md)

| Part | What changed | Measured | Commit |
|---|---|---|---|
| A. Action | `action.yml` (composite) + `blitz/github.py`: diff-mode run, artifact, sticky comment (hidden marker), test PR into the contributor branch, min-score gate. Rehearsed locally (the action's bash step run against a demo change) | demo change: 0% → 80%, adjusted 100% (1 likely equivalent), 4 verified tests. The rehearsal exposed a test that monkeypatched `builtins.max` to "catch" an equivalent mutant → such tests are now rejected | 0fcd261 |
| B. Demo | `examples/demo-project/` (shipfast) + `.github/workflows/blitz.yml`; README "Try the PR bot" | demo tests: 3 passed | a7aecbd |
| C. Badge | `blitz badge` → shields.io endpoint JSON; `blitz-badge.json` committed, README badge + how to make your own | Blitz on its own non-AI core (4 files, 65 AST mutants, no AI, 1170s): **28%** — mutator 9/12, stats 7/15, badge 2/12, smart_mutants 0/26 (only exercised against the live API). Published as measured | b87fc0c |
| Demo branch | `demo/blitz-pr-bot` (f224433): EU free shipping ≥ 100.00 in `examples/demo-project` — open it as a PR to see the bot | demo tests: 3 passed | f224433 |

## Task 5 — Final (re-record, rebuild, redeploy, README)

| Part | What changed | Measured | Commit |
|---|---|---|---|
| README | Features list, swarm pipeline diagram, Nexus Auto at runtime (groups, 24-way concurrency, routing, Ultra-fast fallback, usage cap), benchmarks table, project-mode API, updated limitations, Python 3.11+ | — | 205b6a9 |
| Re-record replays | `scripts/record_replays.py` against the live app with smart mutants on and swarm 5; refuses to record if the AI is unavailable | cart 45% → 100% (55 attempts in 21.1s) · vote 64% → 100% (25 in 13.3s) · password 29% → 100% (50 in 17.1s, 12.3× speedup) · bank 47% → 100% (40 in 13.2s) | 205b6a9 |
| Rebuild + redeploy | `scripts/build_site.py`; `wrangler pages deploy site --project-name blitz-tests` | local + live (https://blitz-tests.pages.dev): 4 demos replay with swarm lanes, 🏆 winners, breaking inputs; 0 backend requests, 0 console errors | 205b6a9 |
| Screenshots | `docs/swarm-racing.png`, `docs/app-after-swarm.png`, `docs/fixed-card.png` (from the replay) | — | 205b6a9 |

## Task 6 — Next plan (BLITZ_NEXT.md)

| Part | What changed | Measured | Commit |
|---|---|---|---|
| 1. Dogfood | `blitz run . --no-smart --fix --swarm 3` on Blitz's core (mutator, smart_mutants with a stubbed chat function, stats, badge, runner). All 40 verified tests reviewed: duplicates merged into parametrised tables (→ 23 tests in `tests/test_blitz_*.py`), 3 dropped (SIGALRM timing trick, fake `str` subclass, JSON-indent pinning). Badge + README updated | before **47%** (35/74) → after **86%** (64/74), measured without AI; fix run: 43 missed, 40 verified, 1 likely equivalent, 2646s | 732ea96 |
| Fix found by dogfood | **Secret exposure:** project workspaces copied `.env`, so code under test could read the key from disk (safe_env only stripped the environment). Dotenv files (except `.env.example`-style) are no longer copied; test added | — | 732ea96 |
| Fix found by dogfood | Relevant-test scan: `from blitz import ai` counted as a test of every `blitz.*` module (whole suite per mutant). Parent-package imports now only count if they could reach the module | judging the 74 mutants: 1296s → 42s once each module has its own tests | 732ea96 |
| Fix found by dogfood | Diff mode also counts untracked new `.py` files as changed (agents create files) | — | 732ea96 |
| 2A. MCP server | `blitz_mcp/` (MCP Python SDK 2.3, `MCPServer`, stdio): `blitz_check` / `blitz_fix` / `blitz_explain`, typed schemas, structured output, progress notifications from Blitz events, time budgets, readable tool errors; `blitz mcp`, `blitz check`; key via env, `BLITZ_ENV_FILE`, `./.env` or `~/.blitz/.env` | stdio smoke test: 3 tools listed; `blitz_check` on a mini project = 25% with 6 progress messages, 37s | 495ebff |
| 2B. Agent integrations | `blitz agents install claude|codex|opencode|cursor` (merged project config, unified diff, asks unless `--yes`; `--env-file` stores only a path), Claude Code `/blitz` skill + Stop hook (`blitz hook claude-stop`: changed lines vs HEAD incl. untracked files, AST-only, blocks once below threshold), `docs/agents.md` | — | d41369d |
| 2C. Agent demo | `examples/agent-demo/` (shop project, TASK.md, `record.sh` → real `claude -p` stream-json run, sanitized transcript, RUN.md); landing section "Works inside your coding agent"; README | **real run:** hook blocked Claude at **40%** (4/10, 7.2s, no AI) → Claude called `blitz_fix` (6 verified tests) → **90%** (9/10; survivor is equivalent → 100% adjusted), 13 tests pass, 123s, 20 turns. Earlier run (plainer task): Claude's own tests 86%, hook blocked, `blitz_explain` showed the survivor is equivalent, Claude stopped honestly | 1e8c350 |
| Fix found by the demo | `pip install --no-deps <project>` (package metadata) wrote `*.egg-info` into the user's project → now built from a temp copy; Blitz never changes the project tree | — | 1e8c350 |
| Fix found by the demo | Written test files: tests with identical bodies (one per neighbouring mutant) are deduped, redundant in-test imports dropped | demo test file: 5 → 6 distinct tests, no duplicates | 1e8c350 |
| 3. F4 fine-tune: **stopped** | Researched the current Fireworks docs → `docs/finetune-notes.md`. Managed SFT is closed; the Training API trains GLM 5.3 Flash LoRAs **for free**, but base-model eval sampling and serving the LoRA (Specialized Model Inference, $0.15/$0.50 per 1M tokens) are paid, and this Nexus key gets 403 for explicit non-router models. Per the task's rule, nothing was trained or spent; README "Limitations" updated | read-only checks: `GET /v1/accounts` 200, model metadata 200; no inference or training calls | 6642e06 |
| 4. FINAL | Re-recorded replays (smart on, swarm 5), rebuilt `site/` (landing now has "Works inside your coding agent"), redeployed Cloudflare Pages `blitz-tests`, new screenshots, README (agents, CLI, fine-tune limitation) | cart 55% → 100% (45 attempts in 18.0s) · vote 64% → 100% (25 in 13.2s) · password 28% → 100% (65 in 22.0s, 10.8×) · bank 40% → 100% (45 in 14.4s); live site: 0 backend requests, 0 console errors; 109 tests pass | 24e2ed0 |

## Task 7 — Final hard features (BLITZ_FINAL_FEATURES.md)

| Part | What changed | Measured | Commit |
|---|---|---|---|
| 1A. JS/TS mutation engine | `blitz/js/helper.mjs` (@babel/parser 8, TS + JSX): comparisons, `===`↔`!==`, `+`↔`-`, `+=`↔`-=`, `&&`↔`||`, booleans, integers +1, remove `!`; one text splice per mutant (formatting kept), never inside TS types, deduped; same mutant JSON as Python. Shared toolchain in `~/.blitz/js-runtime` (installed once). Smart mutants via Nexus Auto with a JS prompt + token-normalised dedupe. Language layer (`blitz/lang.py`) for the fix flow; `JsSnippetTarget` (Vitest) | toolchain install 7.4s once; "Checkout (TS, Vitest)": 23 mutants, 52% in 27.6s (vitest ≈2s start-up per mutant, 6 in parallel); AI fix swarm 3: **52% → 100%**, 33 attempts in 18.3s, 33/33 verified, 11/11 breaking inputs | e8e5514 |
| 1B. JS runner + project mode | `blitz/js_project.py`: detection from package.json (Vitest or Jest), sources/tests by naming, node_modules installed once into `~/.blitz/node_modules/<hash>` and symlinked into every workspace copy (no node_modules or .env copied), the project's own vitest/jest binary per mutant with safe env + timeouts, relevance by resolved relative imports (+1 level), diff mode for JS/TS globs, CommonJS `require` support; `open_project()` picks the language | mini Vitest TS project: 13 mutants, 46% in 34s (incl. first npm install); mini Jest CJS project: 13 mutants, 15% in 82s (incl. install) | 4fa1f74 |
| 1C. Swarm + verification for JS | `JsProjectTarget`: candidates verified next to an existing relevant test (same relative-import style), breaking inputs/equivalence evaluated through the project's own runner, merged test files union imports/requires and drop duplicate test bodies | `blitz fix` Vitest project **46% → 100%** (7/7, 21 attempts in 15.3s), project's own `vitest run`: 8 passed; Jest project **15% → 100%** (11/11, 22 attempts in 21.6s), every fix with a breaking input (`grade(101)` → original throws RangeError, bug "A"), project's own `jest`: 9 passed | 4fa1f74 |
| 1D. Web + CLI + benchmark | `/app`: language auto-detect (badge "TypeScript · Vitest", file names, CodeMirror TS mode), `language` in run/fix requests; 5th example "Checkout (TypeScript, Vitest)"; `blitz run/fix/check` on JS/TS projects; dependencies installed with the project's own package manager pinned by its lockfile (npm ci / yarn 1 frozen / yarn berry immutable / pnpm frozen, via corepack and the `packageManager` version); only version-stable Vitest flags for project runners. Benchmark: **ufo** (unjs, TS, Vitest, pnpm) | web TS example: 29 mutants (6 AI) in 7.8s, **48% → 100%**, 45/45 swarm candidates verified, 15 breaking inputs, 0 console errors. ufo @ f06c800: 76 mutants (8 AI), **88% → 97%** (adj. 99%), 7 verified tests, 237s. radash dropped: its own suite fails on Node 24 with its pinned Jest 28 | 76a411e |
| 2. Sandbox | `blitz/sandbox.py`: every test run (snippets, Python + JS projects, breaking-input/equivalence evals) in a throwaway container: `--network none`, `--read-only`, tmpfs `/work` (sources mounted read-only and copied in), uid 10001, `--cap-drop ALL`, `no-new-privileges`, 1 CPU / 768 MB / 256 pids, wall-clock timeout + `docker kill`. Project deps installed in a Docker build (never on the host), images cached by dependency hash. CLI `--sandbox off|docker|auto`; web server auto (badge "🔒 Sandboxed · Docker" / "⚠ Not sandboxed"); `/api/sandbox` | `benchmarks/sandbox.md`: per mutant plain vs sandbox: Python snippet 139 → 354 ms (2.5×), TS snippet 259 → 669 ms (2.6×), Python project 154 → 536 ms (3.5×), TS project 277 → 589 ms (2.1×); same scores. Tests: network → OSError, write to /usr → OSError, uid 10001, FIREWORKS_API_KEY absent, hang → timeout (container killed) | SB_HASH |
