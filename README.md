<p><img src="brand/logo.svg" alt="Blitz" height="56"></p>

# Blitz

[![CI](https://github.com/hoymick/blitz/actions/workflows/ci.yml/badge.svg)](https://github.com/hoymick/blitz/actions/workflows/ci.yml)
[![Blitz score](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/hoymick/blitz/main/blitz-badge.json)](docs/badge.md)

**The referee for AI coding agents.** Your AI agent's PR is green. Blitz finds the behaviour its
tests missed and hands you a regression test you can merge, proven to fail on the bug. It plants
small bugs in the change, shows which ones the tests miss, then writes the missing tests and proves
each one (it fails on the bug and passes on the code).

`Indie track · Nexus Auto (Open + closed)` · **Python · TypeScript · Rust (beta)** · MIT

**Watch Blitz run for real on the live site (74 s, [full video with captions](docs/blitz-demo.mp4)):**

[![Blitz referees an AI agent pull request: 2 holes found, 2 proven tests added](docs/blitz-demo-preview.gif)](docs/blitz-demo.mp4)

Then the three fastest ways in: [agent-PR live demo](https://blitz-tests.pages.dev/live.html?example=agent-pr) ·
[real-bug demo](https://blitz-tests.pages.dev/live.html?example=realbug) ·
[recorded Claude Code run](examples/agent-demo/RUN.md)

**See it stop a real coding agent (70 s):** [recorded Claude Code run](examples/agent-demo/RUN.md)

## For judges

Fireworks Indie criteria → where the evidence is:

| Criterion | Evidence |
|---|---|
| **User value (40%)** | [The problem](#the-problem) · [Why Blitz](#why-blitz): held-out results on 19 unseen real bugs, strict and audited · [docs/results.md](docs/results.md) |
| **Technical execution (30%)** | [How it works](docs/how-it-works.md) · the strict verifier (a test is kept only if it passes on your code and fails by assertion on a planted bug) · [CI](.github/workflows/ci.yml) (unit tests + a Chrome browser smoke test that asserts every page's verdicts) · [audit](benchmarks/audit_catches.py) + [no-key replay](benchmarks/replay_case.py) |
| **Presentation and demo (25%)** | the 74 s demo above ([full video](docs/blitz-demo.mp4)) · [live agent-PR demo](https://blitz-tests.pages.dev/live.html?example=agent-pr) · [real-bug page](https://blitz-tests.pages.dev/live.html?example=realbug) with the recorded full pytest run first |
| **Documentation (5%)** | [Quickstart](#quickstart) · [docs/agents.md](docs/agents.md) · [docs/results.md](docs/results.md) |

## The problem

An AI agent opens a PR: free shipping for members and for orders from $50, plus a SAVE10 promo
($10 off orders of at least $30). It adds five tests. They pass. The agent writes "All tests pass
✅ ready to merge". The tests check an $80 order, a $20 order and a $100 promo order — never the
exact boundary. A one-character bug (`>=` → `>`) survives them all, and a customer with a $30 cart
who types SAVE10 gets charged $30 instead of $20. This is our bundled [agent-PR example](https://blitz-tests.pages.dev/live.html?example=agent-pr)
(a synthetic PR written in an agent's style): its own tests pass on every planted bug, and Blitz
reports "2 holes found · 2 proven tests added".

- [Stack Overflow Developer Survey 2025](https://survey.stackoverflow.co/2025/ai): 66% of
  developers name "AI solutions that are almost right, but not quite" as their top frustration with
  AI tools, and 45% say debugging AI-generated code takes more time.
- [METR, July 2025](https://metr.org/blog/2025-07-10-early-2025-ai-experienced-os-dev-study/):
  in a randomized study of 16 experienced open-source developers on 246 real issues, those allowed
  to use AI tools took 19% longer.
- [GitClear's 2025 code-quality report](https://www.gitclear.com/ai_assistant_code_quality_2025_research)
  (211 million changed lines, 2020–2024): copy/pasted code rose from 8.3% to 12.3% of changed
  lines, and refactoring fell from 25% of changed lines in 2021 to under 10% in 2024.

Green tests are a claim, not evidence. Blitz checks the claim.

## Who it's for and what it saves

**The user:** a developer on a small team who lets an AI coding agent (Claude Code, Cursor, Codex)
write features and merges several AI-written PRs a week. The agent's tests pass; nobody knows what
they actually check.

**The workflow:** the agent opens the PR → the Blitz PR bot posts one comment with the score for
the changed lines, the missed behaviours, and a verified test for each → you merge. The real bot
comment on this repo's own PR #1:
[github.com/hoymick/blitz/pull/1#issuecomment-7740245170](https://github.com/hoymick/blitz/pull/1#issuecomment-7740245170)
— setup is one GitHub Action ([docs/pr-bot.md](docs/pr-bot.md)).

**What it costs and how long it takes** — only numbers measured in this repo:

| | Measured | Where |
|---|---|---|
| AI cost per PR check | **~$0.04** ($0.41 across 10 unseen-bug cases, 396k tokens; estimate from published Fireworks Nexus rates) | [held-out round 3, corrected](benchmarks/heldout3_corrected_results.json) |
| First verified test | median **4.5 s** over 10 real-repo bugs · median 22.1 s on round 3's 10 unseen bugs | [regressions_results.json](benchmarks/regressions_results.json) · [heldout3_corrected_results.json](benchmarks/heldout3_corrected_results.json) |
| Full PR check | median **71 s** over the same 10 real-repo bugs · **59.4 s** on this repo's PR #1 | same · [docs/pr-bot.md](docs/pr-bot.md) |
| Delivers a proven test | **7/10** unseen cases (a test that runs, passes on the fixed code and fails by assertion on the bug) | [docs/results.md](docs/results.md) |

*Assumption: your PR and test suite look like our benchmark cases — small real logic changes in
Python/TypeScript libraries with existing test suites.* The agent-side Stop hook (before any AI
step) uses plain AST mutants and makes no AI calls, so that check is free.

### Adoption questions

| Question | Answer |
|---|---|
| Do I need an API key? | No, for plain mutation testing (score + the bugs your tests miss). The key is only used for the AI steps: smart mutants and writing tests ([docs/agents.md](docs/agents.md#install)). |
| Does it scan my whole repo on every PR? | No. `blitz run . --diff origin/main`, the PR bot and the Claude Code Stop hook mutate only the changed lines ([docs/pr-bot.md](docs/pr-bot.md), [docs/cli.md](docs/cli.md)). |
| Can my code or tests read my secrets? | No. Every user-code subprocess gets a whitelisted environment (`runner.safe_env`): no API keys, no `GITHUB_TOKEN`. It is not a sandbox by default; add `--sandbox docker` for a throwaway container ([docs/limitations.md](docs/limitations.md), [docs/sandbox.md](docs/sandbox.md)). |
| How do I install it? | PR bot: one workflow file with `uses: hoymick/blitz@main` ([docs/pr-bot.md](docs/pr-bot.md)). Coding agent: `blitz agents install claude --hook` (or `codex`, `opencode`, `cursor`); it shows the diff and asks first ([docs/agents.md](docs/agents.md)). |

### What developers asked

Paraphrased from public questions after launch (no names).

- **Does it run per edit or per PR?** Both. The Claude Code Stop hook runs each time the agent
  is about to finish: it mutates only the lines changed vs `HEAD`, makes no AI calls, and blocks
  the stop once if the tests miss bugs ([docs/agents.md](docs/agents.md#claude-code-stop-hook-and-blitz)).
  The PR bot runs on every push to a PR and updates one sticky comment ([docs/pr-bot.md](docs/pr-bot.md)).
- **How fast is it per PR?** On this repo's PR #1: first verified test at 1.6 s, complete run
  59.4 s. Over 10 real historical bug-fix commits: median 71 s per run. The PR bot's default
  end-to-end budget is 120 s; when it runs out, the run reports `incomplete` and keeps every test
  already verified ([docs/pr-bot.md](docs/pr-bot.md), [benchmarks/regressions.md](benchmarks/regressions.md)).
- **What about equivalent mutants (changes that can't change behaviour)?** In the deeper scan,
  each missed mutant with no verified test gets an equivalence check: the AI's verdict plus a
  probe call run on the original and the mutant. If the probe shows a difference, it is "uncovered"
  (needs a test); if not and the AI says equivalent, it is "likely equivalent" and left out of the
  **adjusted** score, shown next to the raw score (e.g. "90% · adjusted 100% (1 likely
  equivalent)"). The fast PR path skips this check.
- **Isn't this AI writing tests for AI code?** Only tests that are run and proven are kept: each
  must pass on your code and fail, by assertion, on the planted bug it targets; tests that inspect
  source or bytecode or monkeypatch the code under test are rejected. A proven test pins the code's
  current behaviour, so you still review that the behaviour is the one you want — Blitz shows you
  exactly which input it checks.

## Judge in 2 minutes

1. **Referee an agent's pull request, live, no key:**
   [live.html?example=agent-pr](https://blitz-tests.pages.dev/live.html?example=agent-pr) — a
   synthetic PR written in an AI agent's style (its own 5 tests, "All tests pass ✅ ready to merge").
   Blitz runs on page load: the planted bugs the agent's tests miss (precomputed, deterministic, then
   re-checked live), the swarm writing tests (free demo key; recorded replies when it is busy,
   labelled), and the verdict, e.g. "Agent's tests: 2 holes found · 2 proven tests added".
2. **A real bug the project's tests missed:**
   [live.html?example=realbug](https://blitz-tests.pages.dev/live.html?example=realbug) — boltons
   `76e92098de`: every plain-AI baseline missed it in every run, Blitz caught it; its saved test fails
   on the buggy commit and passes on the fixed one, right in your browser (also
   [TypeScript](https://blitz-tests.pages.dev/live.html?example=realbug-ts) and
   [Rust, recorded](https://blitz-tests.pages.dev/live.html?example=realbug-rs)).
3. **How agents use it:** as an **MCP tool** (the agent checks itself: `blitz_check`, `blitz_fix`),
   a **Claude Code Stop hook** (no AI calls; stops the agent once if its tests miss bugs), and a
   **PR bot** (GitHub Action comments the missed bugs + verified tests) — [docs/agents.md](docs/agents.md),
   [docs/pr-bot.md](docs/pr-bot.md).
4. **Replay real bugs with no key, one command:** `.venv/bin/python benchmarks/replay_case.py --lang python`
   (zero model calls; `--lang typescript`, `--lang rust --results benchmarks/rust_after_fix.json --cases benchmarks/rust_fix_cases.json` too).

## Why Blitz

**Measured on 19 unseen real bugs** across two held-out sets, each frozen and committed before
anything ran on it (set 1: real bug-fix commits in 5 Python, 2 TypeScript and 2 Rust projects;
round 3, Dec 20: 10 more in 7 Python and 3 TypeScript projects Blitz had never been run on;
180 s per run). A bug counts as caught only if the generated test fails *with an assertion* on the
buggy commit and passes on the fixed one:

Two runs on the same 9 bugs, side by side (est. AI cost for all 9 in brackets):

| | Run 1 (Dec 18): call budget | Run 2 (Dec 18): enforced equal token budget |
|---|---|---|
| **Blitz** | **4/9** ($0.23; up to 6 calls per bug) | **2/9** ($0.23, 343k tokens) |
| Plain AI, one call per bug | 3/9 ($0.21) | not run |
| Plain AI, same 6 calls per bug as Blitz | **6/9** (~$2) | not run |
| Plain AI, same tokens | 5/9 ($0.39; Blitz's tokens per bug, may overshoot by one call) | 1/9 ($0.55, 688k tokens; the same 100k per bug as Blitz, enforced) |
| Your existing tests | 0/9 | 0/9 (deterministic) |

Plainly: Blitz caught 4/9 in one run and 2/9 in the other, so the run-to-run spread is as large as
the gaps between arms; run 2 also capped every reply at 4,096 tokens, which cut off long answers
(details in [docs/results.md](docs/results.md)). Blitz beats a single plain AI call for about the
same money, and used half the tokens of plain AI in run 2. Plain AI given the same 6 calls catches
more (6/9, at 8–9× the cost). Blitz's edge is that every test it hands you is already proven: it
passes on your code and fails on a planted bug, by assertion. Per-case results, the misses and
why, earlier runs and every replay: [docs/results.md](docs/results.md).
Which benchmark file is which, and why several exist: [Why there are several benchmark files](docs/results.md#why-there-are-several-benchmark-files).

**Held-out round 3 (Dec 20): 10 new unseen bugs** (7 Python, 3 TypeScript, in repos Blitz had
never been run on; frozen and committed before the run). Audited strict numbers: **Blitz 4/10,
plain AI at the same enforced 100k-token budget 2/10, plain AI one call 2/10.** Blitz used 396k
tokens (est. $0.41) vs plain AI's 846k (est. $1.19) and produced a proven test in 7/10 cases vs
5/10. Wins: `py-rich-1c5e03eb`, `py-pygments-64226095`, `ts-pathe-b52fcacc`, `ts-citty-e6fa9ac7`
— every other arm missed all four. Losses: plain AI (same budget and one call) caught
`py-freezegun-10c93f2d` and `ts-unstorage-a69b4d39`, which Blitz missed; on `ts-unstorage` Blitz
stopped before any call (its baseline failed on a TypeScript type error in an unrelated driver,
0 calls, counted as a miss). One recorded Blitz catch (`py-arrow-5f9dfbef`) was re-classified by
the audit as a bug_crash, not an assertion, and is not counted. The original round-3 same-budget
comparison (plain AI 0/10) was withdrawn — a harness bug cut off 77 of 99 baseline replies — and
this is the fixed-harness rerun on the same frozen 10 cases: audit 22 of 23 recorded catches
confirmed, no-key replay 22/77 PASS, 0 mismatches. **Combined across all held-out rounds, valid
comparisons only: Blitz 10/28 case-runs** (4/9 + 2/9 + 4/10), plain AI one call 5/19, plain AI
six calls 6/9, plain AI same budget 3/19 (rounds 2 + 3: Blitz 6/19 vs 3/19). Details:
[docs/results.md](docs/results.md).

**Real-world check — Blitz on 10 recently merged open-source PRs** (frozen list, the PR bot's
default command): first run 5/10 ran; after the setup fixes (git-based version metadata,
baseline-failing tests quarantined instead of aborting) 9/10 ran — click still correctly reports
nothing to mutate. Of the 5 that ran the first time, 4 had at least one mutant the tests missed
and 1 was clean; the rerun of the other 5 found missed mutants with verified tests on toolz
(86% → 100%), one missed with no test delivered on humanize, nothing on ohash, and an incomplete
run on rou3 (suite too slow for the 120 s budget); weak outcomes published too:
[docs/real-prs.md](docs/real-prs.md).

**Across Python, TypeScript and Rust** (bugs caught, strict):

| Language · run | Blitz | Plain AI, 1 call | Plain AI, 6 calls | Plain AI, same tokens | Blitz wins–losses vs 6 calls |
|---|---|---|---|---|---|
| Python · held-out run 1 (call budget) | 3/5 | 2/5 | 3/5 | 3/5 | 0–0 |
| Python · held-out run 2 (100k tokens enforced) | 1/5 | — | — | 0/5 | — |
| Python · 10 historical regressions | **4/10** | 2/10 | 2/10 | 1/9 (1 usage-cap INVALID) | 4–2 |
| TypeScript · held-out run 1 | 1/2 | 0/2 | **2/2** | 1/2 | 0–1 |
| TypeScript · held-out run 2 (100k tokens enforced) | 1/2 | — | — | 0/2 | — |
| TypeScript · 4 ufo smoke cases | 2/4 | 2/4 | 2/4 | not run | 1–1 |
| Rust · held-out run 1 | 0/2 | 1/2 | 1/2 | 1/2 | 0–1 |
| Rust · held-out run 2 (100k tokens enforced) | 0/2 | — | — | 1/2 | — |
| Rust · 5 cases **before** the Dec 19 fixes | 0/5 | 1/5 | 2/5 | — | 0–2 |
| Rust · same 5 cases **after** the fixes (rerun) | **3/5** | 0/5 | 1/5 | not run | 3–1 |
| Rust · held-out, after the Dec 19 fixes (unseen cases) | 1/2 | 0/2 | 1/2 | not run | 1–1 |
| Python · held-out round 3 (100k tokens enforced, corrected harness) | 2/7 | 1/7 | — | 1/7 | — |
| TypeScript · held-out round 3 (100k tokens enforced, corrected harness) | 2/3 | 1/3 | — | 1/3 | — |

Strict, audited catches (assertion failure on the buggy commit, pass on the fixed one; replayed
with no key). Every case an arm ran is in its denominator: timeouts, API errors and "no valid
test" count as misses; only arms refused by the Fireworks usage cap are left out (listed).
Budgets are enforced by the harness (a call ledger: 6 calls per case for Blitz and the matched
baseline; in run 2 a token ledger: 100k per case for both arms). "—" = that arm was not part of
that run. Per-case tables, every win and loss by name: [benchmarks/comparison.md](benchmarks/comparison.md)
(generated by `benchmarks/comparison.py`). The Rust "after" row was measured on the same 5 cases
used to diagnose the fixes ([docs/rust.md](docs/rust.md)), so it is not an unseen-data result.
The Rust held-out rerun row uses the 2 Rust cases frozen on Dec 18, rerun with the current code;
they were among the 5 cases diagnosed on Dec 19, so the fixes were informed by them (details in
[docs/results.md](docs/results.md)). Round 3's rows are the corrected rerun (fixed harness, same frozen 10 cases): the original run's
same-budget column (plain AI 0/10) is **withdrawn** — its plain baseline was handicapped by the
frozen 4,096-token reply cap (77 of 99 replies came back blank), a harness bug fixed on Dec 20.
With the same 16,384 reply cap for both arms, plain's empty replies fell to 12 of 62 calls.

- **Tests are verified both ways:** every test Blitz keeps passes on your real code and fails on the
  planted bug it targets. Nothing else is kept.
- **The cheapest AI arm per bug caught, with parallel fan-out on Fireworks Nexus:** several agents
  write candidates at once through Nexus Auto and the simplest verified one wins. What the data
  supports is cost per bug caught and wall-clock fan-out (table below) — not that the swarm catches
  more bugs.
- **Python, TypeScript and Rust (beta)**, in the CLI and the local app; the hosted browser demo
  runs Python and TypeScript, and shows a recorded cargo run for Rust. Rust is still beta: after
  the Dec 19 fixes Blitz caught 3/5 real Rust bugs (was 0/5), measured on the same 5 cases used to
  diagnose the fixes ([docs/rust.md](docs/rust.md)).
- **Where you work:** GitHub Action (PR comment + verified tests), MCP server for coding agents,
  VS Code extension.

## Fireworks Nexus: what the data supports

| Measured | Blitz | One plain call | Plain, same tokens | Plain, same 6 calls | Source |
|---|---|---|---|---|---|
| Cost per bug caught (strict), held-out 9 | **$0.057** (4 bugs, $0.23) | $0.070 (3, $0.21) | $0.079 (5, $0.39) | $0.30–0.36 (6, $1.77–2.14) | [after_tables.md](benchmarks/after_tables.md) |
| Cost per bug caught (strict), Python 10 | **$0.074** (4, $0.29) | $0.144 (2, $0.29) | $0.42 (1 of 9 valid, $0.42) | $0.77–1.28 (2, $1.55–2.56) | [after_tables.md](benchmarks/after_tables.md) |

- **Wall-clock fan-out:** 12 calls finished in 7.9 s wall-clock vs 41.6 s summed call time
  ([nexus-telemetry.json](docs/nexus-telemetry.json)); on the Password checker the swarm fixed 8 bugs
  in 12.8 s vs 38.7 s one agent at a time — using 3× the calls (24 vs 8)
  ([nexus-compare.json](docs/nexus-compare.json)). The `firerouter` route took 17.6 s for the same job.
- **What it does not show:** the swarm does not catch more. In the same comparison a single agent,
  one call at a time, verified the same 8/8 and 2/2 bugs, with a *faster* first verified test
  (3.2 s vs 7.1 s; 10.3 s vs 11.2 s), and on the 2-bug job it also finished sooner (41.7 s vs
  48.4 s). And plain AI given a matched budget caught more real bugs on the held-out set (above).
- **Equal-token comparison (enforced 100k tokens per case, overshoot 0; protocol frozen first in
  [budget_protocol.json](benchmarks/budget_protocol.json)), held-out 9:**
  At the same enforced token budget on 9 frozen unseen bugs, Blitz produced **a proven test in 5/9
  cases vs 2/9 for plain AI** (catches 2 vs 1, within noise), **using half the tokens** (343k vs 688k).
  ("Proven test" here = a test that runs and passes on the fixed commit; Blitz's were also verified
  to fail on a planted bug. A catch additionally needs it to fail, by assertion, on the real bug.)

  | Arm | Bugs caught (strict) | Cases with a valid test | First valid test (median) | Calls | Tokens | Est. cost |
  |---|---|---|---|---|---|---|
  | Blitz | **2 / 9** | 5 / 9 | 44.4 s | 31 | 343k | $0.23 |
  | Plain AI, same enforced budget | 1 / 9 | 2 / 9 | 31.1 s | 71 | 688k | $0.55 |
  | Plain AI, 6 calls (earlier run, no token cap) | **6 / 9** | — | — | 6 per case | — | $1.77–2.14 total |

- **Held-out round 3, corrected rerun (Dec 20, 10 new unseen bugs, fixed harness):** at the
  same enforced 100k-token budget, **Blitz 4/10 vs plain AI 2/10** (396k vs 846k tokens, est.
  $0.41 vs $1.19; a proven test in 7/10 cases vs 5/10); plain AI with 1 call 2/10 (it caught
  `py-freezegun-10c93f2d` and `ts-unstorage-a69b4d39`, both Blitz misses). Across rounds 2 + 3
  (19 unseen bugs at the enforced equal budget): Blitz caught **6 vs plain AI 3**, produced a
  proven test in 12/19 cases vs 7/19, using 739k tokens vs 1.53M. The original round-3 run's
  same-budget comparison (plain AI 0/10) is withdrawn — the reply-cap harness bug — and this is
  the fixed rerun on the same frozen 10 cases. Per-case results:
  [docs/results.md](docs/results.md).

  **Losses, published:** plain AI caught a Rust bug Blitz missed (`rs-unicode-048d51fe`, 4 tests,
  first in 9.1 s), and its one catch came sooner than either of Blitz's. The earlier six-call
  plain-AI baseline caught 6/9, more than either budget arm. The frozen 4,096-token cap per reply
  cut off every plain Python reply (the more-itertools prompts are ~48k tokens, so one call fit),
  so the Python half mostly measures that cap. Audit 6/6 catches confirmed, no-key replay 0
  mismatches. Raw run log, audit and replay: [benchmarks/budget_heldout_run.log](benchmarks/budget_heldout_run.log),
  [budget_heldout_audit.log](benchmarks/budget_heldout_audit.log), [budget_heldout_replay.log](benchmarks/budget_heldout_replay.log);
  full table in [docs/results.md](docs/results.md).

## Try it free — no key needed

- **Hosted browser demo:** [live.html](https://blitz-tests.pages.dev/live.html?example=vote) — Python
  runs in your browser (Pyodide). The check needs no key. AI test writing: **free demo key** for the
  bundled examples (capped; the page shows a badge "Free demo AI: on (N left today)" or says it is
  off), your own key for custom code.
- **Real bugs, checked in your browser (no key, no AI call):** Blitz's saved tests for two real
  open-source regressions that every plain-AI baseline missed, run live on the buggy and fixed
  commits, with a clean control on the fixed commit:
  [boltons (Python)](https://blitz-tests.pages.dev/live.html?example=realbug) — fast check +
  full pytest; [ufo (TypeScript)](https://blitz-tests.pages.dev/live.html?example=realbug-ts) — the
  TypeScript compiler + a minimal Vitest shim (the token-matched arm was not run for that case).
- **Recorded runs:** [demo.html](https://blitz-tests.pages.dev/demo.html?example=password&race=1)
  (swarm + parallel vs one at a time).
- **CLI:** `blitz run path/to/project` — Python (pytest), TypeScript (Vitest/Jest), Rust (beta,
  cargo test). TypeScript and Rust are CLI / local-app features; the hosted demo cannot run Node.js or
  Cargo (Cloudflare Workers), and says so on screen.

## Speed, with its boundaries

| What | Time | Measured in |
|---|---|---|
| First verified test, median over 10 real bugs | **4.5 s** | [benchmarks/regressions_results.json](benchmarks/regressions_results.json) (`median_first_catch_s`) |
| Full run on the Password checker example (check 10.3 s + fix 25.1 s) | **35.5 s** | [site/replays/password.json](site/replays/password.json) |
| Real-repo PR check, median over the same 10 bugs (Blitz run; end-to-end 72.1 s) | **71.0 s** | [benchmarks/regressions_results.json](benchmarks/regressions_results.json) (`run_p50_s`, `e2e_p50_s`) |
| Real PR on GitHub (PR #1): first verified test / complete run | **1.6 s / 59.4 s** | [docs/pr-bot.md](docs/pr-bot.md) |
| TypeScript cases: first verified test / full run | **3.8–9.7 s / 32.7–70.9 s** | [benchmarks/smoke3_results.json](benchmarks/smoke3_results.json) |

"First verified test" is when Blitz has one test that passes on the code and fails on a planted
bug; the full run also judges every mutant, writes the rest of the tests and re-scores. They are
different boundaries and are never mixed.

## Quickstart

**In your browser, no install, no key needed:** [blitz-tests.pages.dev/live.html?example=vote](https://blitz-tests.pages.dev/live.html?example=vote)
runs Blitz's engine and pytest in the page (Pyodide). The mutation check needs no key; for AI test
writing on the bundled examples there is a free demo key (the page shows how many calls are left
today), and for custom code you can paste your own Fireworks key, which stays in the page. You can
also [watch a recorded run](https://blitz-tests.pages.dev/demo.html).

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
- **Rust (beta):** Cargo crates, `cargo test`, tree-sitter mutants (uncompiled mutants aren't counted). See
  [docs/rust.md](docs/rust.md).
- **🛡 Security mode:** plants bugs like a removed permission check or refund limit, and reports a
  separate Security score. See [docs/security.md](docs/security.md).
- **Docker sandbox:** every test runs in a throwaway container. See
  [docs/sandbox.md](docs/sandbox.md).
- **⚔️ Race:** the swarm (parallel) vs one agent making one call at a time. See
  [docs/race.md](docs/race.md).

## Docs

[All results and evidence](docs/results.md) · [Demo runbook](docs/DEMO_RUNBOOK.md) ·
[How it works](docs/how-it-works.md) · [Live demo site](docs/live-demo.md) ·
[Web API](docs/api.md) · [All features](docs/features.md) · [Badge / dogfood](docs/badge.md) ·
[Limitations](docs/limitations.md) · [Fine-tuning notes](docs/finetune-notes.md) ·
[**How it was built**](docs/HOW_IT_WAS_BUILT.md) (with AI assistance, in one day) ·
[Build log](BUILD_LOG.md)

Built for the Fireworks Ultra-fast Buildathon (Dec 14–20, 2026). MIT license.
