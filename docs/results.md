# Results and evidence

Everything measured, with the files it comes from. Moved out of the README to keep it short; nothing was deleted.

- 10-case Python historical benchmark: [regressions.json](regressions.json), [regressions_results.json](regressions_results.json), [regressions_evidence.md](regressions_evidence.md), [regressions.md](regressions.md)
- Python + TypeScript + Rust benchmark: [smoke3_cases.json](smoke3_cases.json), [smoke3_results.json](smoke3_results.json), [replay_output.txt](replay_output.txt)
- Hero run on an AI-written change: [hero-run.md](hero-run.md)
- Nexus usage, comparison and live telemetry: [nexus.md](nexus.md), [nexus-usage.txt](nexus-usage.txt), [nexus-compare.json](nexus-compare.json), [nexus-telemetry.json](nexus-telemetry.json)
- Open-source mutation benchmarks: [results.md](../benchmarks/results.md)
- PR bot on PR #1: [pr-bot.md](pr-bot.md)

## Audit (Dec 18): strict rule, zero-test runs, crashes

Every saved catching test was re-run with no model calls ([benchmarks/audit_catches.py](../benchmarks/audit_catches.py),
raw: [benchmarks/audit_catches.json](../benchmarks/audit_catches.json)) and classified from the
runner's own output:

- **strict catch:** fails *with an assertion* on the buggy commit (`assert`, `AssertionError`,
  `pytest.raises` not raised, `expect(...)`, `assert_eq!`, `#[should_panic]` that did not panic)
  and passes on the fixed commit with at least one test actually run;
- **bug_crash:** the code under test itself raised / panicked on the buggy commit (e.g.
  `StopIteration` inside toolz, `ValueError` inside more-itertools, a subtract-overflow panic inside
  unicode-segmentation) and the same test passes on the fixed commit — reported in a separate column;
- **broken_test:** `NameError` / `ImportError` / `AttributeError` / missing symbol, a compile error,
  or an error raised in the test's own code — never a catch (one real case, boltons `2ecf547be0`,
  raises `AttributeError` inside the library; it is still counted as broken, conservatively);
- **zero_tests:** a run that executed 0 tests is never a pass. The Rust replay lines that showed
  `fixed: pass — 0 passed; 0 failed; 8 filtered out` were a display artifact: cargo prints one
  result line per test target, and the replay printed the last one (an integration-test binary).
  The generated test ran in the lib target (`1 passed`). Counts are now summed over all targets,
  generated Rust tests run with `--lib`, and 0 tests run is classified `zero_tests` in both
  `smoke3.py` and `replay_case.py` for every language.

What changed: Python one-shot's 8 recorded catching tests split into 4 strict + 2 bug_crash + 2
broken_test; Blitz's 26 into 16 strict + 5 bug_crash + 5 broken_test. TypeScript Blitz's 7 into 4
strict + 3 bug_crash. Every earlier Rust "catch" (first run and timeout rerun) was a library panic
(bug_crash), not an assertion. The earlier tables further down are kept and labelled
**before audit**.

## Audited results (strict)

### Python — 10 historical regressions

| Case | One-shot: strict · +bug_crash | Blitz: strict · +bug_crash |
|---|---|---|
| `more-itertools-1f0053e0d9` | — 0 · — 0 | ✅ 1 · ✅ 1 |
| `more-itertools-7807902599` | ✅ 1 · ✅ 1 | ✅ 4 · ✅ 4 |
| `more-itertools-9b2f584333` | — 0 · — 0 (broken 1) | — 0 · — 0 (broken 1) |
| `more-itertools-fbd55137fe` | ✅ 1 · ✅ 1 | ✅ 1 · ✅ 2 |
| `toolz-d2eba0374a` | — 0 · ✅ 1 | — 0 · ✅ 3 |
| `toolz-5a7e078c94` | ✅ 1 · ✅ 1 | ✅ 3 · ✅ 3 |
| `boltons-76e92098de` | — 0 · — 0 | ✅ 2 · ✅ 2 |
| `boltons-8a49b74eb9` | ✅ 1 · ✅ 1 | ✅ 3 · ✅ 3 |
| `boltons-1c2db4664d` | — 0 · ✅ 1 | ✅ 2 · ✅ 3 |
| `boltons-2ecf547be0` | — 0 · — 0 (broken 1) | — 0 · — 0 (broken 4) |
| **Unique bugs caught (strict · strict+bug_crash)** | **4/10** · 6/10 | **7/10** · 8/10 |
| Generated tests that catch (strict · strict+bug_crash) | 4 · 6 | 16 · 21 |

