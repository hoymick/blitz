# ⚡ Blitz

[![CI](https://github.com/hoymick/blitz/actions/workflows/ci.yml/badge.svg)](https://github.com/hoymick/blitz/actions/workflows/ci.yml)
[![Blitz score](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/hoymick/blitz/main/blitz-badge.json)](docs/badge.md)

**Blitz finds the bugs your tests would miss, then writes tests that are proven to catch them.**

`Indie track · Nexus Auto (Open + closed)`

**Python · TypeScript · Rust.** Live mode runs Python in your browser; the CLI runs all three.

**Who it's for:** teams shipping code written by AI coding agents. Your agent says the tests
pass. Blitz shows whether they would actually catch a bug, and fixes the gap with tests it has
run.

> AI writes more code than people can review. Passing tests ≠ protective tests. Blitz shows the
> difference in seconds.

**Verify it without an API key:** `.venv/bin/python benchmarks/replay_case.py` — replays one saved Blitz test on the pinned buggy and fixed commits (needs `git`, network once to clone boltons, and pytest in `.venv`). It passes only when the buggy commit fails with an assertion and the fixed commit passes; the expected output is in [Real bugs caught](#real-bugs-caught-10-historical-correctness-regressions) below.

## Real bugs caught: 10 historical correctness regressions

Ten real bug-fix commits from three public repos (more-itertools, toolz, boltons), each pinned to
the buggy commit (the parent of the fix) and the fixed commit. All three methods get the same
inputs: the changed source files after the fix, the existing tests, and the commit title. The fix
diff and the upstream regression test are kept out of every prompt. **A catch means the generated
test fails with an assertion on the buggy commit and passes on the fixed commit** — a setup,
import or collection error does not count.

| Method (same model: Nexus Auto) | Cases caught | Distinct verified regression tests | End-to-end p50 |
|---|---|---|---|
| Existing tests (no AI) | 0/10 | 0 | 1.8 s |
| One-shot Nexus Auto (1 call) | 8/10 | 8 | 18.0 s |
| **Blitz** (hybrid fast path) | **10/10** | **26 tests across 10 cases** | 72.1 s |

- **Both cases one-shot missed were caught by Blitz:** `more-itertools-1f0053e0d9` and
  `boltons-76e92098de`. Replay both with their exact saved tests (no API key):
  `.venv/bin/python benchmarks/replay_case.py --batch` — 2/2 passed:
  ```
  PASS    more-itertools-1f0053e0d9 test-id regression — fails with an assertion on buggy, passes on fixed
  PASS    boltons-76e92098de test-id 0 — fails with an assertion on buggy, passes on fixed
  2/2 passed
  ```
  On the buggy commits that is `assert [1e+16, …, 0.0] == [1e+16, …, 0.5]` (2 failed, 1 passed) and
  `assert 1 == 2` (1 failed); on the fixed commits 3 passed and 1 passed. A case with no saved
  test is reported `MISSING`; a setup, import or collection error is reported `ERROR` and fails the
  batch.
- **Per-case evidence:** [benchmarks/regressions_evidence.md](benchmarks/regressions_evidence.md)
  (pinned commits, each arm's outcome and timing, and the saved test ids that can be replayed with
  `--case <id> --test-id <t>`).
- **Time tradeoff:** Blitz is slower end to end (p50 72.1 s vs 18.0 s) because it runs the swarm
  and verifies each test against a mutant as well as the original code; in return it covers 10/10
  cases and produces 26 distinct verified tests instead of 8. Of those 26, all fail with an
  assertion on the buggy commit. Blitz also produced 15 further verified tests that pass on both
  commits (they test behaviour that did not change between them; recorded as `1 passed` on both in
  the raw results) — they are not counted as catches. No case is unexplained.
- **The 4.5 s figure is a different timing boundary:** it is the median time from the start of
  Blitz's PR check until its first verified test is published (the one-shot regression pass,
  verified on the original code and a mutant). It is **not** the end-to-end historical
  verification time above, which includes the whole run and checking every generated test on the
  buggy and fixed commits (p50 72.1 s; Blitz run alone p50 71.0 s, p90 157.1 s).
- **Verify it yourself, no API key:** `.venv/bin/python benchmarks/replay_case.py` replays the saved
  `boltons-76e92098de` test on both commits (expected output below). The first run clones boltons
  from GitHub into `benchmarks/.work/regressions/` (network needed once); pytest comes from the
  Python you run it with (`.venv`), and boltons has no runtime dependencies.
  ```
  $ .venv/bin/python benchmarks/replay_case.py
  Case: boltons-76e92098de — tableutils: materialize iterator headers, rewiden headerless tables on extend, close table before bottom metadata (#561, #497, #558)
  Buggy commit: 2873144dc5646331e9466893424fd7b42334d25e
  Fixed commit: 76e92098de2f87d0c44e6a68a329d71f12fd51f5
  ...
  E       assert 1 == 2
  FAILED tests/test_blitz_replay.py::test_blitz_0_headerless_extend_recomputes_width
  1 failed in 0.04s
  ...
  1 passed in 0.02s
  buggy: rc=1 assertion failure: True (1 failed in 0.04s)
  fixed: rc=0 passes: True (1 passed in 0.02s)
  REPLAY OK: the saved test fails on the buggy commit and passes on the fixed commit
  ```
- **Raw data and method:** [benchmarks/regressions_results.json](benchmarks/regressions_results.json)
  (per-case results, the exact generated tests and their buggy/fixed output) ·
  [benchmarks/regressions.json](benchmarks/regressions.json) (frozen case list, pinned SHAs) ·
  [benchmarks/regressions.md](benchmarks/regressions.md) (tables and targets) ·
  [benchmarks/regressions.py](benchmarks/regressions.py) and
  [benchmarks/README.md](benchmarks/README.md) (methodology and commands).

These are historical regression catches (generated tests checked against real bug-fix commits),
separate from the mutation-score benchmarks further down.

## Three-case smoke benchmark (Python · TypeScript · Rust)

One real historical correctness fix per language, frozen in
[benchmarks/smoke3_cases.json](benchmarks/smoke3_cases.json) before either arm ran. Both arms get
the same requested model (`auto`), the same source scope (the files the fix changed) and the same
existing-test context (the fixed tests minus the upstream regression test); the fix diff, the
commit message and the upstream regression test are kept out of both prompts, and the buggy
checkout is used only for scoring. **One-shot** is one model call that writes a test; **Blitz**
plants mutants on the changed lines and its swarm writes verified tests. A catch = the exact
generated test fails with an assertion on the buggy commit and passes on the fixed commit;
build, import and collection errors are errors. Raw data (exact tests, calls, tokens, timings):
[benchmarks/smoke3_results.json](benchmarks/smoke3_results.json).

| Language | Pinned case (buggy → fixed) | One-shot | Blitz | Elapsed (one-shot / Blitz) | Replay command |
|---|---|---|---|---|---|
| Python | more-itertools `a6df84dc` → `4348a0ec` (slice a `SequenceView`) | miss (test fails on both commits) | miss (1 verified test, passes on both) | 299.6 s / 107.0 s | `.venv/bin/python benchmarks/replay_case.py --smoke3 --case py-more-itertools-4348a0ec` |
| TypeScript | ufo `5fb179d5` → `eb29945` (`withBase` / `withoutBase` prefix match) | **catch** | **catch** (1 of 2 verified tests) | 7.1 s / 45.0 s | `.venv/bin/python benchmarks/replay_case.py --smoke3 --case ts-ufo-eb29945` |
| Rust | semver `8d8bdb2a` → `ce1fef1` (`'\0'` in parse error messages) | error (test uses a private helper that does not exist on the buggy commit) | error (1 verified test, same; 1 verified test passes on both) | 18.6 s / 108.3 s | `.venv/bin/python benchmarks/replay_case.py --smoke3 --case rs-semver-ce1fef1` |

- **Result: 1 catch per arm out of 3 cases.** TypeScript was caught by both arms. Python was missed
  by both (the one-shot test failed on both commits; Blitz's verified test passed on both). Rust
  produced errors, not catches: both generated tests call `QuotedChar`, a private helper the fix
  introduces, so they compile on the fixed commit and fail to compile on the buggy one. No run
  was incomplete or timed out; no setup blocker.
- **Extra work Blitz does:** 20 model calls and 105,317 tokens across the three cases versus 3
  calls and 77,824 tokens for one-shot (per-case numbers are in the raw JSON).
- **Replay all of it (no API key, no model calls):** `.venv/bin/python benchmarks/replay_case.py --smoke3`
  — it replays every saved test from both arms against both pinned revisions with pytest, the
  project's Vitest and cargo test, and prints `PASS`, `MISS`, `ERROR` or `MISSING` per test
  (`2/8` replayed tests pass: the two TypeScript catches). It exits 1 unless every replayed test
  passes. One-time setup: the first run clones the three repos (network) and installs ufo's
  Vitest dependencies; `cargo` and Node.js must be on PATH.
- The first Rust pick (semver `af79743`) was dropped before scoring: its own suite fails on a
  clean fixed checkout with rustc 1.92 (`'\0'` vs `'\u{0}'` in an error-message test), which is
  exactly what `ce1fef1` fixes.

## The hero flow: Check → Fix → proven tests

1. **Check.** Blitz plants small bugs in your code, one change each (mutation testing), runs
   your tests against every one, and shows which bugs get past them. AST rules plant bugs like
   `>=` → `>`, and Fireworks Nexus Auto proposes realistic ones.
2. **Fix.** For each missed bug, several AI agents write a candidate test in parallel.
3. **Proven tests.** Blitz keeps a test only if it **passes on your code and fails on the bug**.
   Each kept test comes with the concrete input that proves it (`can_vote(18) → original True,
   bug False`). The score is re-measured with the new tests.

![Blitz after a fix run: score, swarm, verified tests](docs/app-after-swarm.png)

## Headline: Blitz on a real AI-written change

Claude Code added two endpoints and 12 tests to
[fastapi-book-project](https://github.com/jeffmaine/fastapi-book-project) (`4edf4c3`); all 18 tests
passed. Blitz ran on exactly that diff, in its Docker sandbox:

| | Bugs planted on the changed lines | Caught by the agent's tests | Blitz added | After | Wall-clock |
|---|---|---|---|---|---|
| default | 16 (6 from Nexus Auto) | **16/16 (100%)** | nothing to fix | 100% | 62.5 s |
| `--security` | 19 (9 🛡) | 18/19 (95%), 🛡 89% | **1 verified test** (rounding vs truncation of `average_year`) | **100%**, 🛡 100% | 181 s |

The agent's tests were protective, and Blitz proved that in a minute. Security mode found the
one edge they missed (the agent's test data averaged to 1990.333…, where rounding and truncation
agree) and closed it with a test that has been run. Prompts, diff, JSON and the human-baseline
script (*human baseline: not yet measured*) are in [docs/hero-run.md](docs/hero-run.md).

## How Blitz uses Nexus

- **Build (open + closed):** Blitz was built with Claude Code routed through Nexus (`nexus claude`).
  In this build session, `nexus claude usage` shows **778 of 1,026 calls (76%) on closed Claude Opus**
  for planning and coding, and **248 (24%) on open-weight DeepSeek / GLM models** via Nexus.
- **Runtime (open Ultra-fast):** the product only calls Nexus Auto (`model="auto"`). Every response's
  `model` field in the benchmarks and replays is an open-weight model, mostly Ultra-fast DeepSeek
  (`deepseek-v4p1-flash-1017-ultrafast`, `deepseek-v4p1-flash-1214-ultrafast`, `glm-5p3`, `kimi-k3p1-pro-ultrafast`).
- **Parallel fan-out:** on the Password checker (an example written for Blitz) 60 swarm calls
  finished in 20.8 s of wall-clock while the call times add up to 188.6 s; 60/60 were answered by
  the Ultra-fast DeepSeek model.
- **Measured, the same fix job three ways:** Nexus Auto + swarm **12.8 s**, Auto one-at-a-time
  38.7 s, the `firerouter` route 17.6 s (Password checker, 8/8 verified each).
- Details, raw usage output and the comparison: [docs/nexus.md](docs/nexus.md),
  [docs/nexus-usage.txt](docs/nexus-usage.txt), [docs/nexus-compare.json](docs/nexus-compare.json).

## Measured on real open-source projects

`blitz run --fix --swarm 3 --max-mutants 25` on pinned commits. Sampling is deterministic: up to 25
AST mutants per file, evenly spaced (no random seed), plus up to 6 AI "smart" mutants per file. The
AI outputs vary between runs.

| Project @ commit | Mutants | Score before → after | Verified tests | Wall-clock |
|---|---|---|---|---|
| [boltons](https://github.com/mahmoud/boltons/tree/d31d821d56c8f7756af9c30a864077f2e5855321) `d31d821` | 68 | 66% → **94%** | 19 | 368 s |
| [toolz](https://github.com/pytoolz/toolz/tree/451af60dec590a6010e2babdbf391ea8f815122f) `451af60` | 81 | 89% → **96%** | 6 | 678 s |
| [more-itertools](https://github.com/more-itertools/more-itertools/tree/a54fa18cd4c8be04382216eb026ec686fda69e3d) `a54fa18` | 62 | 73% → **79%** | 7 | 2517 s |
| [fastapi-book-project](https://github.com/jeffmaine/fastapi-book-project/tree/4edf4c3d3cbb9701a1c8ceb1560d740a4563df6c) `4edf4c3` | 12 | 42% → **92%** | 6 | 99 s |
| [ufo](https://github.com/unjs/ufo/tree/f06c800d0c59f2a4a1b9ba65eb6cb61a84419be6) `f06c800` (TypeScript) | 76 | 88% → **97%** | 7 | 237 s |
| [semver](https://github.com/dtolnay/semver/tree/9e60e4c214ce1d6df47e0db031eb5bf9453789d4) `9e60e4c` (Rust) | 25 (+6 that didn't compile, not counted) | 92% → **92%** | 0 | 230 s |

"Score" is the mutation score on the sampled mutants. Every verified test passes on the
project's code and fails on its bug. Full table and JSON: [benchmarks/results.md](benchmarks/results.md). Exact commands and what is
deterministic: [benchmarks/README.md](benchmarks/README.md).

## Quickstart

**In your browser, no install:** [blitz-tests.pages.dev/live.html](https://blitz-tests.pages.dev/live.html)
runs Blitz's engine and pytest in the page (Pyodide). The AI steps use your own Fireworks key,
which stays in the page. You can also
[watch a recorded run](https://blitz-tests.pages.dev/demo.html).

**The local app:**

```bash
git clone https://github.com/hoymick/blitz && cd blitz
python3 -m venv .venv && .venv/bin/pip install -e .
echo "FIREWORKS_API_KEY=fw_..." > .env      # optional: enables the AI steps
.venv/bin/uvicorn app:app                    # → http://127.0.0.1:8000/app
```

**The CLI, on your own project:**

```bash
blitz run path/to/project                    # score + the bugs your tests miss
blitz fix path/to/project --yes              # write verified tests into tests/
blitz run . --diff origin/main               # only the lines you changed
```

More: [docs/cli.md](docs/cli.md).

## Also works in…

- **Your pull requests:** a GitHub Action posts the score for changed lines and opens a PR with
  verified tests. See [docs/pr-bot.md](docs/pr-bot.md). The hybrid fast path (120 s end-to-end
  budget) runs a one-shot regression pass first and publishes its test as soon as it is verified
  while the swarm continues; it reports completed / incomplete / failed / no eligible changes.
  Historical regressions: [benchmarks/regressions.md](benchmarks/regressions.md).
- **Your coding agent:** an MCP server for Claude Code, Codex, OpenCode and Cursor, plus a Claude
  Code stop hook. See [docs/agents.md](docs/agents.md).
- **VS Code:** squiggles on missed bugs, and "Write the missing test". See
  [docs/vscode.md](docs/vscode.md).
- **JavaScript / TypeScript:** Vitest and Jest. See [docs/typescript.md](docs/typescript.md).
- **Rust:** Cargo crates, `cargo test`, tree-sitter mutants (uncompiled mutants aren't counted). See
  [docs/rust.md](docs/rust.md).
- **🛡 Security mode:** plants bugs like a removed permission check or refund limit, and reports a
  separate Security score. See [docs/security.md](docs/security.md).
- **Docker sandbox:** every test runs in a throwaway container. See
  [docs/sandbox.md](docs/sandbox.md).
- **⚔️ Race:** the swarm (parallel) vs one agent making one call at a time. See
  [docs/race.md](docs/race.md).

## Docs

[How it works](docs/how-it-works.md) · [Live demo site](docs/live-demo.md) ·
[Web API](docs/api.md) · [All features](docs/features.md) · [Badge / dogfood](docs/badge.md) ·
[Limitations](docs/limitations.md) · [Fine-tuning notes](docs/finetune-notes.md) ·
[**How it was built**](docs/HOW_IT_WAS_BUILT.md) (with AI assistance, in one day) ·
[Build log](BUILD_LOG.md)

Built for the Fireworks Ultra-fast Buildathon (Dec 14–20, 2026). MIT license.
