# Results and evidence

Everything measured, with the files it comes from. Moved out of the README to keep it short; nothing was deleted.

- 10-case Python historical benchmark: [regressions.json](regressions.json), [regressions_results.json](regressions_results.json), [regressions_evidence.md](regressions_evidence.md), [regressions.md](regressions.md)
- Python + TypeScript + Rust benchmark: [smoke3_cases.json](smoke3_cases.json), [smoke3_results.json](smoke3_results.json), [replay_output.txt](replay_output.txt)
- Hero run on an AI-written change: [hero-run.md](hero-run.md)
- Nexus usage, comparison and live telemetry: [nexus.md](nexus.md), [nexus-usage.txt](nexus-usage.txt), [nexus-compare.json](nexus-compare.json), [nexus-telemetry.json](nexus-telemetry.json)
- Open-source mutation benchmarks: [results.md](../benchmarks/results.md)
- Held-out set (frozen Dec 18 before any run) and after-change reruns: [heldout_cases.json](../benchmarks/heldout_cases.json), [heldout_results_v2.json](../benchmarks/heldout_results_v2.json), [after_python10_v2.json](../benchmarks/after_python10_v2.json), [after_python10_v2_capfix.json](../benchmarks/after_python10_v2_capfix.json) (the 4 boltons cases rerun after the cap cleared), [after_python10_v2_merged.json](../benchmarks/after_python10_v2_merged.json) (the 10 Python cases with that rerun merged in), [after_smoke7_results.json](../benchmarks/after_smoke7_results.json), [after_tables.md](../benchmarks/after_tables.md)
- PR bot on PR #1: [pr-bot.md](pr-bot.md)
- Rust rerun after the Dec 19 fixes: [rust_fix_cases.json](../benchmarks/rust_fix_cases.json), [rust_after_fix.json](../benchmarks/rust_after_fix.json), run log [rust_after_fix_run.log](../benchmarks/rust_after_fix_run.log), audit [rust_after_fix_audit.json](../benchmarks/rust_after_fix_audit.json), no-key replay [rust_after_fix_replay.log](../benchmarks/rust_after_fix_replay.log); diagnosis and before → after in [rust.md](rust.md); all runs side by side: [comparison.md](../benchmarks/comparison.md)
- Rust held-out 2 rerun after the Dec 19 fixes (current code): [rust_heldout_after_fix_cases.json](../benchmarks/rust_heldout_after_fix_cases.json), [rust_heldout_after_fix.json](../benchmarks/rust_heldout_after_fix.json), run log [rust_heldout_after_fix_run.log](../benchmarks/rust_heldout_after_fix_run.log), audit [rust_heldout_after_fix_audit.json](../benchmarks/rust_heldout_after_fix_audit.json), no-key replay [rust_heldout_after_fix_replay.log](../benchmarks/rust_heldout_after_fix_replay.log)
- Held-out round 3 (Dec 20, 10 new unseen bugs): [heldout3_cases.json](../benchmarks/heldout3_cases.json) (frozen before the run); original run (same-budget baseline withdrawn): [heldout3_results.json](../benchmarks/heldout3_results.json), [heldout3_run.log](../benchmarks/heldout3_run.log), [heldout3_audit.json](../benchmarks/heldout3_audit.json) + [heldout3_audit.log](../benchmarks/heldout3_audit.log), [heldout3_replay.log](../benchmarks/heldout3_replay.log); corrected rerun (fixed harness, the round-3 same-budget result): [heldout3_corrected_results.json](../benchmarks/heldout3_corrected_results.json), [heldout3_corrected_run.log](../benchmarks/heldout3_corrected_run.log), [heldout3_corrected_audit.json](../benchmarks/heldout3_corrected_audit.json) + [heldout3_corrected_audit.log](../benchmarks/heldout3_corrected_audit.log), [heldout3_corrected_replay.log](../benchmarks/heldout3_corrected_replay.log)
- Equal-token comparison (enforced budget): [budget_protocol.json](../benchmarks/budget_protocol.json) (frozen before the run), [budget_heldout_results.json](../benchmarks/budget_heldout_results.json), raw run log [budget_heldout_run.log](../benchmarks/budget_heldout_run.log), audit [budget_heldout_audit.json](../benchmarks/budget_heldout_audit.json) + [budget_heldout_audit.log](../benchmarks/budget_heldout_audit.log), no-key replay [budget_heldout_replay.log](../benchmarks/budget_heldout_replay.log)

## One comparison: Python, TypeScript and Rust (updated Dec 20)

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
that run. Per-case tables, every win and loss by name: [benchmarks/comparison.md](../benchmarks/comparison.md)
(generated by `benchmarks/comparison.py`). The Rust "after" row was measured on the same 5 cases
used to diagnose the fixes ([docs/rust.md](rust.md)), so it is not an unseen-data result.

The "Rust · held-out, after the Dec 19 fixes" row is a rerun of only the 2 Rust cases frozen in
[heldout_cases.json](../benchmarks/heldout_cases.json) on Dec 18, with the current code (after
e386b92) and the same frozen rules (model `auto`, 180 s per arm, 6-call allowance for Blitz and
the matched baseline, strict scoring). Files: [rust_heldout_after_fix.json](../benchmarks/rust_heldout_after_fix.json),
run log [rust_heldout_after_fix_run.log](../benchmarks/rust_heldout_after_fix_run.log), audit
[rust_heldout_after_fix_audit.json](../benchmarks/rust_heldout_after_fix_audit.json) (3/3 recorded
catches confirmed) and no-key replay [rust_heldout_after_fix_replay.log](../benchmarks/rust_heldout_after_fix_replay.log)
(3/15 saved tests PASS, 0 mismatches). Blitz caught `rs-unicode-2ff73ccf` (1 verified test, fails
by assertion on buggy, passes on fixed) and missed `rs-unicode-048d51fe` (1 verified test, passes
on both); plain AI with 6 calls caught `rs-unicode-048d51fe` and missed `rs-unicode-2ff73ccf`.
Caveat: these 2 cases were unseen when frozen on Dec 18, but they were among the 5 Rust cases
diagnosed on Dec 19 ([docs/rust.md](rust.md)), so the fixes were informed by them; the
`rs-unicode-2ff73ccf` catch comes from the guard-removal operator added after diagnosing that
miss. No usage-cap refusals.

