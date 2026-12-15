# Blitz — build log

Running log for the BLITZ_ALL.md plan. Numbers are real measurements from the
runs described; commit hashes are filled in as each part lands.

## Task 1 — Deploy (BLITZ_DEPLOY.md)

| Part | What changed | Measured | Commit |
|---|---|---|---|
| Replays + static site + screenshots + Cloudflare | `scripts/record_replays.py`, `scripts/build_site.py`, `site/`, `docs/*.png`, Pages project `blitz-tests` | 4 replays: cart 50→100% (10 tests), vote 50→100% (7), password 28→100% (13), bank 47→100% (8) | d59c9e7 |

## Task 2 — Swarm + honest score (BLITZ_F1_SWARM.md)

Parts A–D share one fix pipeline (`fixer.fix_flow`), so they landed in one commit
instead of four (see the commit message for the per-part breakdown).

| Part | What changed | Measured |
|---|---|---|
| Security (rule) | `runner.safe_env()` — every user-code subprocess gets a whitelisted env; `FIREWORKS_API_KEY` / `GITHUB_TOKEN` etc. never reach user code (test added) | — |
| A. Swarm | N lanes per missed mutant (temperature 0.2→0.9, 5 angle hints), every candidate verified, simplest deterministic test wins; global cap of 24 concurrent AI calls; backoff on 429/5xx; UI race lanes + 🏆 | Password checker, N=5: 11 bugs × 5 = **55 attempts in 18.8s**, 54/55 candidates verified, 39% → **100%** |
| B. Speed routing | `ai.chat(model=…)`; "⚡ Ultra-fast first" asks for `accounts/fireworks/routers/deepseek-v4p1-flash-1017-ultrafast` and falls back to `auto` on error. This key's plan returns **403** for that id ("plan includes the Nexus router … and Claude and GPT models"), so it falls back; Nexus `auto` itself routed swarm calls to `deepseek-v4p1-flash-1017-ultrafast`. Nexus panel groups calls by step with p50/p95 ms and tok/s; phase wall-clock + parallelism speedup | Password: swarm p50 2372 ms, p95 10897 ms; 226.7s of calls in 18.8s = **12.1× speedup**; phases: smart 13.8s · run 3.1s · swarm 18.8s · explain 0.5s · re-score 3.3s |
| C. Equivalent mutants | AI equivalence check for survivors with no verified test; a proposed distinguishing input is *executed* on original vs mutant (running beats the AI's claim); raw + adjusted score; ≡ badge. Found and fixed: the swarm "caught" an unused-local mutant with bytecode/frame introspection (`__code__.co_consts`, `sys.settrace`, `sys._getframe().f_locals`) — such tests are now rejected as not behavioural | `debug_level = 3 → 4` (unused): raw 67%, **adjusted 100%**, verdict "likely equivalent" |
| D. Breaking inputs | Winning test's call extracted via `ast` (literals inlined, `pytest.raises` handled), run on original vs mutant | Password: 11/11 fixed cards show one, e.g. `password_ok('Abcdefg1') → original True, bug False` |

Commit: 85a90b7 (F1 A–D).
