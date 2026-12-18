# BLITZ_POLISH_FINAL — fixes from 3 independent judges (Dec 18)

Context: three blind judges reviewed ~150 entries by reading code. Blitz ranked #2, #1, #2 overall
and #1 in every judge's Indie · Open+closed ranking and testing cluster. These are the weak spots
they ALL raised. Do them in order. Small, careful changes. No new big features. Real numbers only.

## 1. Make the free demo AI impossible to miss (2 of 3 judges thought a key was required)
- Landing page hero: primary button "Try it free — no key needed" → opens live.html with a bundled
  example preselected and the demo key path active.
- live.html: show a clear badge "Free demo AI: on (N left today)" using GET /api/demo-ai
  (remaining_day / remaining_ip). Only ask for a personal key for custom code.
- README top: same sentence + link.

## 2. One honest speed story (judges found "4.5 s" vs "72 s p50" confusing)
- Everywhere (README, site, docs) state times with their boundary, e.g.
  "first verified test: X s · full run on this example: Y s · real-repo PR check median: Z s".
- Pull numbers only from committed result files; fix any line that mixes boundaries.
- If a quick win exists in the fast path (e.g. stop the swarm early once every surviving mutant has
  a verified test), do it and re-measure; otherwise just make the wording precise.

## 3. Show Nexus at work, live (judges gave "best Nexus use" to entries with per-call telemetry)
- In the app/live page during a swarm, show a small Nexus panel: calls in flight, served model id
  per call, time to first token, tokens/s, and wall-clock vs summed call time (the fan-out win).
- Commit one fresh telemetry file from a real run (served model, latency, tokens per call) and
  link it from docs/nexus.md.
- If cheap: one tier ablation on the same job (Ultra-fast router vs Nexus Auto vs standard),
  committed as JSON, one line in README.

## 4. "Judge in 2 minutes" section at the very top of README
- 3 bullets: try free in browser (link) · replay the 10 real regressions with no key (one command)
  · watch the 3-minute video (placeholder link I will fill).
- Keep README short; move long material into docs/. Do not delete evidence, just move it.

## 5. Say clearly what makes Blitz different (crowded testing category)
- One short "Why Blitz" block: tests are verified both ways (pass on real code, fail on the planted
  bug) · parallel swarm on Ultra-fast · 10/10 real historical regressions vs 8/10 one-shot ·
  Python, TypeScript, Rust · GitHub Action, MCP, VS Code. No claims about other projects.

## 6. Finish
- Run all tests, check the live site pages load, commit, push, redeploy, confirm CI is green.
- Never print or commit .env or keys.