## Held-out round 3 (Dec 20): 10 new unseen bugs, enforced equal token budget

The most important run for us: **10 real bug-fix commits Blitz had never seen, in repos Blitz had
never been run on**, frozen and committed ([heldout3_cases.json](../benchmarks/heldout3_cases.json),
commit `bfea019`) before any arm ran on them — 7 Python (click `a09c1c65`, freezegun `10c93f2d`,
rich `1c5e03eb`, arrow `5f9dfbef`, tabulate `5373ebfa`, pygments `64226095`, parse `19cc9b58`) and
3 TypeScript (pathe `b52fcacc`, citty `e6fa9ac7`, unstorage `a69b4d39`). Eligibility was checked
mechanically before freezing: the upstream regression test fails on the buggy commit and passes on
the fixed one, and the touched test file's other tests pass on both commits. Nothing was tuned on
these cases; the code was as shipped at `c166220`.

Protocol: the enforced equal-token comparison of [budget_protocol.json](../benchmarks/budget_protocol.json)
(100k tokens per case for both arms — every request reserves its prompt estimate + max_tokens
(≤ 4,096) under a lock; overshoot recorded, 0 on both arms — 180 s per arm in its own process,
through scoring, model `auto`), plus the 1-call baseline. `SMOKE3_STOP_ON_QUOTA=1`; no usage-cap
refusals (probed clear at 11:37 UTC). Results: [heldout3_results.json](../benchmarks/heldout3_results.json),
raw run log [heldout3_run.log](../benchmarks/heldout3_run.log).

| Case | Blitz, 100k tokens | Plain AI, 100k tokens (withdrawn) | Plain AI, 1 call |
|---|---|---|---|
| `py-click-a09c1c65` | · (1 valid test, 29k tok) | withdrawn | · |
| `py-freezegun-10c93f2d` | · (1 valid, 25k) | withdrawn | **✅** |
| `py-rich-1c5e03eb` | **✅** (2 catching tests, 90k) | withdrawn | · (API timeout) |
| `py-arrow-5f9dfbef` | · (1 valid, 30k) | withdrawn | · |
| `py-tabulate-5373ebfa` | · (1 valid, 58k) | withdrawn | · |
| `py-pygments-64226095` | **✅** (1 catching, 4 valid, 26k) | withdrawn | · (API timeout) |
| `py-parse-19cc9b58` | · (0 valid, 15k; its 1 mutant was caught — no hole found) | withdrawn | · |
| `ts-pathe-b52fcacc` | · (0 valid, 34k) | withdrawn | · |
| `ts-citty-e6fa9ac7` | **✅** (3 catching, 3 valid, 31k) | withdrawn | · (test error) |
| `ts-unstorage-a69b4d39` | **error** (baseline fail, 0 calls) | withdrawn | **✅** |
| **Caught / 10 (strict)** | **3 / 10** | **withdrawn** | **2 / 10** |

