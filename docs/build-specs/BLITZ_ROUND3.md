# Blitz — Round 3: lock in first place (from an independent judge review, Dec 15)
Judge verdict: #1 of 31 (8.0) but close (#2 7.9). Biggest weakness: SPRAWL and claims that
blur. Do NOT add new features in this round. Do the parts in order; same rules as before
(tests + web flow after every part, commit, BUILD_LOG.md, push, never expose .env, probe
the usage cap before AI-heavy steps). Commit messages must be meaningful; put build-log
hash updates in the same commit as the change (no separate "Build log: hash" commits).

## 1. Focus the story (commit: "Focus: one hero flow")
- README rewrite, max ~150 lines on the front page: one-line pitch → who it's for → the
  hero flow (Check → Fix → proven tests) with ONE screenshot → "How Nexus is used" (short,
  concrete) → one measured result table → Quickstart (web live demo, local app, CLI) →
  links to docs. Move everything else (VS Code, MCP/agents, PR bot details, race, sandbox,
  badge, fine-tune notes, security mode, TS, API) into docs/ pages, linked from a short
  "Also works in…" list.
- Landing page: same order; keep the extra surfaces as one compact row of links, not sections.

## 2. Fix over-claims (commit: "Claims: precise wording")
- Every speedup figure says what it measures: "parallel fan-out: N calls in Xs vs Ys sum of
  call times". Race mode = "swarm + parallel vs one-at-a-time", not "Ultra-fast vs standard".
- "Ultra-fast first": the explicit Ultra-fast model id returns 403 on this Nexus plan. Remove
  the toggle from the UI (Nexus Auto already routes swarm calls to the Ultra-fast DeepSeek
  model, show that from the recorded `model` field instead). Keep the fallback code.
- Label built-in examples (fintech, cart, …) as "examples written for Blitz" wherever their
  numbers appear. Benchmarks: state `--max-mutants 25` sampling and the seed.
- Search README, landing, docs, replays text for any number without a source run and fix it.

## 3. Measured user value (commit: "Proof: hero run on a real AI-written change")
- Pick a real public Python repo with tests (e.g. github.com/jeffmaine/fastapi-book-project,
  pinned commit). Make a realistic small change written by a coding agent (record the exact
  prompt), with the agent's own tests passing. Run Blitz on that diff: score before,
  verified tests added, score after, wall-clock per phase, models used. Save the full real
  output to docs/hero-run.md (+ JSON). This is the README's headline story.
- Human baseline: do NOT invent one. Add a script/instructions in docs/hero-run.md for the
  builder to time themselves writing the same tests by hand once; leave a clearly marked
  placeholder "Human baseline: not yet measured" until they provide a number.

## 4. Verifiable (commit: "CI: Blitz tests itself on every push")
- `.github/workflows/ci.yml`: runs Blitz's own test suite (no API key needed: AI paths use
  stubs) on push and PR; add the status badge to README. Make sure it passes on GitHub.
- Benchmarks reproducible: fixed seed for mutant sampling and swarm angle order; a
  `benchmarks/README.md` with the exact commands.

## 5. Nexus with data (commit: "Nexus: auto vs fixed-model comparison")
- Script `benchmarks/nexus_compare.py`: the same fix job (password checker + the hero run)
  3 ways: (a) Nexus Auto + swarm, (b) Nexus Auto, swarm=1 sequential, (c) any other model
  route this key CAN call (if none besides auto, say so and compare (a) vs (b) only). Measure:
  time to first verified test, total wall-clock, verified tests / attempts, p50/p95 call ms,
  models that actually answered (from the response). Table in docs/nexus.md, headline line
  in README. Real numbers only; state what each mode means.

## 6. Demo key for judges (commit: "Live: capped demo AI for bundled examples")
- Cloudflare Pages Function `/api/demo-ai` that forwards ONLY prompts built from the
  bundled examples (server rebuilds the prompt from an example id + mutant id; it never
  forwards arbitrary user text) to Fireworks with model "auto", using a secret
  FIREWORKS_DEMO_KEY set in Cloudflare (NOT in the repo). Limits: per-IP 5 calls/10 min,
  global 300 calls/day (counter in a KV namespace or Durable Object; create via wrangler,
  ask me before anything paid), max tokens per call, kill switch env var DEMO_AI_ENABLED.
- live.html: for bundled examples, "Write missing tests" works without a key (labelled
  "demo key, capped"); custom code still needs the visitor's own key. Show Pyodide load
  progress. When the cap is hit, a friendly message + "run it locally" link.
- STOP and tell me the exact steps to add FIREWORKS_DEMO_KEY as a Cloudflare secret
  (I'll do it myself); don't block on it — ship with the feature disabled until the secret
  exists, then verify it once I confirm.

## 7. FINAL
Re-record replays (wording fixes), rebuild site, redeploy, push. Print the new README's
first 40 lines and the measured numbers from parts 3 and 5.
