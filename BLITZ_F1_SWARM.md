# Blitz — Feature: Ultra-fast Swarm (best-of-N test writing) + honest scoring

Keep everything working. Run Blitz's own tests (.venv/bin/pytest tests) and the full
example flow before each commit. Never commit .env.

## A. Swarm test writing (commit: "Swarm: best-of-N verified tests")
1. For each missed mutant, launch N parallel AI attempts (default N=5, UI slider 1–8),
   all through Nexus Auto (model "auto"). Vary each attempt slightly (temperature 0.2–0.9
   and a different "angle" hint: boundary value / exact equality / error case / minimal
   input / property-style).
2. Verify EVERY candidate with the existing two-way check (passes on original, fails on
   the mutant). Run verifications in parallel.
3. Pick the winner among verified candidates by: fewest lines, fewest asserts needed,
   no randomness/time/network use, clear test name. Keep the losers for display.
4. UI: on each missed card, show a mini "race": N lanes filling in live, each ending
   ✅ verified / ❌ failed, with model + ms per lane; the winner gets a 🏆 badge.
   Header shows "Swarm: 5 agents × 14 bugs = 70 attempts in 9.8s".
5. Cap total parallel AI calls (e.g. 24) with a semaphore; handle 429s with backoff.

## B. Speed routing (commit: "Speed: route by job")
1. Measure each call. In the Nexus panel group calls by step and show tok/s and p50/p95 ms.
2. Add a settings switch "⚡ Ultra-fast first": when on, the swarm and test-writing calls
   use model id "accounts/fireworks/routers/deepseek-v4p1-flash-1017-ultrafast" if it is
   available for this key; smart-mutant generation stays on "auto". If the explicit model
   errors (not allowed on this plan), fall back to "auto" automatically and show a small
   note. Record which model actually answered (from the response).
3. Show wall-clock for each phase and the total, and a "speedup" line comparing the swarm's
   wall-clock to the sum of its call times (parallelism gain), using real measurements.

## C. Equivalent-mutant detection (commit: "Honest score: equivalent mutants")
1. For each mutant that survives AND for which the swarm found no verified test, ask the
   AI (auto) whether the mutant is equivalent (behaves identically for all inputs), with a
   short justification and, if NOT equivalent, a concrete input that should distinguish it.
2. If the AI gives a distinguishing input, try it: run original vs mutant on that input in
   a subprocess; if outputs differ, it's NOT equivalent (mark "uncovered — needs a test").
   If the AI says equivalent and no distinguishing input is found, mark "likely equivalent".
3. Score shows both: raw mutation score and "adjusted score" excluding likely-equivalent
   mutants, with a tooltip explaining. Cards get an "≡ likely equivalent" badge.

## D. Breaking-input explainer (commit: "Explain: breaking inputs")
For each fixed mutant, show "Breaking input: cart_total([...]) → original 34.16, bug 37.62"
by actually running original vs mutant on the input used in the winning test (extract the
call from the test via ast; if extraction fails, skip quietly).

## Done
Restart the server; give me the URL and a summary of measured numbers on the
"Password checker" example (attempts, verified count, wall-clock per phase).
