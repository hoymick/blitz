# How Fireworks Nexus Auto is used

Every AI call goes through Fireworks (`base_url=https://api.fireworks.ai/inference/v1`, the
`openai` package) with `model="auto"`. Nexus Auto picks the model for each call, and Blitz records
the model that actually answered (from the response), plus ms, tokens and tok/s.

| Step (Nexus panel group) | What's asked | Calls |
|---|---|---|
| `smart mutants` | up to 6 realistic bugs as strict JSON `[{line, before, after, why}]` | 1 per file |
| `swarm` | one `test_blitz_N…` function + a reason, from one of 5 angles at its own temperature | N per missed mutant, all in parallel |
| `equivalence` | "can any input tell these apart?" → JSON verdict + a distinguishing call, which Blitz executes | 1 per unfixed survivor |

- **Parallel by design.** Up to 24 calls are in flight at once (a global semaphore), and 429/5xx
  errors back off and retry. Measured on the Password checker: **55 swarm calls in 18.8s**, i.e.
  226.7s of summed call time in 18.8s of wall-clock (parallel fan-out), p50 2.4s, p95 10.9s (an example written for Blitz).
- **Routing.** Nexus Auto sent swarm calls mostly to `deepseek-v4p1-flash-1017-ultrafast`, and others
  to `glm-5p3` / `glm-5p3-flash` / `kimi-k3p1-pro-ultrafast`, sometimes all within one fix job.
- **"⚡ Ultra-fast first"** requests `accounts/fireworks/routers/deepseek-v4p1-flash-1017-ultrafast`
  directly. Our key's plan answers 403 for that id, so Blitz falls back to `auto` by itself and says
  so in the swarm line.
- **Usage caps.** If the plan's usage cap is hit, Blitz stops retrying and shows "Fireworks usage cap
  reached (resets …)". Mutation testing keeps working without AI.

## Nexus Auto vs other routes: measured

`benchmarks/nexus_compare.py` (2026-12-15; raw data: [nexus-compare.json](nexus-compare.json)) runs
the **same fix job three ways**. Each job's mutation run happens once, so all three modes fix the
same missed mutants.

- **(a)** `model="auto"`, swarm 3, all calls and verifications in parallel (Blitz's default path).
- **(b)** `model="auto"`, 1 agent, one call and one verification at a time.
- **(c)** `model="firerouter"`, swarm 3, parallel. This is the only other route this key can call.
  The Nexus plan serves the routers (`auto` / `nexus` / `firerouter`). Fixed model ids such as
  `accounts/fireworks/models/glm-5p3-flash` return **403**, and Claude / GPT models need your own
  provider credentials (probed 2026-12-15). `nexus` answered with the same model as `auto`,
  so it isn't a separate mode.

| Job | Mode | First verified test | Total wall-clock | Verified / attempts | Call p50 / p95 | Summed call time | Score | Models that answered (response `model`) |
|---|---|---|---|---|---|---|---|---|
| Password checker | (a) Nexus Auto · swarm 3 · parallel | 7.1 s | **12.8 s** | 8/8 bugs · 24 calls | 4.8 / 7.3 s | 114.8 s | 31% → 92% | `deepseek-v4p1-flash-1214-ultrafast` ×24 |
| Password checker | (b) Nexus Auto · 1 agent · one at a time | 3.2 s | **38.7 s** | 8/8 bugs · 8 calls | 2.1 / 2.4 s | 15.6 s | 31% → 92% | `deepseek-v4p1-flash-1214-ultrafast` ×8 |
| Password checker | (c) firerouter · swarm 3 · parallel | 10.7 s | **17.6 s** | 8/8 bugs · 24 calls | 8.6 / 12.9 s | 198.0 s | 31% → 92% | `deepseek-v4p1-flash-1214` ×23, `glm-5p3` ×1 |
| Hero run | (a) Nexus Auto · swarm 3 · parallel | 11.2 s | **48.4 s** | 2/2 bugs · 6 calls | 5.1 / 24.3 s | 63.4 s | 89% → 100% | `deepseek-v4p1-flash-1214-ultrafast` ×3, `glm-5p3` ×3 |
| Hero run | (b) Nexus Auto · 1 agent · one at a time | 10.3 s | **41.7 s** | 2/2 bugs · 2 calls | 5.7 / 6.3 s | 11.4 s | 89% → 100% | `deepseek-v4p1-flash-1214-ultrafast` ×1, `glm-5p3` ×1 |
| Hero run | (c) firerouter · swarm 3 · parallel | 15.7 s | **53.0 s** | 2/2 bugs · 6 calls | 9.8 / 25.9 s | 80.4 s | 89% → 100% | `glm-5p3` ×3, `deepseek-v4p1-flash-1214` ×3 |

The two jobs:
- **Password checker:** an example written for Blitz.
- **Hero run:** [docs/hero-run.md](hero-run.md), with `--security`, Docker sandbox, on the changed
  lines only.

**Reading it honestly:**
- **Auto vs firerouter.** Nexus Auto answered with the Ultra-fast DeepSeek model, and its calls
  were faster than `firerouter`'s, which mostly picked the non-Ultra-fast DeepSeek. On the Password
  checker, p50 was 4.8 s vs 8.6 s and the job took 12.8 s vs 17.6 s. On the hero run, 48.4 s vs
  53.0 s.
- **Parallel swarm vs one at a time.** With many bugs (Password, 8), the parallel swarm finished
  3.0× sooner than one agent at a time (12.8 s vs 38.7 s), with the same 8/8 verified.
- **With 2 bugs (hero), one at a time was faster** (41.7 s vs 48.4 s). The sandboxed re-score
  dominates there, and a single call is quicker than calls competing in a burst. That's also why
  one-at-a-time reached the first verified test sooner on the Password checker (3.2 s vs 7.1 s).
- **Cost.** The swarm makes 3× the calls (24 vs 8) to pick the simplest of several verified
  candidates.
- **One run per cell.** The AI parts vary, so treat differences of a few seconds as noise.

---
[← Back to the README](../README.md)
