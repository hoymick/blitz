# How Blitz was built

Blitz was built for the Fireworks Ultra-fast Buildathon (Dec 14–20, 2026). It had **material AI
assistance**. This page says how much, how the work was organised, what was measured, what was
hard, and what is still weak.

## Who did what

- **The builder** chose what to build and in what order, and set the working rules. The rules:
  run the tests and the web flow after every part, commit per part, never commit the API key,
  measure every number, and say so when something doesn't work. The builder wrote each step as a
  task spec, with AI assistance. All 16 specs are kept, unedited, in
  [`docs/build-specs/`](build-specs/).
- **[Claude Code](https://claude.com/claude-code)** (an AI coding agent) wrote nearly all the
  code, tests and docs. It ran every measurement and wrote [`BUILD_LOG.md`](../BUILD_LOG.md) as it
  went: per part, what changed, the measured numbers and the commit hash. Its model calls were
  routed through **Fireworks Nexus Auto**.
- **Blitz itself** uses Fireworks Nexus Auto at runtime, for smart mutants, the test-writing swarm
  and equivalence checks. See [How Nexus Auto is used at runtime](../README.md#how-nexus-auto-is-used-at-runtime).

## Timeline

Everything in this repo was built in **one day**: the commits run from 03:47 to 18:05 on
2026-12-15. That's visible in `git log`, and there is no older history behind it. Each row is a
task spec in `docs/build-specs/`.

| Time | Spec | What landed |
|---|---|---|
| 03:47–04:11 | LEVEL1–3 | mutation engine, pytest per mutant, AI test writing, streaming UI, smart mutants, examples |
| 04:29–05:01 | DESIGN, DEPLOY | landing + workspace design, static replay site on Cloudflare Pages |
| 05:24–08:51 | ALL → F1, F2, F3 | swarm + verification + equivalence + breaking inputs; project/diff mode, CLI, repo mode; GitHub Action PR bot; benchmarks; badge |
| 11:26–12:10 | NEXT → F5, F4 | dogfood (Blitz tests itself); MCP server + Claude Code hook + a real agent demo; fine-tuning researched and stopped (it would cost money) |
| 12:35–16:17 | FINAL_FEATURES | JavaScript/TypeScript (Vitest, Jest), Docker sandbox, race mode, VS Code extension |
| 16:30–18:05 | FIX_PRBOT, JUDGE_FIX, FIX_REPOMODE | PR bot fixes from its first real run; 🛡 security mode; user-story rewrite; repo-mode fixes from a real user run; live in-browser mode |
| after | ROUND3, REDESIGN, RUST, CATEGORY | focus + precise claims + hero run + CI + Nexus comparison + capped demo key; light-theme redesign |

## Measured outcomes

Each of these numbers has a row in `BUILD_LOG.md` with the commit that measured it.

- **Benchmarks** on real open-source projects at pinned commits ([results](../benchmarks/results.md)):

  | Project | Score before → after |
  |---|---|
  | boltons | 66% → 94% |
  | toolz | 89% → 96% |
  | more-itertools | 73% → 79% |
  | unjs/ufo (TypeScript) | 88% → 97% |
  | jeffmaine/fastapi-book-project (from a real user run) | 42% → 92% |

- **Dogfood:** Blitz on its own core went from 47% to 86%. It wrote 40 verified tests; after review
  23 were kept and 3 dropped. Re-measured after the sandbox + security code: 83% (the badge).
- **🛡 Security mode**, fintech example (written for Blitz): Security score 8% → 100% (12/12 security bugs get a
  verified test).
- **A real Claude Code run:** the Blitz Stop hook stopped the agent at 40% on its changed lines,
  and `blitz_fix` took it to 90% (100% adjusted).
- **PR bot** on its own repo (PR #1): the first run failed with a 403 on PR creation. After the
  fix it's a green check with a sticky comment ("0% → 100%").
- **Sandbox:** +0.2–0.4 s per mutant (judging takes 2.1–3.5× as long), with the same scores.
- **Race** (examples written for Blitz): swarm + parallel finished 1.7–3.4× sooner (wall-clock) than one
  agent making one call at a time.
- **Live in the browser** (Pyodide): 8 mutants judged in 1.4 s.

## What was hard (and fixed because measuring exposed it)

- **False timeouts.** 8 parallel runs of an 18 s suite starved each other. Timeouts are now
  confirmed by re-running alone.
- **Secret exposure.** Project workspaces copied `.env`, so code under test could read the key
  from disk. They no longer copy it, and there's a test for that.
- **AI test gaming.** The swarm "caught" an equivalent mutant by reading bytecode, and another by
  monkeypatching `builtins.max`. Such tests are now rejected.
- **Test isolation.** A test that passes alone can stop catching its bug in the full suite, when
  the tests share an in-memory DB (fastapi-book-project). Candidates are now verified after the
  existing tests.
- **Dependency pins.** Blitz forced `pytest==8.4.2` against a project's `pytest==8.3.4`. Now the
  project's pins win.
- **Sandbox contention.** Dozens of simultaneous containers timed out. There's now a cap of 6. The
  same thing happened without the sandbox (50+ pytest processes for a big swarm), so verification
  now has a CPU-sized slot limit while AI calls stay wide.
- **Race events.** Race events clobbered the swarm's `lane` field, and a server reload killed
  long runs.
- **Platform limits.** The Nexus plan's 5-hour usage cap stopped the AI mid-session. The
  Ultra-fast router id returns 403 on this plan, so Blitz falls back to `auto` and says so.

## Honest limitations

- **Built in one day by an AI agent under direction.** It's broad and tested (151 tests), but
  young. Most features have been run by the builder and by automated tests, not by many users.
- **Demos.** `demo.html` replays recorded runs. `live.html` runs for real, but only Python, small
  snippets, and without the equivalence step. Everything else (repos, TypeScript, the sandbox,
  races, the PR bot) needs the local app or the CLI.
- **Not done:**
  - The VS Code extension is tested in a real VS Code but not published to the Marketplace.
  - Fine-tuning a test-writer model was researched and stopped, because evaluating and serving it
    would cost money ([notes](finetune-notes.md)).
- **Security mode** finds guards structurally and classifies them by keywords. It doesn't
  understand your authorization model. Treat it as a strong smell test, not an audit.
- **Smart mutants and generated tests vary between runs.** Only verified tests are kept, and
  equivalence verdicts are heuristics backed by actually running the inputs.
