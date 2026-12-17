# ⚔️ Race mode: swarm + parallel vs one-at-a-time

Switch on **⚔️ Race** in `/app` and Blitz runs the same fix job twice at the same time:

- **⚡ Blitz swarm:** N agents per missed bug, all calls in parallel through Nexus Auto, and
  parallel verification and re-scoring.
- **🐢 Baseline:** one agent, one AI call at a time, then sequential verification and re-scoring.

Both lanes get two big live timers and verified-test counters. When both finish, the verdict
*"Swarm + parallel finished X.X× sooner than one-at-a-time"* is the ratio of the two lanes' wall-clock times, measured by the server.

Measured on examples written for Blitz (swarm 5); the last column is one-at-a-time wall-clock ÷ swarm + parallel wall-clock:

| Example (written for Blitz) | Swarm + parallel | One at a time | Verified (both) | Wall-clock ratio |
|---|---|---|---|---|
| Voting age (5 missed) | 56.4s | 105.6s | 5/5 | **1.9×** |
| Password checker (8 missed, backend run) | 49.9s | 94.7s | 8/8 | **1.9×** |
| Password checker (8 missed, sandboxed recording) | 78.6s | 136.5s | 8/8 | **1.7×** |
| Password checker (13 missed, an earlier live-demo race, no sandbox) | 32.8s | 110.6s | 13/13 | **3.4×** |
| Password checker (12 missed, the current live-demo race, no sandbox) | 29.3s | 77.0s | 12/12 | **2.6×** |

To be honest about the comparison: both lanes use Nexus Auto, because this key's plan can't call a
"non-Ultra-fast" model directly. The race measures what parallel agents plus parallel
verification buy over one sequential agent. The swarm also makes 5× the AI calls (25 vs 5) to
pick the simplest verified test. With both lanes sharing one machine, the speed-up is lower than
the swarm's own call fan-out (e.g. Password checker, swarm alone: 226.7 s of summed call time in 18.8 s of wall-clock).


---
[← Back to the README](../README.md)
