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

