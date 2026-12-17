# Blitz — Next plan (BLITZ_ALL.md is complete)
Do these in order, without stopping between tasks (only stop for logins/secrets/costs).
Same rules as BLITZ_ALL.md: tests + web flow after every part, commit, update
BUILD_LOG.md, push after each task, never expose .env.

IMPORTANT — usage cap: the Nexus plan has a rolling 5-hour usage cap that the benchmarks
already hit once. Before any big AI-heavy step, do a tiny probe call; if the cap is hit,
work on non-AI parts first and retry AI parts later. Keep swarm at 3 for bulk runs.

1. DOGFOOD (commit: "Dogfood: Blitz tests itself"): Blitz's own badge is 28% (measured).
   Run Blitz on its own core modules (mutator, stats, badge, smart_mutants with a stubbed
   AI client, runner) with --fix, review every generated test for quality (behavioural,
   deterministic, readable), keep the good ones in tests/, then re-measure and update
   blitz-badge.json + README with the real before→after numbers ("Blitz raised its own
   mutation score from 28% to X% by writing N verified tests for itself").
2. BLITZ_F5_AGENTS.md  — MCP server + coding-agent hooks + real agent demo
3. BLITZ_F4_FINETUNE.md — self-trained test-writer model (STOP if it would cost money)
4. FINAL: re-record replays, rebuild site/, redeploy Cloudflare Pages, update README,
   push to GitHub.