### TypeScript — 4 cases (matched = min(6, Blitz calls) one-shot calls, first run)

| Case | One-shot: strict · +bug_crash | Matched: strict · +bug_crash | Blitz: strict · +bug_crash |
|---|---|---|---|
| `ts-ufo-eb29945` | ✅ 1 · ✅ 1 | ✅ 6 · ✅ 6 | ✅ 1 · ✅ 1 |
| `ts-ufo-5cd9e67` | ✅ 1 · ✅ 1 | ✅ 2 · ✅ 2 | — 0 · — 0 |
| `ts-ufo-4d024df` | — 0 · — 0 | — 0 · — 0 | ✅ 3 · ✅ 3 |
| `ts-ufo-7959de5` | — 0 · — 0 | — 0 · — 0 | — 0 · ✅ 3 |
| **Unique bugs caught (strict · strict+bug_crash)** | **2/4** · 2/4 | **2/4** · 2/4 | **2/4** · 3/4 |
| Generated tests that catch (strict · strict+bug_crash) | 2 · 2 | 8 · 8 | 4 · 7 |

### Rust (beta) — 3 cases, hard 180 s cap per arm, equal 6-call allowance for Blitz and matched

| Case | One-shot (1 call): strict · +bug_crash | Matched (6 calls): strict · +bug_crash | Blitz (6 calls): strict · +bug_crash |
|---|---|---|---|
| `rs-semver-d92a4d8` | — 0 · — 0 · 17.8 s, 1/1 calls, 16,483 tok | ✅ 1 · ✅ 1 · 50.2 s, 6/6 calls, 108,902 tok | — 0 · — 0 · 82.0 s, 2/6 calls, 20,046 tok |
| `rs-useg-afe6c8e6` | ✅ 1 · ✅ 1 · 18.9 s, 1/1 calls, 20,073 tok | — 0 · — 0 · 42.1 s, 6/6 calls, 138,085 tok | — 0 · — 0 · 148.4 s, 6/6 calls, 61,406 tok |
| `rs-useg-68c127e5` | — 0 · ✅ 1 · 11.2 s, 1/1 calls, 7,599 tok | — 0 · ✅ 6 · 29.8 s, 6/6 calls, 51,977 tok | — 0 · — 0 · 111.1 s, 6/6 calls, 75,380 tok |
| **Unique bugs caught (strict · strict+bug_crash)** | **1/3** · 2/3 | **1/3** · 2/3 | **0/3** · 0/3 |
| Generated tests that catch (strict · strict+bug_crash) | 1 · 2 | 1 · 7 | 0 · 0 |


---

# Before audit (kept as published)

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
- **Per-case evidence:** [benchmarks/regressions_evidence.md](../benchmarks/regressions_evidence.md)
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
- **Raw data and method:** [benchmarks/regressions_results.json](../benchmarks/regressions_results.json)
  (per-case results, the exact generated tests and their buggy/fixed output) ·
  [benchmarks/regressions.json](../benchmarks/regressions.json) (frozen case list, pinned SHAs) ·
  [benchmarks/regressions.md](../benchmarks/regressions.md) (tables and targets) ·
  [benchmarks/regressions.py](../benchmarks/regressions.py) and
  [benchmarks/README.md](../benchmarks/README.md) (methodology and commands).

These are historical regression catches (generated tests checked against real bug-fix commits),
separate from the mutation-score benchmarks further down.

## Cross-language benchmark: Python, TypeScript, Rust

