# Historical correctness regressions — results

Frozen case list: `benchmarks/regressions.json` (10 cases, 3 repos). Model: Nexus Auto (`model="auto"`); input scope: the source files the fix changed; wall-clock budget: 180s per case; bounded parallelism: 3 cases at a time; attempt cap: 15.0 min.

A catch counts only if the generated test **fails on the buggy commit** (a real test failure) and **passes on the fixed commit**. The fix diff and the upstream regression test are kept out of every prompt. `blitz` is the hybrid fast path: a one-shot regression pass starts first and its test is published as soon as it is verified (passes on the original, fails on a mutant of the changed lines) while the swarm continues concurrently; verified tests are deduplicated by body; diff-scoped mutants fall back to the whole changed files when the changed lines produce none. Time to first verified catch = when the regression-pass test was verified (the first published test); when a swarm test is the first catch it is an upper bound (run + evaluation).

| Method | Cases | Cases with a catch | Verified catches | Generated tests | Failed tests | Median time to first verified catch | End-to-end p50 | End-to-end p90 | Errors |
|---|---|---|---|---|---|---|---|---|---|
| existing | 10 | 0/10 | 0 | 0 | 0 | — | 1.5 s | 22.3 s | 0 |
| oneshot | 10 | 8/10 | 8 | 10 | 2 | 9.2 s | 10.1 s | 44.9 s | 0 |
| blitz | 10 | 6/10 | 19 | 31 | 12 | 4.7 s | 105.1 s | 189.4 s | 0 |

## Targets (hybrid fast path)

| Target | Measured | Result |
|---|---|---|
| At least 9/10 regression cases covered | 6/10 | not met |
| At least 12 verified catches | 19 | met |
| Median < 30 s to the first verified catch | 4.7 s | met |
| Median < 120 s for the scoped PR check (Blitz run time, without benchmark evaluation) | 101.9 s | met |
| Zero execution errors | 0 | met |
| (for reference) verified catches vs one-shot | Blitz 19 vs one-shot 8 (+11); cases with a catch: Blitz 6/10 vs one-shot 8/10 | — |

## Per case

| Case | Repo | existing | one-shot | Blitz swarm | Blitz verified / tests | Blitz run | Blitz first catch | Blitz e2e | Blitz status |
|---|---|---|---|---|---|---|---|---|---|
| `more-itertools-1f0053e0d9` | more-itertools | ❌ miss | ❌ miss | ❌ miss | 0 / 0 | 114.6 s | — | 120.8 s | completed |
| `more-itertools-7807902599` | more-itertools | ❌ miss | ✅ catch | ✅ catch | 5 / 8 | 158.0 s | 3.7 s | 168.15 s | completed |
| `more-itertools-9b2f584333` | more-itertools | ❌ miss | ✅ catch | ❌ miss | 0 / 0 | 247.4 s | — | 253.28 s | incomplete |
| `more-itertools-fbd55137fe` | more-itertools | ❌ miss | ✅ catch | ❌ miss | 0 / 0 | 180.3 s | — | 182.35 s | incomplete |
| `toolz-d2eba0374a` | toolz | ❌ miss | ✅ catch | ✅ catch | 3 / 5 | 135.2 s | 4.1 s | 147.38 s | completed |
| `toolz-5a7e078c94` | toolz | ❌ miss | ✅ catch | ✅ catch | 2 / 5 | 86.6 s | 5.0 s | 88.52 s | completed |
| `boltons-76e92098de` | boltons | ❌ miss | ✅ catch | ✅ catch | 4 / 4 | 57.3 s | 4.3 s | 59.17 s | completed |
| `boltons-8a49b74eb9` | boltons | ❌ miss | ❌ miss | ❌ miss | 0 / 0 | 89.3 s | — | 89.39 s | completed |
| `boltons-1c2db4664d` | boltons | ❌ miss | ✅ catch | ✅ catch | 4 / 5 | 44.5 s | 56.6 s | 56.62 s | completed |
| `boltons-2ecf547be0` | boltons | ❌ miss | ✅ catch | ✅ catch | 1 / 4 | 57.4 s | 59.4 s | 59.38 s | completed |
