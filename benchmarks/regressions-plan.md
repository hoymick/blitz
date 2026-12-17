# Follow-up benchmark plan — unseen real bugs (Python, TypeScript, Rust)

Status: **plan only, not run.** Every result cell below is intentionally blank until the benchmark
has actually been executed. The 10-case historical benchmark in
[regressions_results.json](regressions_results.json) stays as published; this plan is a separate,
pre-registered run on bugs the models have not seen.

## 1. Freeze the cases before any generation

- **Selection window:** bug-fix commits merged after 2026-12-01 (after the current models' likely
  training cut-off) in public repos with a permissive licence. No commit used in the historical
  10-case list may appear again.
- **Per case, record in `benchmarks/unseen_cases.json` (committed before the first AI call):**
  repo URL, buggy commit (parent of the fix), fixed commit, changed source files (scope), the
  test files the fix touched, the upstream regression test node ids (removed from every input),
  the commit title, and the language (`python` / `typescript` / `rust`).
- **Eligibility check, mechanical and recorded per case:**
  1. the upstream regression test fails on the buggy commit and passes on the fixed commit;
  2. the repo's existing tests (the touched test files, regression test removed) pass on both;
  3. the changed lines yield at least one mutant for Blitz (otherwise the fallback applies and it
     is recorded as such).
  Cases failing (1) or (2) are dropped before freezing.
- **Size:** 10 cases per language (30 total), 5 repos minimum per language, chosen by a script
  that takes the first eligible commits in a fixed date order (no hand-picking). Freeze the file
  and its SHA-256 in the commit message before generation starts.

## 2. Clean controls (same for both arms)

- **Arms:** (A) one-shot Nexus Auto — one call, same prompt text as the benchmark one-shot;
  (B) Blitz hybrid fast path (one-shot regression pass + swarm, as shipped).
- **Same inputs:** the fixed source of the scope files, the existing tests (regression test
  removed), and the commit title. No fix diff, no upstream test, no repo name, no issue text.
- **Same model configuration:** `model="auto"`, no temperature override on the one-shot arm,
  the shipped swarm temperatures on Blitz; model ids recorded from each response.
- **Same wall-clock cap per case per arm:** 180 s (PR fast path default is 120 s; both arms get
  the same cap so the comparison is not a timing artefact).
- **Same inference budget per case per arm:** at most 40 AI calls (a call counter, not just a
  timer); an arm that reaches it stops starting new calls and its case is marked `budget_hit`.
- **Runner isolation:** TypeScript via the repo's own Vitest/Jest, Rust via `cargo test`,
  Python via pytest, each in the existing workspace copy; mutant runs offline; API keys stripped
  from every test subprocess.
- **Execution:** 3 cases in parallel, 30-minute cap per attempt, partial results written after
  every case; a second attempt continues only the missing cases, and the attempt count is reported.

## 3. Scoring (fixed before running)

- **Catch:** the generated test fails with an assertion on the buggy commit and passes on the
  fixed commit. Setup, import and collection errors are **not** catches (they are reported as
  `error`).
- **False alarm:** a generated test that fails on the fixed commit, or errors on either commit.
- **Incomplete run:** the arm hit the wall-clock cap or inference budget before finishing; its
  partial catches still count, and the case is listed as incomplete.
- **Paired reporting:** for every case, both arms' outcomes side by side (paired by case, not
  averaged across arms). No case is dropped after generation.

## 4. Results table (to fill in after the run)

| Language | Cases | Arm | Cases caught | Distinct catching tests | False alarms | Incomplete runs | Errors | Median first catch | End-to-end p50 | AI calls used |
|---|---|---|---|---|---|---|---|---|---|---|
| Python | | One-shot | | | | | | | | |
| Python | | Blitz | | | | | | | | |
| TypeScript | | One-shot | | | | | | | | |
| TypeScript | | Blitz | | | | | | | | |
| Rust | | One-shot | | | | | | | | |
| Rust | | Blitz | | | | | | | | |
| All | | One-shot | | | | | | | | |
| All | | Blitz | | | | | | | | |

Paired case-level outcomes (filled in per case after the run):

| Case | Language | Repo @ buggy → fixed | One-shot outcome | Blitz outcome | Paired difference |
|---|---|---|---|---|---|
| _(empty until run)_ | | | | | |

## 5. What would change the conclusion

- If Blitz's extra catches on unseen bugs are not at least +2 over one-shot per language, or its
  false-alarm rate is higher, the historical result does not generalise and the README must say so.
- If the inference budget binds on either arm, the wall-clock and call-count results are reported
  as budget-limited, not as quality differences.
