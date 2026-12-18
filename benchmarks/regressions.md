# Historical correctness regressions — results

Frozen case list: `benchmarks/regressions.json` (10 cases, 3 repos). Model: Nexus Auto (`model="auto"`); input scope: the source files the fix changed; wall-clock budget: 180s per case; bounded parallelism: 3 cases at a time; attempt cap: 15.0 min.

A catch counts only if the generated test **fails on the buggy commit** (a real test failure) and **passes on the fixed commit**. The fix diff and the upstream regression test are kept out of every prompt. `blitz` is the hybrid fast path: a one-shot regression pass starts first and its test is published as soon as it is verified (passes on the original, fails on a mutant of the changed lines) while the swarm continues concurrently; verified tests are deduplicated by body; diff-scoped mutants fall back to the whole changed files when the changed lines produce none. Time to first verified catch = when the regression-pass test was verified (the first published test); when a swarm test is the first catch it is an upper bound (run + evaluation).

| Method | Cases | Cases with a catch | Verified catches | Generated tests | Failed tests | Median time to first verified catch | End-to-end p50 | End-to-end p90 | Errors |
|---|---|---|---|---|---|---|---|---|---|
| existing | 10 | 0/10 | 0 | 0 | 0 | — | 1.8 s | 26.2 s | 0 |
| oneshot | 10 | 8/10 | 8 | 10 | 2 | 18.0 s | 18.0 s | 46.2 s | 0 |
| blitz | 10 | 10/10 | 26 | 41 | 15 | 4.5 s | 72.1 s | 161.3 s | 0 |

## Targets (hybrid fast path)

| Target | Measured | Result |
|---|---|---|
| At least 9/10 regression cases covered | 10/10 | met |
| At least 12 verified catches | 26 | met |
| Median < 30 s to the first verified catch | 4.5 s | met |
| Median < 120 s for the scoped PR check (Blitz run time, without benchmark evaluation) | 71.0 s | met |
| Zero execution errors | 0 | met |
| (for reference) verified catches vs one-shot | Blitz 26 vs one-shot 8 (+18); cases with a catch: Blitz 10/10 vs one-shot 8/10 | — |

## Per case

| Case | Repo | existing | one-shot | Blitz swarm | Blitz verified / tests | Blitz run | Blitz first catch | Blitz e2e | Blitz status |
|---|---|---|---|---|---|---|---|---|---|
| `more-itertools-1f0053e0d9` | more-itertools | ❌ miss | ❌ miss | ✅ catch | 1 / 1 | 78.3 s | 43.6 s | 79.66 s | completed |
| `more-itertools-7807902599` | more-itertools | ❌ miss | ✅ catch | ✅ catch | 4 / 8 | 154.9 s | 3.5 s | 159.41 s | completed |
| `more-itertools-9b2f584333` | more-itertools | ❌ miss | ✅ catch | ✅ catch | 1 / 2 | 177.3 s | 8.4 s | 178.57 s | completed |
| `more-itertools-fbd55137fe` | more-itertools | ❌ miss | ✅ catch | ✅ catch | 2 / 2 | 63.6 s | 3.0 s | 64.56 s | completed |
| `toolz-d2eba0374a` | toolz | ❌ miss | ✅ catch | ✅ catch | 3 / 4 | 29.1 s | 2.9 s | 31.71 s | completed |
| `toolz-5a7e078c94` | toolz | ❌ miss | ✅ catch | ✅ catch | 3 / 8 | 55.0 s | 4.3 s | 57.62 s | completed |
| `boltons-76e92098de` | boltons | ❌ miss | ❌ miss | ✅ catch | 2 / 2 | 82.0 s | 5.7 s | 82.93 s | completed |
| `boltons-8a49b74eb9` | boltons | ❌ miss | ✅ catch | ✅ catch | 3 / 4 | 86.7 s | 4.7 s | 88.39 s | completed |
| `boltons-1c2db4664d` | boltons | ❌ miss | ✅ catch | ✅ catch | 3 / 3 | 28.2 s | 3.6 s | 29.16 s | completed |
| `boltons-2ecf547be0` | boltons | ❌ miss | ✅ catch | ✅ catch | 4 / 7 | 51.3 s | 5.0 s | 53.76 s | completed |
