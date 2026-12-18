# Historical regression evidence — per case

Generated from the frozen case list (`benchmarks/regressions.json`) and the saved raw results (`benchmarks/regressions_results.json`) by `benchmarks/evidence.py`. Nothing here is re-run or edited by hand.

A catch = the generated test fails with an assertion on the buggy commit and passes on the fixed commit. Unique bugs caught = cases with at least one catching test; distinct tests are counted separately. Blitz's 26 catching tests across the 10 cases are distinct verified tests (deduplicated by body within a case); one-shot produces one test per case.

## Summary

| Arm | Unique bugs caught | Distinct catching tests | End-to-end p50 | Errors |
|---|---|---|---|---|
| Existing tests (no AI) | 0/10 | 0 | 1.8 s | 0 |
| One-shot Nexus Auto (1 call) | 8/10 | 8 | 18.0 s | 0 |
| Blitz (hybrid fast path) | 10/10 | 26 | 72.1 s | 0 |

## Per case

| Case | Repo | Buggy commit | Fixed commit | Existing tests | One-shot | Blitz | Blitz tests caught / verified | Blitz run / first catch / e2e | Outcomes & saved tests to replay |
|---|---|---|---|---|---|---|---|---|---|
| `more-itertools-1f0053e0d9` | more-itertools | `c3bad73b83` | `1f0053e0d9` | missed (23.92 s) | missed (40.61 s) | caught | 1 / 1 | 78.3 / 43.6 / 79.66 s | one-shot missed; regression pass verified. Replay (Blitz catching tests): `regression` |
| `more-itertools-7807902599` | more-itertools | `e3f79f4fde` | `7807902599` | missed (23.78 s) | caught (23.84 s) | caught | 4 / 8 | 154.9 / 3.5 / 159.41 s | regression pass verified. Replay (Blitz catching tests): `1`, `2`, `11`, `regression`; not catching: 3, 5, 6, 14 |
| `more-itertools-9b2f584333` | more-itertools | `b891e1ff2f` | `9b2f584333` | missed (15.08 s) | caught (25.19 s) | caught | 1 / 2 | 177.3 / 8.4 / 178.57 s | regression pass verified. Replay (Blitz catching tests): `regression`; not catching: 6 |
| `more-itertools-fbd55137fe` | more-itertools | `4aeb4338ae` | `fbd55137fe` | missed (46.78 s) | caught (8.21 s) | caught | 2 / 2 | 63.6 / 3.0 / 64.56 s | regression pass verified. Replay (Blitz catching tests): `0`, `regression` |
| `toolz-d2eba0374a` | toolz | `55ce42dc3b` | `d2eba0374a` | missed (1.93 s) | caught (5.13 s) | caught | 3 / 4 | 29.1 / 2.9 / 31.71 s | regression pass verified. Replay (Blitz catching tests): `2`, `4`, `regression`; not catching: 3 |
| `toolz-5a7e078c94` | toolz | `1fb2b9f1b6` | `5a7e078c94` | missed (1.62 s) | caught (35.04 s) | caught | 3 / 8 | 55.0 / 4.3 / 57.62 s | regression pass verified. Replay (Blitz catching tests): `4`, `5`, `regression`; not catching: 0, 1, 2, 3, 7 |
| `boltons-76e92098de` | boltons | `2873144dc5` | `76e92098de` | missed (0.95 s) | missed (8.21 s) | caught | 2 / 2 | 82.0 / 5.7 / 82.93 s | one-shot missed; regression pass verified. Replay (Blitz catching tests): `0`, `regression` |
| `boltons-8a49b74eb9` | boltons | `1c2db4664d` | `8a49b74eb9` | missed (1.06 s) | caught (96.85 s) | caught | 3 / 4 | 86.7 / 4.7 / 88.39 s | regression pass verified. Replay (Blitz catching tests): `0`, `2`, `regression`; not catching: 3 |
| `boltons-1c2db4664d` | boltons | `fe1ce8bcc4` | `1c2db4664d` | missed (0.93 s) | caught (8.16 s) | caught | 3 / 3 | 28.2 / 3.6 / 29.16 s | regression pass verified. Replay (Blitz catching tests): `0`, `1`, `regression` |
| `boltons-2ecf547be0` | boltons | `69a1214879` | `2ecf547be0` | missed (0.66 s) | caught (12.13 s) | caught | 4 / 7 | 51.3 / 5.0 / 53.76 s | regression pass verified. Replay (Blitz catching tests): `0`, `1`, `4`, `regression`; not catching: 2, 3, 5 |

Notes:
- **Replay ids** are the saved test ids accepted by `benchmarks/replay_case.py --case <id> --test-id <t>`.
- **Blitz run / first catch / e2e**: the Blitz PR check run time, the time until the first catching test was published, and the end-to-end benchmark time (run + checking every generated test on the buggy and fixed commits).
- **Not catching** tests are verified tests that pass on both the buggy and fixed commit (recorded pytest output `1 passed` on both); they are not counted as catches.
- Cases with no saved result: none.
