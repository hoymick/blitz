# ⚔️ Race mode

Switch on **⚔️ Race** in `/app` and Blitz runs the same fix job twice at the same time:

- **⚡ Blitz swarm:** N agents per missed bug, all calls in parallel through Nexus Auto, and
  parallel verification and re-scoring.
- **🐢 Baseline:** one agent, one AI call at a time, then sequential verification and re-scoring.

Both lanes get two big live timers and verified-test counters. When both finish, the verdict
*"Blitz was X.X× faster"* is computed from the server's own timings.

Measured (sandboxed web server, swarm 5):

| Example | Blitz swarm | Baseline | Verified (both) | Speed-up |
|---|---|---|---|---|
| Voting age (5 missed) | 56.4s | 105.6s | 5/5 | **1.9×** |
| Password checker (8 missed, backend run) | 49.9s | 94.7s | 8/8 | **1.9×** |
| Password checker (8 missed, sandboxed recording) | 78.6s | 136.5s | 8/8 | **1.7×** |
| Password checker (13 missed, the current live-demo race, no sandbox) | 32.8s | 110.6s | 13/13 | **3.4×** |

To be honest about the comparison: both lanes use Nexus Auto, because this key's plan can't call a
"non-Ultra-fast" model directly. The race measures what parallel agents plus parallel
verification buy over one sequential agent. The swarm also makes 5× the AI calls (25 vs 5) to
pick the simplest verified test. With both lanes sharing one machine, the speed-up is lower than
the swarm's own call parallelism (4.6–12×).


---
[← Back to the README](../README.md)