Real historical correctness fixes, pinned to the buggy commit (the parent of the fix) and the
fixed commit. Each arm gets the same inputs: the changed source files after the fix, the existing
tests (fixed tests minus the upstream regression test) and nothing else — the fix diff, the commit
message and the upstream regression test stay out of every prompt; the buggy checkout is used
only for scoring. **A catch** = the exact generated test fails with an assertion on the buggy
commit and passes on the fixed commit; build, setup, import, collection and timeout failures are
errors, never catches.

**Python, 10 cases** (frozen list [benchmarks/regressions.json](../benchmarks/regressions.json),
preserved unchanged; raw [benchmarks/regressions_results.json](../benchmarks/regressions_results.json),
per-case [evidence](../benchmarks/regressions_evidence.md)):

| Arm | Unique bugs caught | Distinct catching tests | End-to-end p50 |
|---|---|---|---|
| Existing tests | 0/10 | 0 | 1.8 s |
| One-shot Nexus Auto (1 call) | 8/10 | 8 | 18.0 s |
| **Blitz** | **10/10** | **26** | 72.1 s |

**TypeScript and Rust, plus one Python smoke case** (frozen manifest
[benchmarks/smoke3_cases.json](../benchmarks/smoke3_cases.json); raw
[benchmarks/smoke3_results.json](../benchmarks/smoke3_results.json) with exact generated tests, model
ids, calls, tokens, timings; 180 s cap per case and arm; `matched` = the same call count as Blitz
used on that case, min(6, Blitz calls), single-call comparison labelled separately):

| Language | Case (buggy → fixed) | Existing | One-shot (1 call) | Matched-call budget | Blitz (calls · elapsed) |
|---|---|---|---|---|---|
| Python | more-itertools `a6df84dc` → `4348a0ec` | miss | error (timeout, 180.6 s) | miss (4 calls) | miss, incomplete (4 calls · 184.8 s) |
| TypeScript | ufo `5fb179d5` → `eb29945` | miss | **catch** (5.5 s) | **catch** (6 calls) | **catch**, 1/3 tests verified (10 · 56.5 s) |
| TypeScript | ufo `a7b94e69` → `5cd9e67` | miss | **catch** (7.8 s) | **catch** (4 calls) | miss, 1 test verified (4 · 34.1 s) |
| TypeScript | ufo `e383832e` → `4d024df` | miss | miss (39.0 s) | miss (6 calls) | **catch**, 3/4 tests verified (13 · 82.5 s) |
| TypeScript | ufo `4d024df0` → `7959de5` | miss | miss (33.2 s) | miss (6 calls) | **catch**, 3/3 tests verified (10 · 74.7 s) |
| Rust | semver `cc2cfed6` → `d92a4d8` | miss | miss (39.3 s) | miss (2 calls) | miss, incomplete (2 calls · 183.6 s) |
| Rust | unicode-segmentation `575c19ce` → `afe6c8e6` | miss | error (compile, 9.2 s) | miss (1 call) | miss, incomplete (0 calls · 183.5 s) |
| Rust | unicode-segmentation `091fb72c` → `68c127e5` | miss | **catch** (12.2 s) | **catch** (6 calls) | miss, incomplete, 2 tests verified (7 · 192.4 s) |

Totals over the 8 cases: existing 0/8 · one-shot 3/8 (3 catches, 8 calls, 92,983 tokens, 2
errors) · matched-call budget 3/8 (10 catches, 35 calls, 552,637 tokens, 0 errors) · Blitz 3/8 (7
catches, 50 calls, 272,216 tokens, 4 incomplete runs, 0 errors). By language: **TypeScript** —
one-shot 2/4, matched 2/4, Blitz 3/4; **Rust** — one-shot 1/3, matched 1/3, Blitz 0/3 in the first run (all three
runs hit the 180 s cap before verifying a catching test); after the timeout fixes, the rerun below
gives Blitz 1/3 with 2 catching tests; the single Python smoke case was missed by both arms (one-shot timed out). The 10-case
Python benchmark above is where Blitz's Python result comes from. Nothing was cherry-picked: the
cases were frozen in the manifest before any arm ran.