**The same-budget baseline in the original round-3 run was handicapped by a harness bug (77 of 99
replies cut off by the reply cap); that comparison is withdrawn, and the corrected rerun — the same
frozen 10 cases with the fixed harness — is below.** The
frozen protocol's 4,096-token per-reply cap truncated the plain arm's replies mid-reasoning, so
77 of its 99 saved "tests" were blank files no runner could collect (0 for the other arms; file
placement was identical). Measured with probe calls: an 8,192 cap still truncates; uncapped
replies finish at 13–18k completion tokens. The harness fix (commit `b6f6cc8`, no Blitz change):
the same 16,384 reply cap for both budget arms, empty replies counted instead of saved, and
TypeScript trees trimmed to the touched test files (which also un-skips `ts-unstorage`, where
Blitz's baseline had died on an out-of-scope driver test needing a Cloudflare binding).

| Arm | Caught (strict) | Cases with a valid test | First valid test (median) | Calls | Tokens | Est. cost |
|---|---|---|---|---|---|---|
| Blitz | **3 / 10** | **7 / 10** | 17.1 s | 44 | 337k | $0.30 |
| Plain AI, same enforced budget | withdrawn (harness bug) | withdrawn | withdrawn | 109 | 917k | $0.75 |
| Plain AI, 1 call | 2 / 10 | 5 valid non-catching replies of 10 | — | 10 (2 timed out) | 199k | — |

**Wins, by name:** Blitz caught `py-rich-1c5e03eb` (2 tests), `py-pygments-64226095` (1) and
`ts-citty-e6fa9ac7` (3) — every other arm missed all three. **Losses, by name:** a single plain
call caught `py-freezegun-10c93f2d` and `ts-unstorage-a69b4d39`, which Blitz missed; and on
`ts-unstorage` Blitz did not run at all — its baseline (the project's whole test suite) fails on
`test/drivers/cloudflare-r2-binding.test.ts` (needs a real Cloudflare R2 binding), so Blitz stops
by design and the case is counted as a miss (0 calls, 0 tokens). The plain arms never hit this
because they only run the touched test file. Also honest: on `py-rich-1c5e03eb` Blitz's fix stage
ended `incomplete` (5 mutants deferred) though both catching tests were verified in time; and the
1-call baseline had 2 API timeouts and 1 test error (counted as misses).

The diagnosis behind the withdrawal: 77 of the plain arm's 99 saved tests ran **0 tests**
(`zero_tests`, e.g. 13 of 13 replies on `ts-citty-e6fa9ac7`, 9 of 20 on `ts-unstorage-a69b4d39`)
— they were blank files, because their replies had been cut off before any code was emitted.

### Corrected rerun (fixed harness, same frozen 10 cases, Dec 20)

The same 10 frozen cases ([heldout3_cases.json](../benchmarks/heldout3_cases.json), unchanged),
same enforced 100k-token budget and 180 s per arm, run after the harness fix (commit `b6f6cc8`):
the same 16,384-token reply cap for both budget arms (the frozen 4,096 cap had truncated the
plain arm's replies mid-reasoning), replies with no test counted as `empty_replies` instead of
saved as blank files, and TypeScript trees trimmed to the touched test files. Audited **strict**
numbers (a `bug_crash` is not a catch):

| Case | Blitz, 100k tokens | Plain AI, 100k tokens | Plain AI, 1 call |
|---|---|---|---|
| `py-click-a09c1c65` | · (4 verified tests) | · (1 valid, 96k tok) | · |
| `py-freezegun-10c93f2d` | · (1 verified) | **✅** (3 catching tests, 5 valid, 79k) | **✅** |
| `py-rich-1c5e03eb` | **✅** (3 catching, 3 verified, 74k) | · (0 valid, 48k) | · |
| `py-arrow-5f9dfbef` | **bug_crash** (audited: the library raises on the bug, not an assertion) | · (3 valid, 90k) | · |
| `py-tabulate-5373ebfa` | · (0 verified, 68k) | · (0 valid, 91k) | · |
| `py-pygments-64226095` | **✅** (1 catching, 3 verified, 18k) | · (3 valid, 89k) | · (API timeout) |
| `py-parse-19cc9b58` | · (0 valid; its 1 mutant was caught — no hole found) | · (0 valid, 54k) | · |
| `ts-pathe-b52fcacc` | **✅** (2 catching, 2 verified, 39k) | · (0 valid, 99k) | · |
| `ts-citty-e6fa9ac7` | **✅** (3 catching, 4 verified, 51k) | · (0 valid, 99k) | · (test error) |
| `ts-unstorage-a69b4d39` | **error** (baseline typecheck fail, 0 calls) | **✅** (8 catching, 9 valid, 100k) | **✅** |
| **Caught / 10 (strict, audited)** | **4 / 10** | **2 / 10** | **2 / 10** |

| Arm | Caught (strict, audited) | Cases with a valid test | First valid test (median) | Calls | Tokens | Est. cost | Empty replies |
|---|---|---|---|---|---|---|---|
| Blitz | **4 / 10** (8 catching tests) | **7 / 10** | 22.1 s | 46 | 396k | $0.41 | 0 |
| Plain AI, same enforced budget | 2 / 10 (11 catching tests) | 5 / 10 | 30.0 s | 62 | 846k | $1.19 | 12 |
| Plain AI, 1 call | 2 / 10 | 5 valid non-catching replies of 10 | — | 10 (1 timed out) | 229k | — | 0 |

**Wins, by name:** Blitz caught `py-rich-1c5e03eb`, `py-pygments-64226095`, `ts-pathe-b52fcacc`
and `ts-citty-e6fa9ac7` — every other arm missed all four. **Losses, by name:** plain AI (both the
same-budget arm and a single call) caught `py-freezegun-10c93f2d` and `ts-unstorage-a69b4d39`,
which Blitz missed; and on `ts-unstorage` Blitz did not run at all — its baseline failed on a
TypeScript type error pulled in through the project's own test helper (`test/drivers/utils.ts`
imports `src/index.ts`, which re-exports a Cloudflare driver whose `R2ObjectBody` type doesn't
resolve in this environment; the project's `vite.config.mjs` enables vitest typecheck). 0 calls,
0 tokens, counted as a miss. The plain arms never hit this because their generated tests imported
the driver directly. Also honest: `py-arrow-5f9dfbef` was recorded as a Blitz catch in the run,
but the audit re-classified it as `bug_crash` (the library raises on the bug; not an assertion),
so it is **not** counted; with it, Blitz would be 5/10.

**Verification:** strict audit ([heldout3_corrected_audit.json](../benchmarks/heldout3_corrected_audit.json) /
[heldout3_corrected_audit.log](../benchmarks/heldout3_corrected_audit.log)): 22 of 23 recorded
catches confirmed as strict catches, 1 re-classified `bug_crash`. No-key replay
([heldout3_corrected_replay.log](../benchmarks/heldout3_corrected_replay.log), `FIREWORKS_API_KEY`
unset): 22/77 saved tests PASS, 0 mismatches. No usage-cap refusals; overshoot 0; plain's empty
replies fell from 77/99 to 12/62 after the reply-cap fix.

**Verification:** strict audit ([heldout3_audit.json](../benchmarks/heldout3_audit.json) /
[heldout3_audit.log](../benchmarks/heldout3_audit.log)): 8/8 recorded catches confirmed (fails by
assertion on buggy, passes on fixed). No-key replay
([heldout3_replay.log](../benchmarks/heldout3_replay.log), `FIREWORKS_API_KEY` unset): 8/125 saved
tests PASS, 0 mismatches vs the recorded verdicts. Results files checked for key strings: none.

**Combined across all held-out rounds, valid comparisons only** (round 1: 9 cases, call budget;
round 2: the same 9 at an enforced 100k tokens; round 3 corrected: 10 new cases):
**Blitz 10/28 case-runs** (4/9 + 2/9 + 4/10) · plain AI 1 call 5/19 (3/9 + 2/10) · plain AI 6
calls 6/9 (round 1 only) · plain AI at the same enforced budget 3/19 (1/9 + 2/10). At the
enforced equal budget (rounds 2 + 3, 19 cases): Blitz caught 6 vs plain AI 3, produced a proven
test in 12/19 cases vs 7/19, using 739k tokens vs 1.53M. The original round-3 same-budget
numbers (0/10 plain, and every combined figure built on them) are withdrawn.

## Equal-token comparison: Blitz vs plain AI, same enforced token budget (run Dec 18, 22:48 UTC)

At an enforced equal token budget on 9 frozen unseen bugs, Blitz caught about the same (2/9 vs 1/9 — within noise) using half the tokens (343k vs 688k) and produced a verified test sooner (5/9 cases vs 2/9).

For reference, the earlier plain-AI six-call baseline (not token-capped) caught **6/9** on the same frozen cases ([after_tables.md](../benchmarks/after_tables.md)) — more than either budget arm. The swarm does not catch more.

Protocol frozen before the run ([budget_protocol.json](../benchmarks/budget_protocol.json)): the 9 held-out
bugs, **100,000 tokens per case for each arm, enforced** (every request reserves its prompt estimate +
`max_tokens` ≤ 4,096 under a lock; a request that can't fit 256 reply tokens is refused), 180 s per
arm, model `auto`, strict scoring. `plain_budget` = independent one-shot "write a test" calls
(temperature 0.5) until the budget refuses the next one; `blitz_budget` = today's Blitz (incl. the
one extra `MATTERS:` prompt line and duplicate-test removal). No usage-cap refusals, no API errors,
**overshoot 0 on both arms**. Strict audit: 6/6 recorded catches confirmed. No-key replay of all 80
saved tests: 6 pass, **0 mismatches**.

| Arm | Bugs caught (strict) | Catching tests | Valid tests¹ | Time to first valid test (median, cases with one) | Calls sent | Tokens used | Est. cost |
|---|---|---|---|---|---|---|---|
| Blitz (budget) | **2 / 9** | 2 | 5 (5 cases) | 44.4 s (5 cases) | 31 | 343,133 | $0.23 |
| Plain AI (budget) | 1 / 9 | 4 | 5 (2 cases) | 31.1 s (2 cases) | 71 | 688,318 | $0.55 |

¹ Valid = runs ≥ 1 test and passes on the fixed commit. Cost: published rates, GLM 5.3 $1.40/$4.40 and
DeepSeek V4.1 Flash $0.30/$1.20 per M tokens (the Ultra-fast router priced at the Flash rate, an
assumption); `auto` served `deepseek-v4p1-flash-1214-ultrafast` and `glm-5p3`.

| Case | Blitz (budget) | Plain AI (budget) |
|---|---|---|
| `py-boltons-mathutils-bits` | — 0 · 1 valid · 4 calls · 22,086 tok · first valid 13.8 s | — 0 · 0 valid · 12 calls · 95,616 tok (all 12 replies cut at 4,096, zero tests run) |
| `py-more-itertools-one-falsy-exception` | — 0 · 1 valid · 7 calls (3 refused) · 79,726 tok · 63.9 s | — 0 · 1 call · 54,670 tok (cut at 4,096; next call refused) |
| `py-more-itertools-bucket-falsey-validator` | — 0 · 1 call · 52,963 tok (cut at 4,096) | — 0 · 1 call · 54,821 tok (cut; next refused) |
| `py-more-itertools-seekable-maxlen-zero` | — 0 · 1 call · 52,817 tok (cut at 4,096) | — 0 · 1 call · 54,678 tok (cut; next refused) |
| `py-more-itertools-ichunked-zero-negative` | ✅ 1 · 4 calls · 60,446 tok · first catch 82.0 s | — 0 · 1 call · 54,757 tok (cut; next refused) |
| `ts-defu-11ba02213d` | ✅ 1 · 4 calls · 17,350 tok · 44.4 s | — 0 · 23 calls · 96,291 tok (16 build/import errors, 6 zero-test runs, 1 miss) |
| `ts-defu-3942bfbbca` | — 0 · 1 valid · 4 calls · 18,091 tok · 39.8 s | — 0 · 1 valid · 21 calls · 99,365 tok · 53.0 s |
| `rs-unicode-048d51fe` | — 0 · 3 calls · 19,756 tok | **✅ 4** · 6 calls · 90,875 tok · first catch 9.1 s |
| `rs-unicode-2ff73ccf` | — 0 · 3 calls · 19,898 tok | — 0 · 5 calls · 87,245 tok (5 errors) |

What this shows, and what it doesn't:

- **Blitz caught 2 bugs to plain AI's 1, with half the tokens** (343k vs 688k) and 31 vs 71 calls. Blitz
  never needed its full 100k on any case; plain AI spends whatever it is given.
- **Loss:** plain AI caught `rs-unicode-048d51fe` (4 catching tests, first at 9.1 s) where Blitz wrote no
  valid test at all; Blitz also wrote no valid test on either Rust case. Plain AI's one catch came
  sooner than either of Blitz's.
- **The frozen 4,096-token output cap per call shaped the Python results.** The 4 more-itertools
  prompts are ~48k tokens, so a 100k budget fits only one call; every plain Python reply in this run
  hit 4,096 and was cut off before any test ran, and Blitz's single call on two of those cases was
  cut too. In the earlier runs without that cap, one plain call on these cases used 70–85k tokens in total,
  i.e. replies of roughly 20–35k tokens. This is a property
  of the protocol as frozen, published as run, not re-tuned after seeing the result.
- Small numbers: 2 vs 1 bugs on 9 cases is not a statistically meaningful difference. One run,
  `auto` routing, temperature > 0.

## After the "make Blitz stronger" change (Dec 18): held-out set, before → after, losses included

**What changed in Blitz.** (1) Every swarm prompt (Python, TypeScript, Rust) now requires an explicit
assertion on the output (`assert` / `expect(...)` / `assert_eq!`) and, when the correct behaviour is
an exception, an asserted one (`pytest.raises` / `toThrow` / `#[should_panic]`). (2) Verification
([blitz/assertions.py](../blitz/assertions.py)) keeps a candidate only if it passes on the original
with at least 1 test run and fails on the mutant **by assertion**. Crashes, NameError / ImportError /
AttributeError, missing symbols and compile errors are rejected, and the model is told why. (3) Rust
with a small call budget (fast mode): no smart-mutant call; at most 6 mutants per file, the ones
nearest the changed lines, so every call goes to writing tests.

**Protocol.** The held-out set ([heldout_cases.json](../benchmarks/heldout_cases.json): 5 Python,
2 TypeScript, 2 Rust real public bug fixes) was **frozen and committed (0f9bfd9) before any arm ran on
it**. Nothing was tuned on it. One hard 180 s deadline per arm (own process). Call allowance frozen
before the run: existing 0, one-shot 1, **equal-call** 6, Blitz 6. The **token-matched** arm gets
Blitz's actual total tokens on that case as its budget: plain one-shot calls until the total reaches
that budget, then cut off. It always makes at least one call, and one plain call can exceed Blitz's
whole budget (e.g. budget 11,626, one call 83,824), so it overshoots by up to one call: 523k tokens
vs Blitz's 280k on the held-out set. Every catch below was re-run with the strict rule and no model
calls ([audit_after.json](../benchmarks/audit_after.json),
[audit_after_smoke7.json](../benchmarks/audit_after_smoke7.json); 0 disagreements with the recorded
verdicts) and replayed with no key
([replay_output_heldout.txt](../benchmarks/replay_output_heldout.txt),
[replay_output_after_python10.txt](../benchmarks/replay_output_after_python10.txt) and, for the
boltons rerun merged in, [replay_output_after_python10_merged.txt](../benchmarks/replay_output_after_python10_merged.txt),
[replay_output_after_smoke7.txt](../benchmarks/replay_output_after_smoke7.txt); 0 mismatches).

**Two fixes to the benchmark itself (applied before the rerun reported here):**
- `toolz-5a7e078c94` errored ("baseline fail") and `more-itertools-7807902599` was incomplete in the
  first after-run ([after_python10_results.json](../benchmarks/after_python10_results.json)). Cause:
  the smoke3 harness kept the whole test suite, while `regressions.py` keeps only the test files the
  fix touched. In toolz an untouched test needs package metadata the checkout doesn't have, so the
  baseline failed. In more-itertools judging each mutant ran `test_more.py` + `test_recipes.py`
  (about 9 s each) on 8 workers / 8 cores, and all 8 judged mutants timed out. The harness now trims
  Python to the touched test files (same scope as every other arm and as the earlier benchmark).
  Both cases then completed (both Blitz misses, shown below).
- The Fireworks usage cap was reached during the Python-10 rerun. Every AI call for the 4 boltons
  cases (all arms, Blitz included) and the token-matched arm of `toolz-5a7e078c94` was refused.
  Those arms were marked **INVALID** and excluded from their denominators. After the cap cleared
  (17:42 UTC, Dec 18) **only the 4 boltons cases were rerun** (all 5 arms, same 180 s cap and call
  allowances; [after_python10_v2_capfix.json](../benchmarks/after_python10_v2_capfix.json)); the
  tables below show the 10 Python cases with that rerun merged in
  ([after_python10_v2_merged.json](../benchmarks/after_python10_v2_merged.json)), re-audited
  ([audit_after_py10_merged.json](../benchmarks/audit_after_py10_merged.json)) and replayed with no
  key ([replay_output_after_python10_merged.txt](../benchmarks/replay_output_after_python10_merged.txt):
  18/99 replayed tests pass strict, 0 mismatches). The rerun added 2 strict Blitz catches
  (boltons-76e92098de, boltons-8a49b74eb9) and 1 bug_crash case for all four AI arms
  (boltons-1c2db4664d). On the rerun, one one-shot call on boltons-76e92098de hit a Fireworks API
  timeout and the token-matched arm ran out of time on the same case at the 180 s cap; both are
  genuine failures of that arm and count as misses. The token-matched arm of `toolz-5a7e078c94`
  is not rerun (only the 4 boltons cases were); it stays INVALID. One one-shot call on `py-more-itertools-seekable-maxlen-zero` and the
  token-matched call on `ts-defu-3942bfbbca` hit a 120 s API timeout. Those are genuine failures of
  that arm and count as misses.

**Cost** is an estimate from published per-token rates (GLM 5.3 $1.40 / $4.40 per M; DeepSeek V4.1
Flash Ultra-fast $0.30 / $1.20). The model that answered most calls,
`deepseek-v4p1-flash-1214-ultrafast`, has no listed rate and is priced at the V4.1 Flash Ultra-fast
rate (an assumption). Generated by [benchmarks/after_tables.py](../benchmarks/after_tables.py).

**The held-out set was run twice; both runs are published.** The first run
([heldout_results.json](../benchmarks/heldout_results.json)) used the same Blitz code but the
harness before the Python test-trim fix above, and no token-matched arm: Blitz **2/9**, one-shot 3/9,
equal-call 5/9 (as recorded by the harness; not separately audited). The second run
([heldout_results_v2.json](../benchmarks/heldout_results_v2.json)), audited and replayed, is the one
in the table. Between the two, nothing in Blitz changed and nothing was tuned on the held-out cases.
The harness fix came from the Python-10 failures. The difference between runs (2 → 4 for Blitz,
3 → 3 one-shot, 5 → 6 equal-call) is partly that fix and partly run-to-run model variance.

**Bottom line, without spin:**
- **Held-out (9 unseen):** equal-call one-shot 6/9 > token-matched 5/9 > **Blitz 4/9** > one-shot
  3/9 > existing 0/9. Blitz is the cheapest AI arm per case run ($0.23 for all 9 vs $1.77–2.14
  equal-call, $0.39 token-matched, $0.21 one-shot), but it loses on bugs caught to both matched
  baselines.
- **Same frozen cases, before → after (all 17 cases valid after the boltons rerun):** Blitz
  **9 → 6** of 17 (lost more-itertools-1f0053e0d9, more-itertools-7807902599, toolz-5a7e078c94
  and boltons-1c2db4664d; gained toolz-d2eba0374a). One-shot went **7 → 4**. Equal-call stayed
  3 → 3 where it was measured before. On Python 10 alone, Blitz is **7 → 4** of 10 and one-shot
  4 → 2.
- **Why Blitz misses** (tables below): in most misses Blitz wrote a verified test that kills a mutant
  on the changed lines, but no mutant reproduced the real bug's behaviour. In others, all its mutants
  were already caught, or no candidate survived the stricter assertion-only verification.

## After: assertion-only verification, Rust call budget, token-matched baseline (Dec 18)

### Held-out set — 9 unseen real bug fixes (frozen before any run)

| Case | Existing | One-shot (1 call) | Equal-call (6) | Token-matched | Blitz (6) |
|---|---|---|---|---|---|
| `py-boltons-mathutils-bits` | — · 1.3 s | ✅ 1 · 1 calls · 22,432 tok · 28.0 s | ✅ 4 · 6 calls · 159,743 tok · 50.0 s | ✅ 3 · 3 calls · 36,171 tok, budget 33,898 · 32.7 s | ✅ 1 · 6 calls · 33,898 tok · 23.4 s |
| `py-more-itertools-one-falsy-exception` | — · 17.4 s | — 0 · 1 calls · 83,485 tok · 44.3 s | — 0 · 6 calls · 471,433 tok · 44.9 s | — 0 · 1 calls · 68,935 tok, budget 28,079 · 21.0 s | — 0 · 6 calls · 28,079 tok · 65.5 s |
| `py-more-itertools-bucket-falsey-validator` | — · 17.8 s | ✅ 1 · 1 calls · 71,902 tok · 29.5 s | ✅ 4 · 6 calls · 495,166 tok · 53.5 s | ✅ 1 · 2 calls · 158,390 tok, budget 75,418 · 58.0 s | ✅ 1 · 4 calls · 75,418 tok · 53.2 s |
| `py-more-itertools-seekable-maxlen-zero` | — · 20.6 s | — 0 · 1 calls · 0 tok · 122.8 s · error: API timeout | ✅ 3 · 6 calls · 433,439 tok · 128.6 s | ✅ 1 · 1 calls · 78,356 tok, budget 20,017 · 29.9 s | ✅ 2 · 6 calls · 20,017 tok · 110.5 s |
| `py-more-itertools-ichunked-zero-negative` | — · 15.0 s | — 0 · 1 calls · 75,792 tok · 33.4 s | — 0 · 6 calls · 527,476 tok · 64.4 s | — 0 · 1 calls · 83,824 tok, budget 11,626 · 34.4 s | — 0 · 4 calls · 11,626 tok · 57.1 s |
| `ts-defu-11ba02213d` | — · 1.8 s | — 0 · 1 calls · 18,006 tok · 24.1 s | ✅ 2 · 6 calls · 83,161 tok · 78.9 s | ✅ 1 · 2 calls · 32,124 tok, budget 28,975 · 86.4 s | ✅ 1 · 6 calls · 28,975 tok · 26.6 s |
| `ts-defu-3942bfbbca` | — · 1.6 s | — 0 · 1 calls · 13,480 tok · 16.4 s | ✅ 1 · 6 calls · 116,810 tok · 129.4 s | — 0 · 0 calls · 0 tok, budget 16,095 · 123.2 s · error: API timeout | — 0 · 4 calls · 16,095 tok · 26.2 s |
| `rs-unicode-048d51fe` | — · 4.9 s | ✅ 1 · 1 calls · 15,769 tok · 8.5 s | ✅ 4 · 6 calls · 97,477 tok · 76.6 s | ✅ 1 · 1 calls · 16,083 tok, budget 42,577 · 129.2 s | — 0 · 3 calls · 42,577 tok · 74.7 s |
| `rs-unicode-2ff73ccf` | — · 6.8 s | — 0 · 1 calls · 16,207 tok · 9.8 s | — 0 · 6 calls · 131,166 tok · 28.3 s | — 0 · 2 calls · 48,753 tok, budget 22,912 · 35.6 s | — 0 · 3 calls · 22,912 tok · 40.9 s |
| **Bugs caught (strict) / valid cases** | **0/9** | **3/9** | **6/9** | **5/9** | **4/9** |
| Strict + bug_crash | 0/9 | 3/9 | 6/9 | 5/9 | 4/9 |
| Generated tests that catch (strict) | 0 | 3 | 18 | 7 | 5 |
| Calls · tokens | 0 · 0 | 9 · 317,073 | 54 · 2,515,871 | 13 · 522,636 | 42 · 279,597 |
| Est. cost (all valid cases) | $0.000 | $0.210 | $1.774–2.139 | $0.394 | $0.227 |
| Wall time, summed | 87 s | 317 s | 655 s | 550 s | 478 s |

### Why Blitz missed — held-out

| Case | Mutants on the changed lines (missed) | Verified tests | Calls | Reason |
|---|---|---|---|---|
| `py-more-itertools-one-falsy-exception` | 10 (3) | 1 | 6 | wrote verified test(s) that kill the surviving mutant(s), but those tests pass on the buggy commit: the mutants did not reproduce the real bug's behaviour |
| `py-more-itertools-ichunked-zero-negative` | 4 (1) | 1 | 4 | wrote verified test(s) that kill the surviving mutant(s), but those tests pass on the buggy commit: the mutants did not reproduce the real bug's behaviour |
| `ts-defu-3942bfbbca` | 6 (1) | 1 | 4 | wrote verified test(s) that kill the surviving mutant(s), but those tests pass on the buggy commit: the mutants did not reproduce the real bug's behaviour |
| `rs-unicode-048d51fe` | 4 (1) | 1 | 3 | wrote verified test(s) that kill the surviving mutant(s), but those tests pass on the buggy commit: the mutants did not reproduce the real bug's behaviour |
| `rs-unicode-2ff73ccf` | 6 (1) | 0 | 3 | surviving mutant(s), but no candidate passed verification (rejected: failed on the original, did not fail on the mutant, or failed without an assertion) |

### Python 10 historical regressions — after (boltons cases rerun after the cap cleared)

| Case | Existing | One-shot (1 call) | Equal-call (6) | Token-matched | Blitz (6) |
|---|---|---|---|---|---|
| `more-itertools-1f0053e0d9` | — · 22.4 s | — 0 · 1 calls · 31,615 tok · 24.0 s | — 0 · 6 calls · 231,334 tok · 48.2 s | — 0 · 2 calls · 77,367 tok, budget 36,306 · 57.9 s | — 0 · 1 calls · 36,306 tok · 62.4 s |
| `more-itertools-7807902599` | — · 22.5 s | ✅ 1 · 1 calls · 29,131 tok · 20.6 s | ✅ 5 · 6 calls · 176,896 tok · 116.4 s | ✅ 2 · 2 calls · 73,520 tok, budget 44,078 · 46.0 s | — 0 · 6 calls · 44,078 tok · 75.1 s |
| `more-itertools-9b2f584333` | — · 14.6 s | — 0 · 1 calls · 79,760 tok · 33.6 s | — 0 · 6 calls · 508,556 tok · 60.1 s | — 0 · 1 calls · 79,196 tok, budget 31,778 · 28.1 s | — 0 · 6 calls · 31,778 tok · 118.0 s |
| `more-itertools-fbd55137fe` | — · 21.0 s | — 0 · 1 calls · 74,721 tok · 27.3 s | — 0 · 6 calls · 452,711 tok · 40.7 s | — 0 · 1 calls · 84,839 tok, budget 79,122 · 33.6 s | ✅ 2 · 6 calls · 79,122 tok · 52.7 s |
| `toolz-d2eba0374a` | — · 1.6 s | — 0 · 1 calls · 24,862 tok · 19.3 s | — 0 · 6 calls · 109,012 tok · 38.6 s | — 0 · 3 calls · 49,303 tok, budget 48,177 · 22.8 s | ✅ 1 +1 crash · 6 calls · 48,177 tok · 36.4 s |
| `toolz-5a7e078c94` | — · 1.5 s | ✅ 1 · 1 calls · 26,976 tok · 20.5 s | ✅ 4 · 6 calls · 104,527 tok · 53.9 s | INVALID (AI cap) | — 0 · 6 calls · 27,639 tok · 22.2 s |
| `boltons-76e92098de` | — · 1.4 s | — 0 · 1 calls · 0 tok · 123.1 s · error: API timeout | — 0 · 6 calls · 138,123 tok · 119.3 s | — 0 · 1 calls · 20,112 tok, budget 33,044 · 180.3 s | ✅ 1 · 6 calls · 33,044 tok · 81.1 s |
| `boltons-8a49b74eb9` | — · 1.8 s | — 0 · 1 calls · 51,057 tok · 40.2 s | — 0 · 6 calls · 174,546 tok · 36.5 s | — 0 · 3 calls · 74,033 tok, budget 49,124 · 46.3 s | ✅ 1 · 6 calls · 49,124 tok · 41.6 s |
| `boltons-1c2db4664d` | — · 2.4 s | 💥 0 +1 crash · 1 calls · 18,873 tok · 21.9 s | 💥 0 +4 crash · 6 calls · 125,179 tok · 39.0 s | 💥 0 +1 crash · 1 calls · 20,692 tok, budget 17,215 · 17.3 s | 💥 0 +2 crash · 6 calls · 17,215 tok · 35.6 s |
| `boltons-2ecf547be0` | — · 2.1 s | — 0 · 1 calls · 11,053 tok · 52.5 s | — 0 · 6 calls · 95,079 tok · 108.6 s | — 0 · 1 calls · 18,039 tok, budget 9,734 · 20.9 s | — 0 · 1 calls · 9,734 tok · 14.1 s |
| **Bugs caught (strict) / valid cases** | **0/10** | **2/10** | **2/10** | **1/9** | **4/10** |
| Strict + bug_crash | 0/10 | 3/10 | 3/10 | 2/9 | 5/10 |
| Generated tests that catch (strict) | 0 | 2 | 9 | 2 | 5 |
| Calls · tokens | 0 · 0 | 10 · 348,048 | 60 · 2,115,963 | 15 · 497,101 | 50 · 376,217 |
| Est. cost (all valid cases) | $0.000 | $0.288 | $1.547–2.562 | $0.422 | $0.294 |
| Wall time, summed | 91 s | 383 s | 661 s | 453 s | 539 s |

### Why Blitz missed — Python 10

| Case | Mutants on the changed lines (missed) | Verified tests | Calls | Reason |
|---|---|---|---|---|
| `more-itertools-1f0053e0d9` | 7 (0) | 0 | 1 | no surviving mutant: the existing tests already caught every mutant Blitz planted, so it had nothing to write a test for (the real bug is a change no mutant reproduced) |
| `more-itertools-7807902599` | 15 (8) | 0 | 6 | surviving mutant(s), but no candidate passed verification (rejected: failed on the original, did not fail on the mutant, or failed without an assertion) |
| `more-itertools-9b2f584333` | 10 (2) | 1 | 6 | wrote verified test(s) that kill the surviving mutant(s), but those tests pass on the buggy commit: the mutants did not reproduce the real bug's behaviour |
| `toolz-5a7e078c94` | 8 (8) | 0 | 6 | surviving mutant(s), but no candidate passed verification (rejected: failed on the original, did not fail on the mutant, or failed without an assertion) |
| `boltons-1c2db4664d` | 2 (2) | 2 | 6 | wrote verified test(s) that kill the surviving mutant(s), but those tests pass on the buggy commit: the mutants did not reproduce the real bug's behaviour |
| `boltons-2ecf547be0` | 6 (0) | 0 | 1 | no surviving mutant: the existing tests already caught every mutant Blitz planted, so it had nothing to write a test for (the real bug is a change no mutant reproduced) |

### TypeScript 4 + Rust 3 smoke cases — after (no token-matched arm in this run)

| Case | Existing | One-shot (1 call) | Equal-call (6) | Token-matched | Blitz (6) |
|---|---|---|---|---|---|
| `ts-ufo-eb29945` | — · 2.4 s | ✅ 1 · 1 calls · 6,605 tok · 5.9 s | ✅ 6 · 6 calls · 41,132 tok · 14.1 s | not run | ✅ 1 · 6 calls · 28,370 tok · 65.6 s |
| `ts-ufo-5cd9e67` | — · 2.7 s | ✅ 1 · 1 calls · 7,011 tok · 5.6 s | ✅ 6 · 6 calls · 43,038 tok · 17.8 s | not run | — 0 · 1 calls · 12,963 tok · 27.2 s |
| `ts-ufo-4d024df` | — · 3.1 s | — 0 · 1 calls · 4,207 tok · 24.7 s | — 0 · 6 calls · 36,034 tok · 53.1 s | not run | ✅ 2 · 6 calls · 23,782 tok · 54.9 s |
| `ts-ufo-7959de5` | — · 4.3 s | — 0 · 1 calls · 23,332 tok · 28.0 s | — 0 · 6 calls · 145,377 tok · 60.5 s | not run | — 0 · 6 calls · 56,818 tok · 66.0 s |
| `rs-semver-d92a4d8` | — · 13.7 s | — 0 · 1 calls · 18,171 tok · 25.9 s | ✅ 1 · 6 calls · 107,262 tok · 50.0 s | not run | — 0 · 0 calls · 0 tok · 70.7 s |
| `rs-useg-afe6c8e6` | — · 7.0 s | — 0 · 1 calls · 24,974 tok · 22.0 s | — 0 · 6 calls · 141,671 tok · 32.5 s | not run | — 0 · 6 calls · 101,800 tok · 62.2 s |
| `rs-useg-68c127e5` | — · 5.9 s | 💥 0 +1 crash · 1 calls · 7,608 tok · 9.8 s | 💥 0 +5 crash · 6 calls · 48,176 tok · 32.1 s | not run | — 0 · 6 calls · 70,127 tok · 73.9 s |
| **Bugs caught (strict) / valid cases** | **0/7** | **2/7** | **3/7** | not run | **2/7** |
| Strict + bug_crash | 0/7 | 3/7 | 4/7 | — | 2/7 |
| Generated tests that catch (strict) | 0 | 2 | 13 | 0 | 3 |
| Calls · tokens | 0 · 0 | 7 · 91,908 | 42 · 562,690 | 0 · 0 | 31 · 293,860 |
| Est. cost (all valid cases) | $0.000 | $0.080 | $0.442–0.505 | $0.000 | $0.284 |
| Wall time, summed | 39 s | 122 s | 260 s | 0 s | 420 s |

### Why Blitz missed — TypeScript + Rust

| Case | Mutants on the changed lines (missed) | Verified tests | Calls | Reason |
|---|---|---|---|---|
| `ts-ufo-5cd9e67` | 4 (0) | 0 | 1 | no surviving mutant: the existing tests already caught every mutant Blitz planted, so it had nothing to write a test for (the real bug is a change no mutant reproduced) |
| `ts-ufo-7959de5` | 6 (2) | 1 | 6 | wrote verified test(s) that kill the surviving mutant(s), but those tests pass on the buggy commit: the mutants did not reproduce the real bug's behaviour |
| `rs-semver-d92a4d8` | 1 (0) | 0 | 0 | no surviving mutant: the existing tests already caught every mutant Blitz planted, so it had nothing to write a test for (the real bug is a change no mutant reproduced) |
| `rs-useg-afe6c8e6` | 6 (5) | 0 | 6 | surviving mutant(s), but no candidate passed verification (rejected: failed on the original, did not fail on the mutant, or failed without an assertion) |
| `rs-useg-68c127e5` | 2 (2) | 2 | 6 | wrote verified test(s) that kill the surviving mutant(s), but those tests pass on the buggy commit: the mutants did not reproduce the real bug's behaviour |

### Before → after, same frozen cases (strict catches; ✅ = caught)

Before = the earlier runs, audited with the strict rule (Python: `regressions_results.json`, earlier protocol — Blitz had a 180 s budget with no call cap and the hybrid regression pass, one-shot 1 call; TypeScript: `smoke3_results.json`, matched = min(6, Blitz calls); Rust: `rust_capped_matched_rerun.json`, same 180 s cap and 6-call allowance). After = this change (assertion-only verification, Rust fast plan, Python existing tests trimmed to the touched test files, Blitz and equal-call capped at 6 calls).

| Case | One-shot before → after | Equal-call before → after | Blitz before → after |
|---|---|---|---|
| `more-itertools-1f0053e0d9` | — → — | n/a → — | ✅ → — |
| `more-itertools-7807902599` | ✅ → ✅ | n/a → ✅ | ✅ → — |
| `more-itertools-9b2f584333` | — → — | n/a → — | — → — |
| `more-itertools-fbd55137fe` | ✅ → — | n/a → — | ✅ → ✅ |
| `toolz-d2eba0374a` | — → — | n/a → — | — → ✅ |
| `toolz-5a7e078c94` | ✅ → ✅ | n/a → ✅ | ✅ → — |
| `boltons-76e92098de` | — → — | n/a → — | ✅ → ✅ |
| `boltons-8a49b74eb9` | ✅ → — | n/a → — | ✅ → ✅ |
| `boltons-1c2db4664d` | — → — | n/a → — | ✅ → — |
| `boltons-2ecf547be0` | — → — | n/a → — | — → — |
| `ts-ufo-eb29945` | ✅ → ✅ | ✅ → ✅ | ✅ → ✅ |
| `ts-ufo-5cd9e67` | ✅ → ✅ | ✅ → ✅ | — → — |
| `ts-ufo-4d024df` | — → — | — → — | ✅ → ✅ |
| `ts-ufo-7959de5` | — → — | — → — | — → — |
| `rs-semver-d92a4d8` | — → — | ✅ → ✅ | — → — |
| `rs-useg-afe6c8e6` | ✅ → — | — → — | — → — |
| `rs-useg-68c127e5` | — → — | — → — | — → — |
| **Cases caught, before → after** | **7 → 4** (of 17) | **3 → 3** (of 7) | **9 → 6** (of 17) |


---

## History: the earlier README headline (before the held-out set)

Until Dec 18 the README led with these numbers: the earlier runs, audited with the strict rule.
They came from the frozen development cases (not held-out), under the earlier protocol (Python:
Blitz without a call cap; one-shot 1 call). They are kept here as history; the README now leads
with the held-out result.

| Language | Blitz | One-shot Nexus Auto | Matched calls | Before audit (Blitz vs one-shot) |
|---|---|---|---|---|
| Python, 10 historical regressions | **7/10** (16 tests) | 4/10 | — | 10/10 vs 8/10 |
| TypeScript, 4 cases | **2/4** (4 tests) | 2/4 | 2/4 | 3/4 vs 2/4 |
| Rust (beta), 3 cases, equal 6-call budget, 180 s cap | **0/3** | 1/3 | 1/3 | 1/3 vs 1/3 |

Counting tests where the buggy code itself crashed (and the same test passes on the fixed code)
as well: Python Blitz 8/10 vs one-shot 6/10, TypeScript Blitz 3/4 vs 2/4, Rust Blitz 0/3 vs 2/3.

Per-case tables: "Audited results (strict)" below.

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

