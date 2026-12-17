# BLITZ_CATEGORY — state our category and show the open + closed split (honestly)

Do this AFTER BLITZ_ROUND3.md, BLITZ_REDESIGN.md and BLITZ_RUST.md are finished.
Small job: docs + one site section. No new product features.

## Why
Blitz is entered as **Indie track · Nexus Auto, Open + closed**.
An outside review could not tell our category from the repo, and docs/nexus.md currently
reads as if closed models were never used. The winning rival in this category proves its
split with logs (closed planner, open fast workers). We must do the same, with REAL numbers only.

## The true story (do not exaggerate)
- **Build time (closed + open):** Blitz was built with Claude Code routed through Nexus
  (`nexus claude on`). The heavy planning/coding ran on Claude Opus (closed, via the builder's
  own Claude subscription); Nexus Auto also routed some work to open models.
- **Run time (open, Ultra-fast):** the product itself (smart mutants, judging, test-writing
  swarm) calls Nexus Auto (`model:"auto"`) and is served by open-weight Ultra-fast DeepSeek
  (see benchmarks/results and docs/nexus-compare.json for served model ids).
- Never claim Blitz calls closed models at runtime unless code actually does it.

## Tasks
1. **Get real usage numbers.** Run `nexus claude usage` (and `nexus claude status`) and record
   tokens/requests per model family (closed vs open) for this build. If the CLI can't break it
   down, write "see Nexus dashboard screenshot (submitted privately)" — DO NOT invent numbers.
   Save raw output to `docs/nexus-usage.txt` after removing any account ids, emails, keys or tokens.
2. **README:** near the top add one line: `Indie track · Nexus Auto (Open + closed)`.
   Add a 4–6 line "How Blitz uses Nexus" block: closed Opus builds/plans, open Ultra-fast
   models run the swarm; link docs/nexus.md and docs/nexus-compare.json.
3. **docs/nexus.md:** rewrite the model section into two clear parts, "Build: open + closed
   via `nexus claude`" and "Runtime: open Ultra-fast via Nexus Auto", with the real numbers
   from task 1 and the measured comparison from docs/nexus-compare.json
   (e.g. parallel swarm vs 1 agent: first verified test time, total time, score before→after,
   served model ids). Remove/replace wording that suggests closed models were never used.
4. **Site:** in the "How Nexus is used" section, show the same two-part split as a small
   diagram or two cards (Build: closed + open · Runtime: open Ultra-fast), with only the real numbers.
5. Run the test suite, commit ("Category: Indie · Open + closed, show the model split"), push,
   and redeploy the site the same way as before.

## Rules
- No fabricated numbers. Every number must come from a file or command output in this repo.
- Never print or commit `.env`, keys or account tokens.