**Rust rerun after the timeout fixes** ([benchmarks/rust_timeout_rerun.json](../benchmarks/rust_timeout_rerun.json), same frozen cases, commits, model, prompts, 180 s cap and catch rule; original run kept above and in [smoke3_results.json](../benchmarks/smoke3_results.json)):

| Rust case | Arm | Before (published run) | After (rerun) |
|---|---|---|---|
| rs-semver-d92a4d8 | existing / one-shot / matched | miss / miss / miss | miss (27.1 s) / miss (1 call, 21,167 tok, 35.8 s) / miss (2 calls, 50,405 tok, 42.9 s) |
| | Blitz | miss, **incomplete**, 0 verified (2 calls, 183.6 s) | miss, completed, 0 verified: the existing tests catch every mutant (2 calls, 18,427 tok, run 101.0 s, e2e 102.0 s) |
| rs-useg-afe6c8e6 | existing / one-shot / matched | miss / error (compile) / miss | miss (239.1 s) / error (compile, 1 call, 17,356 tok, 10.6 s) / miss (6 calls, 134,068 tok, 25.6 s) |
| | Blitz | miss, **incomplete**, 0 verified, **0 calls** (183.5 s) | miss, incomplete, 0 verified (8 calls, 115,430 tok, run 191.9 s, e2e 193.8 s) |
| rs-useg-68c127e5 | existing / one-shot / matched | miss / **catch** / **catch** (6 calls) | miss (243.0 s) / **catch** (1 call, 7,425 tok, 10.2 s) / miss (6 calls, 50,269 tok, 11.3 s) |
| | Blitz | miss, **incomplete**, 2 verified tests, none catching (7 calls, 192.4 s) | **catch**, **2 catching tests** of 6 verified (20 calls, 171,436 tok, first verified test 8.7 s, run 181.2 s, e2e 218.8 s, incomplete) |
| **Totals (3 cases)** | one-shot / matched / Blitz | 1/3 / 1/3 / **0/3** (3 incomplete, 0 catches) | 1/3 (3 calls, 45,948 tok, 1 error) / 0/3 (14 calls, 234,742 tok) / **1/3, 2 catches** (30 calls, 305,293 tok, 2 incomplete, 1 completed, 0 errors) |

What changed (measured): on unicode-segmentation a `cargo test` spent 13.2 s of its 15.3 s in doc-tests (now `cargo test --lib --tests`: 0.95 s warm, 31.7 s cold vs 53 s); file baselines are estimated from the baseline in fast mode; the Rust smart-mutant call is capped at 20 s in fast mode (was 60 s); judging is capped at ~55% of the budget (25% floor) and the mutant count at 10 per file, so the swarm always starts; candidate verification and evaluation timeouts are capped by the remaining deadline, zero-test runs are classified `zero_tests` and rejected, and timeouts carry their stage. Worker target copies were measured at 1.0 s (APFS copy-on-write) and are not a bottleneck here. Same setup for every arm: each case gets fresh git worktrees, the shared Cargo registry, and a warm target dir reused by the arms that run later in the same case; `BLITZ_CARGO_JOBS=2` bounded Cargo concurrency for the rerun. A matched call count is not a matched token count: on rs-useg-68c127e5 the matched arm used 6 calls and 50,269 tokens, Blitz 20 calls and 171,436 tokens.

**Rust capped rerun replay (Dec 18):** `.venv/bin/python benchmarks/replay_case.py --lang rust --results benchmarks/rust_capped_matched_rerun.json`
— 24 saved tests replayed, 2 PASS (strict: rs-useg-afe6c8e6 one-shot, rs-semver-d92a4d8 matched4, both
`assertion \`left == right\` failed` on buggy and `1 passed` on fixed), 7 BUG_CRASH (rs-useg-68c127e5,
subtract-overflow panic in `src/sentence.rs:380`), 6 ERROR (compile), 9 MISS, 0 mismatches with the
recorded verdicts. Output: [benchmarks/replay_output_rust_capped.txt](../benchmarks/replay_output_rust_capped.txt). All replays after the audit (Python 2/2 PASS; TypeScript 14/37 saved tests PASS, 0 mismatches; Rust first run: no strict catch, replay status incomplete): [benchmarks/replay_output_audited.txt](../benchmarks/replay_output_audited.txt).
Each arm had one hard 180 s deadline from arm start through scoring on both commits (separate
process, killed on overrun; none overran); the shared checkout + warm `cargo test --no-run` build of
both commits was done once per case before the arms and is reported separately (0.6–1.1 s checkout,
6.4–105.0 s build). Call allowance frozen before the run: existing 0, one-shot 1, matched 6, Blitz 6,
enforced at dispatch (retries count) with an atomic ledger; Blitz used 2, 6 and 6 calls (equal call
allowance, not equal spend: on rs-semver-d92a4d8 the existing tests caught every planted mutant, so
Blitz only spent its 2 smart-mutant calls).

