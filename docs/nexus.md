# How Blitz uses Fireworks Nexus: Open + closed

Blitz is entered in the **Indie track · Nexus Auto, Open + closed**. There are two parts, and
both are shown with real numbers.

## Build: open + closed via `nexus claude`

Blitz was built by Claude Code routed through Nexus (`nexus claude on`, `Provider: Fireworks`,
`Model: auto`; see [nexus-usage.txt](nexus-usage.txt) for the raw `nexus claude usage` /
`nexus claude status` output). In this build session, **closed and open models both did work**:

| Model (from `nexus claude usage`) | Family | Calls | Input | Cache read | Output |
|---|---|---|---|---|---|
| `claude-opus-5-5` | closed (Claude Opus, via the builder's Claude subscription) | 778 (75.8%) | 1,589 | 368,433,805 | 844,933 |
| `deepseek-v4p1-flash-1214-ultrafast` | open (DeepSeek, via Nexus) | 127 (12.4%) | 225,616 | 87,053,342 | 122,252 |
| `deepseek-v4p1-flash-1017-ultrafast` | open (DeepSeek, via Nexus) | 59 (5.8%) | 428,517 | 9,279,250 | 51,496 |
| `glm-5p3` | open (GLM, via Nexus) | 62 (6.0%) | 155,232 | 5,605,498 | 74,197 |
| **Total** | | **1,026** | **810,954** | **470,371,895** | **1,092,878** |

So **778 of 1,026 calls (76%) were closed Claude Opus**, for the heavy planning and coding, and
**248 (24%) were open-weight models** (DeepSeek Ultra-fast, GLM) served through Nexus. The usage
tool couldn't price `deepseek-v4p1-flash-1214-ultrafast`, so it shows no total cost. That's why
`nexus claude usage --plain` shows n/a for the total.

## Runtime: open Ultra-fast via Nexus Auto

The product itself never calls a closed model. Every AI call goes to Fireworks
(`base_url=https://api.fireworks.ai/inference/v1`, the `openai` package) with `model="auto"`.
Nexus Auto picks the model for each call, and Blitz records the model that actually answered
(from the response), plus ms, tokens and tok/s.

| Step (Nexus panel group) | What's asked | Calls |
|---|---|---|
| `smart mutants` | up to 6 realistic bugs as strict JSON `[{line, before, after, why}]` | 1 per file |
| `swarm` | one `test_blitz_N…` function + a reason, from one of 5 angles at its own temperature | N per missed mutant, all in parallel |
| `equivalence` | "can any input tell these apart?" → JSON verdict + a distinguishing call, which Blitz executes | 1 per unfixed survivor |

Models that answered at runtime, from the `model` field of each response:

- **Benchmark runs** ([results.md](../benchmarks/results.md), per-project JSON in
  [benchmarks/results/](../benchmarks/results/)): `deepseek-v4p1-flash-1017-ultrafast`,
  `deepseek-v4p1-flash-1214-ultrafast`, `glm-5p3`, `glm-5p3-flash`, `kimi-k3p1-pro-ultrafast`. All
  are open-weight models. Most swarm calls were answered by an Ultra-fast DeepSeek model.
- **The recorded demo replays:** 60 of 60 swarm calls on the Password checker were answered by
  `deepseek-v4p1-flash-1214-ultrafast` (an Ultra-fast DeepSeek model).
- **The measured comparison** ([nexus-compare.json](nexus-compare.json)): Auto answered with
  `deepseek-v4p1-flash-1214-ultrafast`; `firerouter` with `deepseek-v4p1-flash-1214` and `glm-5p3`.

Other runtime facts:
- **Parallel by design.** Up to 24 calls are in flight at once (a global semaphore), and 429/5xx
  errors back off and retry. Measured on the Password checker: **55 swarm calls in 18.8s**, i.e.
  226.7s of summed call time in 18.8s of wall-clock (parallel fan-out), p50 2.4s, p95 10.9s (an
  example written for Blitz).
- **"⚡ Ultra-fast first"** (CLI `--ultrafast` only; removed from the UI) requests
  `accounts/fireworks/routers/deepseek-v4p1-flash-1017-ultrafast` directly. Our key's plan answers
  403 for that id, so Blitz falls back to `auto` by itself and says so.
- **Usage caps.** If the plan's usage cap is hit, Blitz stops retrying and shows "Fireworks usage cap
  reached (resets …)". Mutation testing keeps working without AI.

## Nexus stats bar (live, replay and the local app)

Every Blitz page that makes or replays AI calls shows one bar above the results:
**tokens** · **time to first token** (median, ms) · **decode speed** (median tok/s after the first
token) · **est. cost** ($, from published per-token rates: GLM 5.3 $1.40 / $4.40, DeepSeek V4.1 Flash
$0.30 / $1.20 per M in / out; other models counted as unpriced) · **swarm wall-clock vs summed call
time** ("8 calls · 9.4 s together vs 41.2 s one-by-one") · **verify time** (both test runs of every
candidate, with the runtime that ran them: MicroPython, Pyodide or pytest) · **served model(s)** (the
`model` field of each response, i.e. what Nexus actually served).

- Live values update as each call finishes. Time to first token comes from streamed replies: the
  local app streams (`ai.STREAM`, on when the server starts), the live page streams with your own
  key in the browser, and the demo-key edge function streams and measures it next to Fireworks.
- The replay page shows the recorded run's values, labelled "recorded run"; those recordings
  predate streaming, so time to first token, decode speed and verify time show "–" there rather
  than an estimate.

## Live telemetry from one real run

[docs/nexus-telemetry.json](nexus-telemetry.json) is one real run of the Voting age example
(smart mutants + swarm 3, `model="auto"`): every call with the model that answered (response
`model` field), latency, tokens and tokens/s. The app and the live page show the same data live
in their Nexus panel: calls in flight, served model per call, latency, tokens/s, and wall-clock
vs summed call time. This recording predates streaming, so it has no time to first token; the
stats bar (below) measures it on streamed calls now.

| Calls | Models that answered | Wall-clock vs summed call time | Fan-out | p50 / p95 latency | Verified tests | Score |
|---|---|---|---|---|---|---|
| 12 | `deepseek-v4p1-flash-1214-ultrafast` ×9, `glm-5p3-flash` ×2, `glm-5p3` ×1 | 7.9 s vs 41.6 s | 5.3× | 3.6 s / 5.6 s | 4 | 57% → 93% |

**Tier ablation, same job (Password checker, 8 missed bugs):** Nexus Auto **12.8 s** (p50 4.8 s,
answered by Ultra-fast DeepSeek) vs the standard `firerouter` route 17.6 s (p50 8.6 s, mostly the
non-Ultra-fast DeepSeek). The explicit Ultra-fast router id returns 403 on this key's plan (probed),
so `auto` is the way to reach Ultra-fast models here. Raw: [nexus-compare.json](nexus-compare.json).

**Read this comparison for what it shows, not more:** the swarm's advantage here is wall-clock
fan-out (Password: 12.8 s vs 38.7 s one at a time, for 3× the calls). It did **not** verify more
bugs — the single agent verified the same 8/8 and 2/2 — and the single agent's first verified test
came sooner on both jobs (3.2 s vs 7.1 s; 10.3 s vs 11.2 s); on the 2-bug hero job the single agent
also finished sooner (41.7 s vs 48.4 s).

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
