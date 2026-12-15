# Blitz — Level 3: make it submission-grade

Levels 1–2 work (mutants, pytest, AI-written verified tests via Nexus Auto, Nexus panel).
Do the parts below IN ORDER. After each part: run Blitz's own tests, check the example
flow still works end to end, and git commit with the part name. Never commit .env.
Keep everything working at every step. If a part gets risky, finish what works and commit.

## Part A — Correct, visible speed (commit: "Part A: live streaming + real timing")
1. Stream results live with Server-Sent Events:
   - `GET/POST` streaming endpoint for runs: each mutant card appears/updates the moment its
     pytest result is known (pending -> caught/missed/timeout).
   - Streaming for the fix step: each missed card goes "writing test…" -> "verifying…" ->
     "verified ✅" / "couldn't verify" live.
2. Timing must be WALL-CLOCK (calls run in parallel). Show:
   - "Mutation run: X.Xs for N mutants" and "AI fix: X.Xs for K tests (in parallel)".
   - Per AI call: model used, ms, tokens, and output tokens/second.
   - A live elapsed-time counter while running.
3. Keep the old JSON endpoints working too.

## Part B — Smarter mutants with AI (commit: "Part B: AI smart mutants")
1. Optional toggle "🧠 Smart mutants (AI)" (default ON when FIREWORKS_API_KEY exists).
2. Via Nexus Auto (model "auto"), ask for up to 6 extra REALISTIC bugs a developer might write
   that the AST rules don't cover (off-by-one in ranges/slices, wrong variable, swapped
   arguments, missing edge case like empty list, wrong default). Return strict JSON:
   [{line, before, after, why}] where `after` replaces exactly one full line.
3. Apply each, discard ones that don't parse, are identical, or duplicate an AST mutant.
4. Mark these cards with a "🧠 AI" badge and show `why`. They go through the same pytest
   judging and the same fix flow.
5. Record these AI calls in the Nexus panel (step "smart mutants").

## Part C — Great examples (commit: "Part C: demo examples")
Replace the single "Load example" button with an example picker (dropdown) with 4 examples.
Each must have tests that PASS on the original code but are weak in realistic ways:
1. "Voting age" (the current one).
2. "Shopping cart": subtotal, a discount over a threshold, free shipping over an amount,
   tax rounding. Tests check only one happy-path cart.
3. "Password checker": min length, needs digit, needs uppercase, rejects common passwords.
   Tests check one strong and one obviously weak password.
4. "Bank account": deposit, withdraw with insufficient-funds error, transfer, daily limit.
   Tests miss the exact-limit and exact-balance cases.
Verify each example: original tests pass, several mutants are missed, and the AI fix raises
the score. Default selection: "Shopping cart".

## Part D — Design polish (commit: "Part D: UI polish")
- Dark theme, clean layout, ⚡ Blitz logo + tagline "Hundreds of bug checks in seconds."
- Code editors with line numbers and monospace font (a lightweight CDN editor like CodeMirror 6
  via esm.sh is OK; fall back to textarea if it fails to load).
- Header stats row: big score with before→after animation, counts of caught/missed/fixed,
  wall-clock time.
- Mutant grid: cards animate in, color-coded (green caught, red missed, purple fixed),
  filter chips (All / Missed / Fixed / AI).
- Clicking a card highlights the mutated line in the code editor.
- Nexus panel styled as a clear table with model badges; a small bar chart of time per call.
- "Copy all new tests" and "Download report" (a standalone HTML report of the run: score
  before/after, each mutant, new tests, Nexus calls).
- Friendly empty/error states. Works at 1280px and on a laptop screen.

## Part E — Quality + docs (commit: "Part E: tests + docs")
- Add pytest tests for Blitz itself in tests/ (mutator: each operator produces correct mutants;
  runner: pass/fail/timeout; fixer: verification logic with a stubbed AI client).
  All must pass with `.venv/bin/pytest tests`.
- Safety: user code runs in a temp dir with a timeout; also limit code+tests size to 50 KB
  and mutants to 60 per run. Show a note "Runs your code locally — only use code you trust."
- README.md rewrite: what Blitz is, the problem (AI writes code faster than tests can keep up),
  how it works (diagram in text), how Nexus Auto is used at runtime (models per step, parallel
  calls, Ultra-fast), how to run, how to set FIREWORKS_API_KEY, screenshots section placeholder,
  limitations, and "Built during the Fireworks Ultra-fast Buildathon (Dec 14–20, 2026) with
  Claude Code routed through Fireworks Nexus."

When all parts are done: restart the server, tell me the URL, and give a short summary of what
changed per part.