**No-key replay (zero model calls, one command per language):**

```bash
.venv/bin/python benchmarks/replay_case.py --lang python      # 2/2 PASS  (the two Python bugs one-shot missed)
.venv/bin/python benchmarks/replay_case.py --lang typescript  # 9/15 saved tests PASS, 4/4 cases with a catch
.venv/bin/python benchmarks/replay_case.py --lang rust        # 1/7 saved tests PASS (the one-shot catch; Blitz has no Rust catch)
```

Each replayed test prints its buggy outcome and fixed outcome, is compared with the recorded
result, and the command exits nonzero if any differs (or if the language has no qualifying
catch). The actual output of all three runs is saved in
[benchmarks/replay_output.txt](../benchmarks/replay_output.txt); every published replay was run.
Requirements: `git` and network on the first run (the repos are cloned into
`benchmarks/.work/regressions/`), Node.js + a one-time `npm`/`pnpm` install of ufo's Vitest
dependencies, `cargo` for Rust, pytest for Python (in `.venv`).

**PR evidence (real run on PR #1, run 50189075195):** the Blitz check reported **Score 0% → 100%**
on 9 mutants in the changed lines, **10 verified tests**, **first verified test at 1.6 s**
(complete run 59.4 s), updated the sticky comment in place and uploaded the `blitz-report`
artifact (3,365 bytes). The follow-up PR step is blocked by a repository setting
(`can_approve_pull_request_reviews: false`: GitHub refuses to let Actions open PRs) and is marked
**unverified**; the action now opens the follow-up as a **draft** PR once that setting is enabled
(see [docs/pr-bot.md](pr-bot.md)).

**Where Blitz runs:** the hosted browser demo (https://blitz-tests.pages.dev/live.html) runs
**Python only** (Pyodide in the browser). TypeScript and Rust are **CLI / local-app** features:
`blitz run` / `blitz fix` / `blitz check` and the local `/app` workspace run Python, TypeScript
and Rust; the hosted TypeScript / Rust buttons show the hosting blocker (Workers cannot start
Node.js or Cargo). Demo script and URLs: [docs/DEMO_RUNBOOK.md](DEMO_RUNBOOK.md).

## The hero flow: Check → Fix → proven tests

1. **Check.** Blitz plants small bugs in your code, one change each (mutation testing), runs
   your tests against every one, and shows which bugs get past them. AST rules plant bugs like
   `>=` → `>`, and Fireworks Nexus Auto proposes realistic ones.
2. **Fix.** For each missed bug, several AI agents write a candidate test in parallel.
3. **Proven tests.** Blitz keeps a test only if it **passes on your code and fails on the bug**.
   Each kept test comes with the concrete input that proves it (`can_vote(18) → original True,
   bug False`). The score is re-measured with the new tests.

![Blitz after a fix run: score, swarm, verified tests](app-after-swarm.png)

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
script (*human baseline: not yet measured*) are in [docs/hero-run.md](hero-run.md).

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
- Details, raw usage output and the comparison: [docs/nexus.md](nexus.md),
  [docs/nexus-usage.txt](nexus-usage.txt), [docs/nexus-compare.json](nexus-compare.json).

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
project's code and fails on its bug. Full table and JSON: [benchmarks/results.md](../benchmarks/results.md). Exact commands and what is
deterministic: [benchmarks/README.md](../benchmarks/README.md).

