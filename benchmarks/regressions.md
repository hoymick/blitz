# Historical correctness regressions — results

Frozen case list: `benchmarks/regressions.json` (10 cases, 3 repos). Model: Nexus Auto (`model="auto"`); input scope: the source files the fix changed; wall-clock budget: 180s per case; bounded parallelism: 3 cases at a time; attempt cap: 15.0 min.

A catch counts only if the generated test **fails on the buggy commit** (a real test failure) and **passes on the fixed commit**. The fix diff and the upstream regression test are kept out of every prompt. `blitz` is the hybrid fast path: a one-shot regression pass starts first and its test is published as soon as it is verified (passes on the original, fails on a mutant of the changed lines) while the swarm continues concurrently; verified tests are deduplicated by body; diff-scoped mutants fall back to the whole changed files when the changed lines produce none. Time to first verified catch = when the regression-pass test was verified (the first published test); when a swarm test is the first catch it is an upper bound (run + evaluation).

| Method | Cases | Cases with a catch | Verified catches | Generated tests | Failed tests | Median time to first verified catch | End-to-end p50 | End-to-end p90 | Errors |
|---|---|---|---|---|---|---|---|---|---|
| existing | 10 | 0/10 | 0 | 0 | 0 | — | 1.6 s | 26.6 s | 0 |
| oneshot | 10 | 10/10 | 10 | 10 | 0 | 9.4 s | 9.4 s | 130.3 s | 0 |
| blitz | 10 | 7/10 | 24 | 38 | 14 | 5.6 s | 141.2 s | 190.4 s | 0 |

## Targets (hybrid fast path)

| Target | Measured | Result |
|---|---|---|
| At least 9/10 regression cases covered | 7/10 | not met |
| At least 12 verified catches | 24 | met |
| Median < 30 s to the first verified catch | 5.6 s | met |
| Median < 120 s for the scoped PR check (Blitz run time, without benchmark evaluation) | 137.1 s | not met |
| Zero execution errors | 0 | met |
| (for reference) verified catches vs one-shot | Blitz 24 vs one-shot 10 (+14); cases with a catch: Blitz 7/10 vs one-shot 10/10 | — |

## Per case

| Case | Repo | existing | one-shot | Blitz swarm | Blitz verified / tests | Blitz run | Blitz first catch | Blitz e2e | Blitz status |
|---|---|---|---|---|---|---|---|---|---|
| `more-itertools-1f0053e0d9` | more-itertools | ❌ miss | ✅ catch | ❌ miss | 0 / 0 | 150.5 s | — | 155.49 s | completed |
| `more-itertools-7807902599` | more-itertools | ❌ miss | ✅ catch | ✅ catch | 6 / 7 | 183.0 s | 48.2 s | 186.52 s | incomplete |
| `more-itertools-9b2f584333` | more-itertools | ❌ miss | ✅ catch | ❌ miss | 0 / 0 | 181.6 s | — | 181.65 s | incomplete |
| `more-itertools-fbd55137fe` | more-itertools | ❌ miss | ✅ catch | ✅ catch | 1 / 1 | 180.2 s | 5.1 s | 186.53 s | incomplete |
| `toolz-d2eba0374a` | toolz | ❌ miss | ✅ catch | ❌ miss | 0 / 0 | 225.3 s | — | 225.35 s | incomplete |
| `toolz-5a7e078c94` | toolz | ❌ miss | ✅ catch | ✅ catch | 3 / 9 | 123.7 s | 4.8 s | 126.81 s | completed |
| `boltons-76e92098de` | boltons | ❌ miss | ✅ catch | ✅ catch | 3 / 3 | 83.5 s | 6.6 s | 85.11 s | completed |
| `boltons-8a49b74eb9` | boltons | ❌ miss | ✅ catch | ✅ catch | 3 / 6 | 86.8 s | 5.6 s | 88.6 s | completed |
| `boltons-1c2db4664d` | boltons | ❌ miss | ✅ catch | ✅ catch | 5 / 6 | 23.2 s | 2.9 s | 25.71 s | completed |
| `boltons-2ecf547be0` | boltons | ❌ miss | ✅ catch | ✅ catch | 3 / 6 | 51.5 s | 7.6 s | 53.34 s | completed |
