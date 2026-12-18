# Demo runbook (60–90 s)

Everything here was run and checked; numbers are from the saved artifacts linked below.

## URLs

| What | URL | Status |
|---|---|---|
| Landing page | https://blitz-tests.pages.dev/ | live |
| Live demo, Python in the browser (Pyodide + pytest) | https://blitz-tests.pages.dev/live.html | live, works |
| Live demo, TypeScript / Rust bundled examples | https://blitz-tests.pages.dev/live.html → TypeScript / Rust buttons | **hosted: not available** — Cloudflare Pages Functions (Workers) cannot start Node.js or Cargo; the page shows the exact blocker. Works locally: `.venv/bin/uvicorn app:app` → http://127.0.0.1:8000/app |
| Recorded run (race replay, ~45 s) | https://blitz-tests.pages.dev/demo.html?example=password&race=1 | live |
| Real PR with the Blitz check, sticky comment and artifact | https://github.com/hoymick/blitz/pull/1 | live |
| Hero run on a real AI-written change | [hero-run.md](hero-run.md) | saved |

Hosted vs CLI, plainly: **hosted browser demo = Python only** (mutation testing runs in your
browser). **CLI (`blitz run` / `blitz fix` / `blitz check`) = Python, TypeScript and Rust**
(pytest, Vitest/Jest via the project's runner, `cargo test`), and the local `/app` workspace runs
all three the same way.

## Commands (copy-paste)

```bash
# 1. Local app (Python, TypeScript, Rust examples) — no key needed for the mutation check
.venv/bin/uvicorn app:app --port 8000          # then open http://127.0.0.1:8000/app
.venv/bin/blitz run examples/demo-project --diff HEAD~1 --no-smart   # CLI, changed lines only

# 2. No-key replays: a saved generated test on the pinned buggy and fixed commits (zero model calls)
.venv/bin/python benchmarks/replay_case.py --lang python
.venv/bin/python benchmarks/replay_case.py --lang typescript
.venv/bin/python benchmarks/replay_case.py --lang rust
.venv/bin/python benchmarks/replay_case.py --batch          # the two Python bugs one-shot missed

# 3. Re-run the benchmarks (needs FIREWORKS_API_KEY in .env)
.venv/bin/python benchmarks/regressions.py                  # 10 Python bugs, 15 min cap
.venv/bin/python benchmarks/smoke3.py --workers 4           # Python + TypeScript + Rust cases
```

## Expected on-screen output

- **Landing:** "Your agent says the tests pass. Blitz checks whether they'd catch a bug."; the
  "Real bugs caught" table (existing 0/10 · one-shot 8/10 · Blitz 10/10, 26 tests across 10 cases).
- **Recorded race replay** (`/demo.html?example=password&race=1`): score **33% → 100%**, "Swarm +
  parallel finished 2.6× sooner than one-at-a-time" (29.3 s vs 77.0 s, 12/12 verified each).
- **Local `/app`, TypeScript Checkout example:** **52%** (12/23 caught, 11 missed) in ~5 s,
  "TypeScript · Vitest"; **Rust Rate limiter example:** **56%** (5/9 caught, 4 missed) in ~6 s,
  "Rust (beta) · cargo test".
- **Live demo, Python (Voting age):** **50%** (4/8 caught) in ~1.3 s, "Done: 50% … Python in your
  browser (Pyodide)".
- **PR #1 check:** sticky comment "**Score 0% → 100%** on 9 mutants in the changed lines", 9
  verified tests with breaking inputs; artifact `blitz-report`; the follow-up PR step logs the
  repository-permission blocker (see [pr-bot.md](pr-bot.md)).
- **Replay:** `PASS … fails with an assertion on buggy (fail), passes on fixed (pass)` for each
  Python and TypeScript catch; `MISS` / `ERROR` lines are printed for tests that are not catches.

## Narration script (about 75 s)

> **[0:00] Landing page.** "Your AI agent says the tests pass. The question Blitz answers is
> whether those tests would catch a bug at all."
>
> **[0:10] Recorded run.** "Blitz plants one small bug at a time, runs your tests against each,
> and shows which bugs slip through. On the Password checker the existing tests catch 33%. Blitz
> sends a swarm of agents through Fireworks Nexus Auto, writes a test per missed bug, and keeps
> only tests that pass on your code and fail on the bug. Score: 100%. The swarm ran in parallel:
> 29 seconds instead of 77 one at a time."
>
> **[0:35] Real PR.** "On a real pull request that added EU free shipping, the agent's own tests
> were green. Blitz checked just the changed lines, found 9 bugs the tests missed, and posted a
> comment with a verified test for each. The full report is in the workflow artifact."
>
> **[0:50] Real bug, historical.** "We took ten real bug fixes from open-source projects and
> asked two things to catch each bug from the code: one Nexus call, and Blitz. One-shot caught 8
> of 10; Blitz caught all 10, with 26 distinct verified tests. Each saved test can be replayed
> without a key on the buggy and the fixed commit."
>
> **[1:10] Close.** "Blitz is a CLI, a PR bot, a VS Code extension and an MCP server for your
> coding agent. Python, TypeScript and Rust. The Python demo runs right in your browser at this
> URL."

## How Nexus helped build Blitz (concrete)

- **Building Blitz itself, through Nexus:** `nexus claude on` routed Claude Code through Nexus.
  In this build session `nexus claude usage` recorded **1,026 calls: 778 (76%) on closed Claude
  Opus** for planning and coding, and **248 (24%) on open-weight models** through Nexus
  (`deepseek-v4p1-flash-1214-ultrafast` 127, `deepseek-v4p1-flash-1017-ultrafast` 59, `glm-5p3`
  62). Raw output: [nexus-usage.txt](nexus-usage.txt).
- **The product at runtime, through Nexus Auto (`model="auto"`):** on the hero run (Claude Code's
  own change to `fastapi-book-project`), Blitz's smart mutants and swarm wrote the test
  `test_blitz_11_average_year_rounding_boundary`, verified to pass on the agent's code and fail on
  a rounding-to-truncation bug the agent's 18 passing tests missed. The 4 swarm calls that run
  were answered by `deepseek-v4p1-flash-1214-ultrafast` (the `model` field of each response; see
  [hero-run.md](hero-run.md)). On the 10-case Python benchmark, Nexus Auto's routing is recorded
  per call in [benchmarks/regressions_results.json](../benchmarks/regressions_results.json).
