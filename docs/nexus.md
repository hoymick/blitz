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


---
[← Back to the README](../README.md)
