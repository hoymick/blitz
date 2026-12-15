# ⚡ Blitz

[![Blitz score](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/hoymick/blitz/main/blitz-badge.json)](#badge-blitz-on-itself)

**For teams shipping code written by AI coding agents. Your agent says the tests pass; Blitz
proves whether they'd catch a bug.**

> **Why it matters**
> 1. AI writes more code than people can review.
> 2. Passing tests ≠ protective tests.
> 3. Blitz shows the difference in seconds, and closes it with verified tests.

Blitz plants small bugs in your code on purpose (mutation testing), runs your tests against
each one, and shows you exactly which bugs got past them, including **🛡 security bugs** like a
vanished permission check or a refund limit. Fireworks Nexus Auto then writes a test for each
gap, and Blitz verifies every test before it reaches you: it must pass on your code and fail on
the bug. Python and TypeScript.

**Your workflow:** **Check** (score + missed bugs) → **Fix** (verified tests from a swarm of
agents) → **Guard every PR** (GitHub Action on the changed lines) → **Inside your agent** (MCP
server, Claude Code hook, VS Code).

After every fix, the app shows a **time saved** panel. Tests written and verified, mutants
checked and wall-clock are measured. The "≈ N min of hand-written tests" figure is labelled as an
estimate, and its assumption (~5 min per test by default) is shown and editable.

## Features

- **🛡 Security mode.** It plants the bugs that cost money or leak data (a removed permission
  check, a refund limit, a double charge, a missing lockout, a secret in an error message) and
  reports a separate Security score. The fintech example goes from 8% to 100%.
- **Mutation testing, streamed live.** AST mutants plus 🧠 *smart mutants* (realistic bugs proposed
  by Nexus Auto), each judged by pytest in parallel, results streamed to the grid as they land.
- **🐝 Test-writing swarm.** For each missed bug, N agents (default 5) write competing tests in
  parallel. Every candidate is verified both ways (it passes on your code and fails on the bug),
  and the simplest deterministic one wins. The UI shows each lane racing.
- **⚡ Speed routing.** An "Ultra-fast first" switch asks for the Ultra-fast router and falls back to
  Nexus Auto by itself when the plan doesn't include it. The Nexus panel shows p50/p95 latency and
  tok/s per step.
- **Honest score.** Survivors without a verified test get an equivalence check. If the AI proposes
  an input that tells original and mutant apart, Blitz *runs* it. The adjusted score leaves out only
  likely-equivalent mutants. Tests that inspect bytecode or stack frames, or monkeypatch built-ins
  or the code under test, are rejected.
- **Breaking inputs.** Every fixed bug shows the concrete call that exposes it, e.g.
  `password_ok('Abcdefg1') → original True, bug False`.
- **VS Code extension.** Missed bugs show as squiggles on save, a CodeLens writes the verified
  test, and the status bar shows the score.
- **⚔️ Race mode.** The same fix job as Blitz swarm vs one sequential agent, with live timers and
  a measured "Blitz was X× faster".
- **🔒 Sandbox.** `--sandbox docker` runs every test in a throwaway container: no network,
  read-only, non-root, CPU/memory/pid limits. The overhead is measured and published.
- **JavaScript / TypeScript.** Vitest and Jest projects, and TS snippets in the web app, use the
  same mutants, swarm, two-way verification and breaking inputs as Python.
- **Real repos.** The CLI (`blitz run|fix|serve|badge`) and the web **Project** tab work on whole
  projects (local folder, public GitHub URL or `.zip`). Each project gets a cached isolated venv,
  and only the relevant tests run per mutant. Diff mode (`--diff REF`) tests only changed lines.
- **🤖 Inside your coding agent.** `blitz mcp` is an MCP server (`blitz_check`, `blitz_fix`,
  `blitz_explain`); `blitz agents install claude|codex|opencode|cursor` registers it. Claude
  Code also gets a `/blitz` skill and a Stop hook. In a real run, the hook stopped Claude at
  40% on its changed lines and `blitz_fix` took it to 90% (100% adjusted). See
  [docs/agents.md](docs/agents.md).
- **PR bot.** A GitHub Action posts a sticky score comment on each pull request and opens a PR
  with the verified tests.
- **[Benchmarks](benchmarks/results.md)** on boltons, toolz and more-itertools, plus a
  [badge](#badge-blitz-on-itself) with Blitz's own score.

## Live demo

**https://blitz-tests.pages.dev** — no install needed. Two modes, always labelled:

- **▶ Replay of a recorded run** (`demo.html`). Six real Blitz runs (five Python, one TypeScript,
  including the 🛡 fintech example) recorded with Fireworks Nexus Auto at their original timing:
  mutants, the 5-agent swarm racing per bug, breaking inputs, equivalence verdicts, Nexus calls
  and the score going up. They were recorded **without the Docker sandbox**, so they play back
  at full speed, and the badge says so. A recorded **⚔️ race** is at
  [`demo.html?example=password&race=1`](https://blitz-tests.pages.dev/demo.html?example=password&race=1)
  (Blitz 32.8s vs one sequential agent 110.6s, **3.4×**, 13/13 verified each).
- **🧪 Live in your browser: [blitz-tests.pages.dev/live.html](https://blitz-tests.pages.dev/live.html).**
  It runs real mutation testing on your own Python code and pytest tests, in the page, with no server
  and no shared key. Blitz's own engine (mutator, security operators, prompts, verification rules)
  runs with pytest inside a Web Worker via [Pyodide](https://pyodide.org) (Python in WebAssembly).
  A stuck test is a timeout: the worker is killed and restarted. The AI steps (smart mutants, the
  test-writing swarm) are optional. Paste your own Fireworks key: it stays in the tab's memory and
  goes straight to `api.fireworks.ai`, which allows browser requests. Limits: Python only, 20 KB of
  code + tests, 40 mutants, one pytest run at a time, no equivalence check (that runs in the
  CLI/local app). Measured: Voting age, 8 mutants in 1.4s (first load of Pyodide ≈ 10s); Shopping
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

## The problem

AI now writes code faster than anyone can write tests for it. Test suites go
green while hiding real gaps: the boundary age of 18 that's never checked, the
coupon branch that never runs, the exact-balance withdrawal nobody tried.
Coverage numbers miss this, because a line can run without any test checking
what it does. Mutation testing finds these gaps by asking: *if this line were
wrong, would any test notice?*

## How it works

```
 Your code + your tests
          │
          ▼
 ┌─────────────────────┐      ┌──────────────────────────────┐
 │ AST mutator         │      │ 🧠 Smart mutants (Nexus Auto)│
 │ >= ↔ >, + ↔ -, ...  │      │ realistic bugs: off-by-one,  │
 │ one change/mutant   │      │ wrong variable, swapped args │
 └─────────┬───────────┘      └──────────────┬───────────────┘
           └───────────────┬─────────────────┘
                           ▼
          pytest per mutant, in a fresh temp dir,
          10 s timeout, 8 in parallel, streamed live (SSE)
                           │
              caught ✅ / missed ❌ / timeout ⏱
                           │
                           ▼  "⚡ Write missing tests"
   🐝 swarm: N agents per missed mutant, all in parallel
   (temperature 0.2→0.9, different angles: boundary, exact
   equality, error case, minimal input, property-style)
                           │
                           ▼
   Verify every candidate: passes on original AND fails on mutant;
   reject tests that inspect/patch the implementation
   → winner = simplest deterministic verified test 🏆
                           │
                           ▼
   Explain: breaking input (run on original vs mutant) +
   equivalence check for survivors (proposed input is executed)
                           │
                           ▼
   Re-score every mutant with the winners → raw + adjusted score
   e.g. Password checker 39% → 100%
```

## How Nexus Auto is used at runtime

Every AI call goes through Fireworks (`base_url=https://api.fireworks.ai/inference/v1`, the
`openai` package) with `model="auto"`. Nexus Auto picks the model for each call, and Blitz records
the model that actually answered (from the response), plus ms, tokens and tok/s.

| Step (Nexus panel group) | What's asked | Calls |
|---|---|---|
| `smart mutants` | up to 6 realistic bugs as strict JSON `[{line, before, after, why}]` | 1 per file |
| `swarm` | one `test_blitz_N…` function + a reason, from one of 5 angles at its own temperature | N per missed mutant, all in parallel |
| `equivalence` | "can any input tell these apart?" → JSON verdict + a distinguishing call, which Blitz executes | 1 per unfixed survivor |

- **Parallel by design.** Up to 24 calls are in flight at once (a global semaphore), and 429/5xx
  errors back off and retry. Measured on the Password checker: **55 swarm calls in 18.8s**, i.e.
  226.7s of model time in 18.8s of wall-clock (**12.1×**), p50 2.4s, p95 10.9s.
- **Routing.** Nexus Auto sent swarm calls mostly to `deepseek-v4p1-flash-1017-ultrafast`, and others
  to `glm-5p3` / `glm-5p3-flash` / `kimi-k3p1-pro-ultrafast`, sometimes all within one fix job.
- **"⚡ Ultra-fast first"** requests `accounts/fireworks/routers/deepseek-v4p1-flash-1017-ultrafast`
  directly. Our key's plan answers 403 for that id, so Blitz falls back to `auto` by itself and says
  so in the swarm line.
- **Usage caps.** If the plan's usage cap is hit, Blitz stops retrying and shows "Fireworks usage cap
  reached (resets …)". Mutation testing keeps working without AI.

## Run it

You need Python 3.11+.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env            # then add your key (see below)
.venv/bin/uvicorn app:app --reload
```

Open **http://127.0.0.1:8000** for the landing page, or go straight to the
workspace at **http://127.0.0.1:8000/app**. Pick an example and click
**Run Blitz**. `/app?example=bank` (or `cart`, `password`, `vote`) opens with
that example already loaded.

The landing page's "By the numbers" figures come from a local `stats.json`
(gitignored). It is updated after every run and fix, and shows "—" until the
first run. Delete it to reset the totals.

### Setting `FIREWORKS_API_KEY`

Put your Fireworks key in `.env`:

```
FIREWORKS_API_KEY=fw_...
```

Restart the server after changing it. `.env` is gitignored. Without a key,
Blitz still runs plain mutation testing. The page shows "Add
FIREWORKS_API_KEY to .env to enable AI test writing", and the smart mutants
and test writing are hidden.

### Run Blitz's own tests

```bash
.venv/bin/pytest tests
```

These cover the mutator (each operator), the runner (pass/fail/timeout,
isolation), the fixer's verification logic (with a stubbed AI client, so no
network is used), and the API limits.

## Use it on a real project (CLI)

```bash
.venv/bin/pip install -e .                    # installs the `blitz` command (into the venv)

blitz run path/to/project                     # judge the tests: score + missed mutants
blitz run . --diff origin/main                # only lines changed vs a git ref (what the PR bot uses)
blitz run . --fix --swarm 5 --html report.html --json blitz.json
blitz fix . --yes                             # run + write the verified tests into tests/test_blitz_<module>.py
blitz run . --min-score 70                    # exit 1 below 70% (CI gate)
blitz serve                                   # the web UI on http://127.0.0.1:8000/app
blitz check . --diff HEAD                     # compact: score + one line per missed bug (agents, hooks)
blitz mcp                                     # MCP server for coding agents (pip install -e ".[mcp]")
blitz agents install claude --hook            # register it with Claude Code / codex / opencode / cursor
```

How project mode works:
1. **Detect.** Blitz finds source files (`src/` or flat layout), test files (pytest `testpaths` if
   set), configs and `conftest.py`.
2. **Set up an isolated venv.** It creates one per project, cached in `~/.blitz/venvs` by a hash of
   the dependency spec, and installs the dependencies and pytest. Your project itself is put on
   `PYTHONPATH` from a temp workspace copy, so mutated copies always shadow it.
3. **Run a baseline.** The suite must pass before mutation; otherwise Blitz stops with the pytest
   output.
4. **Mutate per file.** Each mutant runs only the tests that import its module (static import scan),
   in parallel worker copies, one per CPU (up to 8).
5. **Same AI pipeline as the web app.** Smart mutants, the swarm, two-way verification, equivalence
   checks and breaking inputs all work as they do in the web UI. Verified tests are written in your
   project's style to `tests/test_blitz_<module>.py`.

Limits: `--max-files` (default 20), `--max-mutants` per file (default 40, sampled evenly), `--budget`
seconds. The CLI reads `FIREWORKS_API_KEY` from the environment or from a `.env` in the current
folder. In the web app, the **Project** tab does the same for a public GitHub URL or an uploaded `.zip`.

## Benchmarks

Real open-source projects at pinned commits (`blitz run --fix --swarm 3 --max-mutants 25`, smart
mutants on), Python and TypeScript. Every number was measured. Details and per-project JSON are
in [`benchmarks/results.md`](benchmarks/results.md). Reproduce with
`.venv/bin/python benchmarks/run_benchmarks.py`.

| Project @ commit | Files | Mutants | Caught | Missed | ≡ Likely equiv. | Verified tests | Score before → after | Swarm attempts | Total wall-clock | Models (Nexus Auto) |
|---|---|---|---|---|---|---|---|---|---|---|
| [boltons](https://github.com/mahmoud/boltons/tree/d31d821d56c8f7756af9c30a864077f2e5855321) `d31d821` | `strutils.py`, `mathutils.py`, `queueutils.py` | 68 (12 AI) | 45 | 23 | 0 | 19 | 66% → **94%** | 69 in 133s | 368s | `deepseek-v4p1-flash-1017-ultrafast`, `glm-5p3`, `glm-5p3-flash` |
| [toolz](https://github.com/pytoolz/toolz/tree/451af60dec590a6010e2babdbf391ea8f815122f) `451af60` | `itertoolz.py`, `dicttoolz.py`, `functoolz.py` | 81 (18 AI) | 72 | 7 | 0 | 6 | 89% → **96%** | 21 in 373s | 678s | `deepseek-v4p1-flash-1017-ultrafast`, `glm-5p3`, `glm-5p3-flash` |
| [more-itertools](https://github.com/more-itertools/more-itertools/tree/a54fa18cd4c8be04382216eb026ec686fda69e3d) `a54fa18` | `recipes.py`, `more.py` | 62 (12 AI) | 45 | 11 | 0 | 7 | 73% → **79%** | 32 in 376s | 2517s | `deepseek-v4p1-flash-1017-ultrafast`, `glm-5p3`, `glm-5p3-flash` |
| [fastapi-book-project](https://github.com/jeffmaine/fastapi-book-project/tree/4edf4c3d3cbb9701a1c8ceb1560d740a4563df6c) `4edf4c3` | `api/routes/*.py` | 12 (3 AI) | 5 | 7 | 0 | 6 | 42% → **92%** | 21 in 44s | 99s | `deepseek-v4p1-flash-1017-ultrafast`, `deepseek-v4p1-flash-1214` |
| [ufo](https://github.com/unjs/ufo/tree/f06c800d0c59f2a4a1b9ba65eb6cb61a84419be6) `f06c800` (TypeScript · Vitest) | `utils.ts`, `query.ts`, `parse.ts` | 76 (8 AI) | 67 | 9 | 1 | 7 | 88% → **97%** (adj. 99%) | 27 in 36s | 237s | `deepseek-v4p1-flash-1017-ultrafast`, `glm-5p3`, `glm-5p3-flash` |

**Totals:** 299 mutants, 57 missed by the existing suites, 45 new tests written and verified (each passes on the project's code and fails on the bug), 1 likely-equivalent mutants.

Scores are on the sampled mutants. more-itertools has an 18-second, 21k-subtest suite, which is why
its wall-clock is long. We also tried radash (TypeScript, Jest), but its own suite fails on Node 24
with its pinned Jest 28 ("Can't install fake timers twice"), and Blitz won't mutate a project whose
baseline is red.

## Examples

The picker has six demos. Each has tests that pass but are weak in a
realistic way:

- **Shopping cart** (default): only one happy-path cart is tested. The
  discount threshold, coupon, free-shipping boundary and tax rounding are
  never checked.
- **Voting age**: the boundary age 18 and the student discount are never
  checked.
- **Password checker**: tests use one strong and one obviously weak
  password, so the length limits, digit, uppercase and common-password
  rules are never checked one at a time.
- **Bank account**: the exact-balance and exact-daily-limit cases are never
  tested.
- **Wallet & refunds (fintech, 🛡 Security)**: payments, refunds, an idempotency key,
  admin-only reversal and a login lockout. The tests pass, but they never try a second refund, a
  replayed payment, a non-admin, a sixth login attempt, or check what an error message reveals.
- **Checkout (TypeScript, Vitest)**: two orders are tested, so the 100.00 discount tier, the
  member discount, the promo threshold and the free-shipping boundary are never pinned down.

## Screenshots

The landing page:

![Blitz landing page](docs/landing-hero.png)

The swarm racing: 5 agents per missed bug, each lane writing and verifying its own test
(Password checker, replayed from a real run):

![Blitz swarm lanes racing](docs/swarm-racing.png)

After the fix: 28% → 100%, 65 attempts in 22.0s (10.8× parallel speedup). The Nexus panel
groups calls by step with p50/p95 and tok/s:

![Blitz workspace after a swarm fix](docs/app-after-swarm.png)

One fixed bug: the lanes (🏆 = the winner), the reason, the breaking input run on original vs
bug, and the verified test:

![A fixed mutant card](docs/fixed-card.png)

TypeScript + Vitest: the Checkout example, 48% → 100% with smart mutants, the swarm and breaking
inputs (real web run):

![Blitz on a TypeScript example](docs/typescript.png)

⚔️ Race: the recorded live-demo race on Password checker. Blitz swarm 78.6s vs one sequential
agent 136.5s, 8/8 verified each:

![Race mode](docs/race.png)

Inside a coding agent: the real recorded Claude Code run, with the Stop hook and `blitz_fix`:

![Works inside your coding agent](docs/agents-section.png)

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

## 🛡 Security mode

Ordinary mutants ask *"would your tests notice an off-by-one?"*. Security mode asks *"would your
tests notice if a protection vanished?"*. Switch on **🛡 Security** in `/app` (or pass
`blitz run|fix|check --security`) and Blitz also plants these bugs, each a single change that
parses:

| Kind | Example change | Impact shown on the card |
|---|---|---|
| authorization | `if not user.get("is_admin"): raise …` removed | anyone could call reverse() without the permission it checks |
| idempotency | `if idempotency_key in self.processed: return …` removed | the same request could go through pay() twice (a double charge) |
| money rule | `if already + amount > paid: raise …` removed · `round(x, 2)` → truncation · fee sign flipped | refund() would let a customer refund more than they paid |
| lockout | `if self.failed_logins >= MAX_LOGIN_ATTEMPTS: raise …` removed | attackers could keep trying login() without ever being locked out |
| input validation | `if amount <= 0 or amount > MAX: raise …` removed | deposit() would accept invalid input |
| secret leak | `raise WalletError("wrong pin")` → `… + str(pin)` | the pin would be written into error messages / logs |

Guards are found structurally: an `if` without `else` whose body only raises or returns. They are
classified by the words in their condition. Smart mutants get a security angle too. The result is a
separate **Security score**, and the swarm is told what the bug would let someone do, so it writes
the test a security reviewer would want.

Measured on the **Wallet & refunds (fintech)** example (its tests pass but only cover happy paths):

| | Mutation score | 🛡 Security score |
|---|---|---|
| Existing tests | 29% (12/41) | **8% (1/12)** |
| After `--fix --swarm 3 --security` (72.7s) | 100% | **100% (12/12)**, every security bug has a verified test |

The same numbers come out of project mode (`blitz check --security` on the wallet as a package).
In the browser with smart mutants on: 26% → 100%, security 6% → 100% (18 security mutants).

## Works inside your coding agent

```bash
.venv/bin/pip install -e ".[mcp]"
blitz agents install claude --hook     # or codex | opencode | cursor; shows the diff, asks first
```

Your agent can then call `blitz_check` (score + missed bugs), `blitz_explain` (a breaking input)
and `blitz_fix` (verified tests, optionally written into the project). The Claude Code Stop
hook runs `blitz hook claude-stop`. It checks only the changed lines, with AST mutants and no
AI, and blocks the agent once if the score is under the threshold. Full setup for every agent:
[docs/agents.md](docs/agents.md).

A real recorded run is in [examples/agent-demo/RUN.md](examples/agent-demo/RUN.md). Claude is
asked for a loyalty discount with "just one quick happy-path test". The hook stops it at
**40%** (4/10) on the changed lines. Claude calls `blitz_fix`, and finishes at **90%** (100%
adjusted: the survivor is an equivalent default value), with 13 tests passing.

## VS Code extension

`editors/vscode/` contains a TypeScript extension. It's packaged as
[`editors/vscode/dist/blitz-mutation-testing-0.1.0.vsix`](editors/vscode/dist/blitz-mutation-testing-0.1.0.vsix):

```bash
code --install-extension editors/vscode/dist/blitz-mutation-testing-0.1.0.vsix
# then set "blitz.command" to your blitz path, e.g. /path/to/blitz/.venv/bin/blitz
```

- **On save** (debounced), it runs `blitz check --diff HEAD --json`. Every bug your tests miss on
  the changed lines becomes a warning squiggle on the exact token, with the message
  *"Your tests still pass if this line reads `if (weightKg >= 20)`…"*.
- **Blitz: Check this file** checks the whole file.
- **⚡ Write the missing test** is a CodeLens on each flagged line. It runs `blitz fix --line FILE:LINE`,
  inserts the verified test into the right test file, opens it beside the code, and the squiggles
  go away.
- The **status bar** shows the mutation score.

Tested in a real VS Code 1.151 (`@vscode/test-electron`) on `examples/ts-demo-project`:
- the check produced 7 warnings in 10.3s and 3 CodeLenses;
- "⚡ Write the missing test (4 bugs on this line)" wrote 3 verified tests in 60.6s, and the
  warnings dropped from 7 to 3.

Details are in [docs/vscode-run.md](docs/vscode-run.md). Build it yourself:
`cd editors/vscode && npm install && npx tsc -p . && node out/test/core.test.js && npx @vscode/vsce package --no-dependencies`.

## ⚔️ Race mode

Switch on **⚔️ Race** in `/app` and Blitz runs the same fix job twice at the same time:

- **⚡ Blitz swarm:** N agents per missed bug, all calls in parallel through Nexus Auto, and
  parallel verification and re-scoring.
- **🐢 Baseline:** one agent, one AI call at a time, then sequential verification and re-scoring.

Both lanes get two big live timers and verified-test counters. When both finish, the verdict
*"Blitz was X.X× faster"* is computed from the server's own timings.

Measured (sandboxed web server, swarm 5):

| Example | Blitz swarm | Baseline | Verified (both) | Speed-up |
|---|---|---|---|---|
| Voting age (5 missed) | 56.4s | 105.6s | 5/5 | **1.9×** |
| Password checker (8 missed, backend run) | 49.9s | 94.7s | 8/8 | **1.9×** |
| Password checker (8 missed, sandboxed recording) | 78.6s | 136.5s | 8/8 | **1.7×** |
| Password checker (13 missed, the current live-demo race, no sandbox) | 32.8s | 110.6s | 13/13 | **3.4×** |

To be honest about the comparison: both lanes use Nexus Auto, because this key's plan can't call a
"non-Ultra-fast" model directly. The race measures what parallel agents plus parallel
verification buy over one sequential agent. The swarm also makes 5× the AI calls (25 vs 5) to
pick the simplest verified test. With both lanes sharing one machine, the speed-up is lower than
the swarm's own call parallelism (4.6–12×).

## Sandboxed execution

Blitz runs your tests hundreds of times, so it can run every one of them in a **throwaway Docker
container**:

```bash
blitz run . --sandbox docker        # or --sandbox auto (Docker when available); default for the CLI: off
BLITZ_SANDBOX=off blitz serve       # the web server uses auto by default
```

Each test run gets no network (`--network none`), a read-only image, a size-limited tmpfs
workspace (sources are mounted read-only and copied in), a non-root user, all capabilities
dropped with `no-new-privileges`, 1 CPU / 768 MB / 256 pids, and a wall-clock timeout that
kills the container.

Project dependencies are installed while the image is built, inside Docker. In sandbox mode Blitz
never runs `pip install` or `npm install` on your machine. Images are cached by dependency hash.
Without Docker, the web UI shows a **⚠ Not sandboxed** badge. With Docker, it shows **🔒 Sandboxed ·
Docker**.

Measured cost (`benchmarks/sandbox_overhead.py`; same mutants and same scores in both modes):

| Case | Mutants | Plain: wall-clock | Plain: per mutant | Sandbox: wall-clock | Sandbox: per mutant | Overhead |
|---|---|---|---|---|---|---|
| Snippet · Python (Password checker) | 12 | 1.7s | 139 ms | 4.2s | 354 ms | +214 ms (2.5×) |
| Snippet · TypeScript (Checkout, Vitest) | 23 | 6.0s | 259 ms | 15.4s | 669 ms | +410 ms (2.6×) |
| Project · Python (examples/demo-project) | 18 | 2.8s | 154 ms | 9.6s | 536 ms | +382 ms (3.5×) |
| Project · TypeScript (examples/ts-demo-project) | 13 | 3.6s | 277 ms | 7.7s | 589 ms | +311 ms (2.1×) |

Each sandboxed test run pays about 0.2–0.4 s for starting and stopping its container, so judging
is 2–3.5× slower. Turn it on for code you don't trust.

## Try the PR bot

Blitz ships as a GitHub Action. On every pull request it mutation-tests **only the lines the PR
changes**, posts one sticky comment (updated on each push), and opens a second PR with tests that
are verified to catch the bugs the existing tests miss.

This repo uses it on `examples/demo-project/` (a small shipping-fee calculator with weak tests):

1. **Add the secret:** *Settings → Secrets and variables → Actions → New repository secret*,
   name **`FIREWORKS_API_KEY`**, value = your Fireworks key.
2. **Allow the bot to open PRs:** *Settings → Actions → General → Workflow permissions →*
   tick **"Allow GitHub Actions to create and approve pull requests"**.
3. **Open a PR that changes a line in `examples/demo-project/src/shipfast/fees.py`**, e.g. from the
   prepared branch `demo/blitz-pr-bot`:
   *Pull requests → New pull request → base: `main`, compare: `demo/blitz-pr-bot` → Create*.
4. Watch the **Blitz** check run. You get a comment like *"Score 0% → 80% · adjusted 100%"* with
   the missed mutants, each verified test and its breaking input, and a PR
   `Blitz: N verified tests for #<n>` into your branch.

Use it in your own repo (`.github/workflows/blitz.yml`):

```yaml
on: pull_request
permissions:
  contents: write        # push the blitz/tests-for-pr-<n> branch
  pull-requests: write   # sticky comment + test PR
jobs:
  blitz:
    if: ${{ !startsWith(github.head_ref, 'blitz/') }}
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with: { ref: "${{ github.event.pull_request.head.sha }}", fetch-depth: 0 }
      - uses: hoymick/blitz@main
        with:
          fireworks-api-key: ${{ secrets.FIREWORKS_API_KEY }}
          path: .            # project folder
          swarm: "3"         # AI agents per missed mutant
          fix: pr            # pr | comment | off
          min-score: ""      # e.g. "70" to fail the check below 70%
```

The action only uses `GITHUB_TOKEN` with `contents: write` and `pull-requests: write`. It pushes
only to its own `blitz/tests-for-pr-<n>` branch, never to your branch or a protected one. For pull
requests from forks it comments only. The Fireworks key is passed to Blitz alone; the project's
code runs with a stripped environment and never sees the key or the GitHub token.

## Badge: Blitz on itself (dogfood)

**Blitz raised its own mutation score from 47% to 86% by writing 40 verified tests for itself.**

The badge at the top (currently **83%**, re-measured) is Blitz's mutation score on its own core: `blitz/mutator.py`,
`smart_mutants.py`, `stats.py`, `badge.py` and `runner.py`, 74 plain AST mutants, no AI in the
measurement. Measured 2026-12-15:

| | Score | Caught | |
|---|---|---|---|
| Before (Blitz's own tests) | 47% | 35 / 74 | the first badge said 28% on 4 of these files |
| `blitz run . --fix --swarm 3` | — | 40 of 43 missed mutants got a verified test | `smart_mutants` tested with a stubbed AI client (it takes the chat function as an argument) |
| After review, tests kept in `tests/test_blitz_*.py` | **86%** | 64 / 74 | |
| **Re-measured after adding the sandbox + security code** (same command, 2026-12-15) | **83%** | 73 / 88 | the badge; the new `runner.py` sandbox paths and the security angle in `smart_mutants.py` added 14 mutants, some untested |

Every generated test was reviewed by hand before it was kept:
- **Consolidated.** Duplicates were merged into parametrised tables (the 10 badge tests were 5
  identical pairs), so 40 tests became 23.
- **Dropped (3).** A timeout test that relied on a `SIGALRM` trick (slow, Unix-only); a test
  that subclassed `str` to fake `find`/`rfind`; and a test pinning the JSON file's exact
  indentation. Their 3 mutants stay uncaught.
- **Still missed (7).** These are uncaught on purpose: 3 mutator counters Blitz couldn't verify
  a test for (1 likely equivalent), and 4 `_extract_json` edge cases Blitz didn't target.

Two engine fixes came out of this run: project workspaces no longer copy `.env` files (user code
could otherwise read the key from disk), and `from pkg import sibling` no longer makes a test
"relevant" to every module of `pkg` (each mutant now runs about 40s faster).

Make one for your own project:

```bash
blitz run . --json blitz.json && blitz badge blitz.json --out blitz-badge.json   # commit it, then:
# ![Blitz score](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/OWNER/REPO/main/blitz-badge.json)
```

## API

- `POST /api/run/stream` (SSE): `{code, tests, smart, language?}` → `language`, `start`, `mutant`,
  `ai_call`, `status`, `done` events (`language`: `python` | `typescript` | `javascript`, auto-detected)
- `POST /api/fix/stream` (SSE): `{code, tests, mutants, score_before,
  all_mutants, swarm, ultrafast}` → `state`, `lane` (per swarm agent), `ai_call`, `result`,
  `breaking`, `equiv`, `done` (scores, adjusted score, swarm stats, phase timings)
- `POST /api/race/stream` (SSE): same body as fix → every event tagged `race_lane`
  (`blitz` | `baseline`), then `race_done` with both lanes' ms, verified tests and `speedup`
- `GET /api/sandbox`: `{sandboxed, mode, docker, limits, message}`
- `POST /api/project/upload` (zip), `POST /api/project/stream` (`{url | upload_id, branch,
  subfolder, include, max_files, max_mutants}`), `POST /api/project/fix/stream` (`{session_id,
  mutants, swarm}`): project mode
- `POST /api/run`, `POST /api/fix` + `GET /api/fix/{job_id}`: the original
  JSON endpoints, still supported
- `GET /api/examples`, `GET /api/ai-status`
- `GET /api/stats`: real local totals (`mutants_tested`, `tests_verified`,
  `avg_run_seconds`; `null` before the first run)
- Pages: `/` is the landing page, `/app` is the workspace. Shared styles are in
  `static/blitz.css`.

## Limitations

- **It runs your code.** Without `--sandbox docker` (CLI default) every mutant runs as a plain
  subprocess in a temp dir, with a timeout and a stripped environment (no API keys or tokens), but
  **not sandboxed**. Use the Docker sandbox (the web server's default when Docker is running) for
  code you don't trust; it costs 2–3.5× in judging time.
- Snippet mode: code and tests are limited to 50 KB together and 60 mutants per run, and tests
  import from `code_under_test`. Project mode: pytest only; the project's suite must pass first;
  large repos are sampled (`--max-files`, `--max-mutants`, `--budget`).
- Swarm speed depends on prompt size. Very large files are sent as a ±80-line excerpt, but their
  swarms are still slower (boltons `strutils.py`: 116s).
- The Ultra-fast router id needs a plan that includes it. Otherwise Blitz uses Nexus Auto.
- **No self-trained test-writer model (yet).** Fireworks trains a GLM 5.3 Flash LoRA for free,
  but evaluating and serving it is billed per token, and our Nexus plan key can't call
  non-router models, so this was stopped before spending anything. What's needed is in
  [docs/finetune-notes.md](docs/finetune-notes.md).
- The AST mutation operators are deliberately simple. Some mutants are
  "equivalent" (they behave the same as the original), and no test can
  catch those.
- AI output varies from run to run. Smart mutants and generated tests can
  differ each time, but Blitz only keeps tests that pass verification.
- Fix jobs for the JSON API are kept in memory and are lost on restart.

---

**How it was built:** in one day with Claude Code (an AI coding agent) routed through Fireworks
Nexus Auto, directed by task specs the builder wrote with AI assistance. See
[docs/HOW_IT_WAS_BUILT.md](docs/HOW_IT_WAS_BUILT.md) for who did what, the timeline, measured
outcomes, what was hard and the honest limitations. The specs are in
[docs/build-specs/](docs/build-specs/), and every measured number has a row in
[BUILD_LOG.md](BUILD_LOG.md).
