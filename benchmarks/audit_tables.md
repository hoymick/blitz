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

