# Historical correctness regressions — results

Frozen case list: `benchmarks/regressions.json` (10 cases, 3 repos). Model: Nexus Auto (`model="auto"`); input scope: the source files the fix changed; wall-clock budget: 180s per case; bounded parallelism: 3 cases at a time; attempt cap: 15.0 min.

A catch counts only if the generated test **fails on the buggy commit** (a real test failure) and **passes on the fixed commit**. The fix diff and the upstream regression test are kept out of every prompt.

| Method | Cases | Cases with a catch | Verified catches | Generated tests | Failed tests | Median time to first verified catch | End-to-end p50 | End-to-end p90 | Errors |
|---|---|---|---|---|---|---|---|---|---|
| existing | 10 | 0/10 | 0 | 0 | 0 | — | 2.6 s | 24.1 s | 0 |
| oneshot | 10 | 9/10 | 9 | 10 | 1 | 7.6 s | 11.6 s | 56.2 s | 0 |
| blitz | 10 | 5/10 | 12 | 25 | 13 | 130.9 s | 163.5 s | 219.7 s | 2 |

## Targets

| Target | Measured | Result |
|---|---|---|
| Median ≤ 60 s to the first verified catch (Blitz) | 130.9 s | not met |
| Median ≤ 120 s for the scoped PR check (Blitz run time, without benchmark evaluation) | 162.8 s | not met |
| At least 2 more verified catches than one-shot | Blitz 12 vs one-shot 9 (+3); cases with a catch: Blitz 5/10 vs one-shot 9/10 | met |

## Per case

| Case | Repo | existing | one-shot | Blitz swarm | Blitz verified / tests | Blitz run | Blitz first catch | Blitz e2e | Blitz status |
|---|---|---|---|---|---|---|---|---|---|
| `more-itertools-1f0053e0d9` | more-itertools | ❌ miss | ❌ miss | ❌ miss | 0 / 0 | 178.0 s | — | 178.11 s | completed |
| `more-itertools-7807902599` | more-itertools | ❌ miss | ✅ catch | ❌ miss | 0 / 0 | 183.3 s | — | 188.51 s | incomplete |
| `more-itertools-9b2f584333` | more-itertools | ❌ miss | ✅ catch | ❌ miss | 0 / 0 | — | — | 218.95 s | error |
| `more-itertools-fbd55137fe` | more-itertools | ❌ miss | ✅ catch | ❌ miss | 0 / 0 | 181.9 s | — | 182.04 s | incomplete |
| `toolz-d2eba0374a` | toolz | ❌ miss | ✅ catch | ✅ catch | 2 / 3 | 49.8 s | 59.2 s | 59.23 s | completed |
| `toolz-5a7e078c94` | toolz | ❌ miss | ✅ catch | ✅ catch | 2 / 8 | 127.8 s | 130.9 s | 130.92 s | completed |
| `boltons-76e92098de` | boltons | ❌ miss | ✅ catch | ✅ catch | 2 / 5 | 126.3 s | 128.2 s | 128.18 s | completed |
| `boltons-8a49b74eb9` | boltons | ❌ miss | ✅ catch | ✅ catch | 5 / 7 | 223.7 s | 226.4 s | 226.36 s | incomplete |
| `boltons-1c2db4664d` | boltons | ❌ miss | ✅ catch | ✅ catch | 1 / 2 | 147.6 s | 148.9 s | 148.89 s | completed |
| `boltons-2ecf547be0` | boltons | ❌ miss | ✅ catch | ❌ miss | 0 / 0 | — | — | 72.81 s | error |
