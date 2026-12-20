<p><img src="brand/logo.svg" alt="Blitz" height="56"></p>

# Blitz

[![CI](https://github.com/hoymick/blitz/actions/workflows/ci.yml/badge.svg)](https://github.com/hoymick/blitz/actions/workflows/ci.yml)
[![Blitz score](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/hoymick/blitz/main/blitz-badge.json)](docs/badge.md)

**The referee for AI coding agents.** Your AI agent's PR is green. Blitz finds the behaviour its
tests missed and hands you a regression test you can merge, proven to fail on the bug. It plants
small bugs in the change, shows which ones the tests miss, then writes the missing tests and proves
each one (it fails on the bug and passes on the code).

`Indie track · Nexus Auto (Open + closed)` · **Python · TypeScript · Rust (beta)** · MIT

**Watch Blitz run for real on the live site (74 s, [full video with captions](docs/blitz-demo.mp4)):**

[![Blitz referees an AI agent pull request: 2 holes found, 2 proven tests added](docs/blitz-demo-preview.gif)](docs/blitz-demo.mp4)

**See Blitz on a real merged PR:**
[unjs/pathe #241 — recorded Blitz run · Dec 20](https://blitz-tests.pages.dev/live.html?example=realpr-pathe)
— a real merged pull request from Blitz's run on 10 recently merged open-source PRs: the real PR
diff, the relative-path behaviour its tests missed, the mutant Blitz planted, the one verified
test it wrote (with a Download button), and the recorded verdicts with raw output.
**Mutation score 93% → 100%, 1 verified test.**

Other ways in: [synthetic agent-PR live demo](https://blitz-tests.pages.dev/live.html?example=agent-pr) ·
[real-bug demo](https://blitz-tests.pages.dev/live.html?example=realbug) ·
[recorded Claude Code run](examples/agent-demo/RUN.md)

**See it stop a real coding agent (70 s):** [recorded Claude Code run](examples/agent-demo/RUN.md)

## For judges

Fireworks Indie criteria → where the evidence is:

| Criterion | Evidence |
|---|---|
| **User value (40%)** | [The problem](#the-problem) · [Results](#results) · [docs/results.md](docs/results.md) · [Who it's for and what it saves](#who-its-for-and-what-it-saves) |
| **Technical execution (30%)** | [How it works](docs/how-it-works.md) · the strict verifier (a test is kept only if it passes on your code and fails by assertion on a planted bug) · [CI](.github/workflows/ci.yml) (unit tests + a Chrome browser smoke test that asserts every page's verdicts) · [audit](benchmarks/audit_catches.py) + [no-key replay](benchmarks/replay_case.py) |
| **Presentation and demo (25%)** | the 74 s demo above ([full video](docs/blitz-demo.mp4)) · [real merged PR, recorded](https://blitz-tests.pages.dev/live.html?example=realpr-pathe) · [live agent-PR demo](https://blitz-tests.pages.dev/live.html?example=agent-pr) · [real-bug page](https://blitz-tests.pages.dev/live.html?example=realbug) with the recorded full pytest run first |
| **Documentation (5%)** | [Quickstart](#quickstart) · [docs/agents.md](docs/agents.md) · [docs/results.md](docs/results.md) |

## The problem

An AI agent opens a PR: free shipping for members and for orders from $50, plus a SAVE10 promo
($10 off orders of at least $30). It adds five tests. They pass. The agent writes "All tests pass
✅ ready to merge". The tests check an $80 order, a $20 order and a $100 promo order — never the
exact boundary. A one-character bug (`>=` → `>`) survives them all, and a customer with a $30 cart
who types SAVE10 gets charged $30 instead of $20. This is our bundled [agent-PR example](https://blitz-tests.pages.dev/live.html?example=agent-pr)
(a synthetic PR written in an agent's style): its own tests pass on every planted bug, and Blitz
reports "2 holes found · 2 proven tests added".

- [Stack Overflow Developer Survey 2025](https://survey.stackoverflow.co/2025/ai): 66% of
  developers name "AI solutions that are almost right, but not quite" as their top frustration with
  AI tools, and 45% say debugging AI-generated code takes more time.
- [METR, July 2025](https://metr.org/blog/2025-07-10-early-2025-ai-experienced-os-dev-study/):
  in a randomized study of 16 experienced open-source developers on 246 real issues, those allowed
  to use AI tools took 19% longer.
- [GitClear's 2025 code-quality report](https://www.gitclear.com/ai_assistant_code_quality_2025_research)
  (211 million changed lines, 2020–2024): copy/pasted code rose from 8.3% to 12.3% of changed
  lines, and refactoring fell from 25% of changed lines in 2021 to under 10% in 2024.

Green tests are a claim, not evidence. Blitz checks the claim.

## Who it's for and what it saves

**The user:** a developer on a small team who lets an AI coding agent (Claude Code, Cursor, Codex)
write features and merges several AI-written PRs a week. The agent's tests pass; nobody knows what
they actually check.

**The workflow:** the agent opens the PR → the Blitz PR bot posts one comment with the score for
the changed lines, the missed behaviours, and a verified test for each → you merge. The real bot
comment on this repo's own PR #1:
[github.com/hoymick/blitz/pull/1#issuecomment-7740245170](https://github.com/hoymick/blitz/pull/1#issuecomment-7740245170)
— setup is one GitHub Action ([docs/pr-bot.md](docs/pr-bot.md)).

**What it costs and how long it takes** — only numbers measured in this repo:

| | Measured | Where |
|---|---|---|
| AI cost per PR check | **~$0.04** ($0.41 across 10 unseen-bug cases, 396k tokens; estimate from published Fireworks Nexus rates) | [held-out round 3, corrected](benchmarks/heldout3_corrected_results.json) |
| First verified test | median **4.5 s** over 10 real-repo bugs · median 22.1 s on round 3's 10 unseen bugs | [regressions_results.json](benchmarks/regressions_results.json) · [heldout3_corrected_results.json](benchmarks/heldout3_corrected_results.json) |
| Full PR check | median **71 s** over the same 10 real-repo bugs · **59.4 s** on this repo's PR #1 | same · [docs/pr-bot.md](docs/pr-bot.md) |
| Delivers a proven test | **7/10** unseen cases (a test that runs, passes on the fixed code and fails by assertion on the bug) | [docs/results.md](docs/results.md) |

*Assumption: your PR and test suite look like our benchmark cases — small real logic changes in
Python/TypeScript libraries with existing test suites.* The agent-side Stop hook (before any AI
step) uses plain AST mutants and makes no AI calls, so that check is free.

### Adoption questions

| Question | Answer |
|---|---|
| Do I need an API key? | No, for plain mutation testing (score + the bugs your tests miss). The key is only used for the AI steps: smart mutants and writing tests ([docs/agents.md](docs/agents.md#install)). |
| Does it scan my whole repo on every PR? | No. `blitz run . --diff origin/main`, the PR bot and the Claude Code Stop hook mutate only the changed lines ([docs/pr-bot.md](docs/pr-bot.md), [docs/cli.md](docs/cli.md)). |
| Can my code or tests read my secrets? | No. Every user-code subprocess gets a whitelisted environment (`runner.safe_env`): no API keys, no `GITHUB_TOKEN`. It is not a sandbox by default; add `--sandbox docker` for a throwaway container ([docs/limitations.md](docs/limitations.md), [docs/sandbox.md](docs/sandbox.md)). |
| How do I install it? | PR bot: one workflow file with `uses: hoymick/blitz@main` ([docs/pr-bot.md](docs/pr-bot.md)). Coding agent: `blitz agents install claude --hook` (or `codex`, `opencode`, `cursor`); it shows the diff and asks first ([docs/agents.md](docs/agents.md)). |

### What developers asked

Paraphrased from public questions after launch (no names).

- **Does it run per edit or per PR?** Both. The Claude Code Stop hook runs each time the agent
  is about to finish: it mutates only the lines changed vs `HEAD`, makes no AI calls, and blocks
  the stop once if the tests miss bugs ([docs/agents.md](docs/agents.md#claude-code-stop-hook-and-blitz)).
  The PR bot runs on every push to a PR and updates one sticky comment ([docs/pr-bot.md](docs/pr-bot.md)).
- **How fast is it per PR?** On this repo's PR #1: first verified test at 1.6 s, complete run
  59.4 s. Over 10 real historical bug-fix commits: median 71 s per run. The PR bot's default
  end-to-end budget is 120 s; when it runs out, the run reports `incomplete` and keeps every test
  already verified ([docs/pr-bot.md](docs/pr-bot.md), [benchmarks/regressions.md](benchmarks/regressions.md)).
- **What about equivalent mutants (changes that can't change behaviour)?** In the deeper scan,
  each missed mutant with no verified test gets an equivalence check: the AI's verdict plus a
  probe call run on the original and the mutant. If the probe shows a difference, it is "uncovered"
  (needs a test); if not and the AI says equivalent, it is "likely equivalent" and left out of the
  **adjusted** score, shown next to the raw score (e.g. "90% · adjusted 100% (1 likely
  equivalent)"). The fast PR path skips this check.
- **Isn't this AI writing tests for AI code?** Only tests that are run and proven are kept: each
  must pass on your code and fail, by assertion, on the planted bug it targets; tests that inspect
  source or bytecode or monkeypatch the code under test are rejected. A proven test pins the code's
  current behaviour, so you still review that the behaviour is the one you want — Blitz shows you
  exactly which input it checks.

## Quickstart

**In your browser, no install, no key needed:** [blitz-tests.pages.dev/live.html?example=vote](https://blitz-tests.pages.dev/live.html?example=vote)
runs Blitz's engine and pytest in the page (Pyodide). The mutation check needs no key; for AI test
writing on the bundled examples there is a free demo key (the page shows how many calls are left
today), and for custom code you can paste your own Fireworks key, which stays in the page. You can
also [watch a recorded run](https://blitz-tests.pages.dev/demo.html).

**The local app:**

```bash
git clone https://github.com/hoymick/blitz && cd blitz
python3 -m venv .venv && .venv/bin/pip install -e .
echo "FIREWORKS_API_KEY=fw_..." > .env      # optional: enables the AI steps
.venv/bin/uvicorn app:app                    # → http://127.0.0.1:8000/app
```

**The CLI, on your own project:**

```bash
blitz run path/to/project                    # score + the bugs your tests miss
blitz fix path/to/project --yes              # write verified tests into tests/
blitz run . --diff origin/main               # only the lines you changed
```

More: [docs/cli.md](docs/cli.md).

**Try it free — no key needed**

- **Hosted browser demo:** [live.html](https://blitz-tests.pages.dev/live.html?example=vote) — Python
  runs in your browser (Pyodide). The check needs no key. AI test writing: **free demo key** for the
  bundled examples (capped; the page shows a badge "Free demo AI: on (N left today)" or says it is
  off), your own key for custom code.
- **Real merged PR (recorded, no key, no AI call):**
  [unjs/pathe #241](https://blitz-tests.pages.dev/live.html?example=realpr-pathe) — the real diff,
  the missed behaviour, the mutant, the verified test and raw vitest output.
- **Real bugs, checked in your browser (no key, no AI call):** Blitz's saved tests for two real
  open-source regressions that every plain-AI baseline missed, run live on the buggy and fixed
  commits, with a clean control on the fixed commit:
  [boltons (Python)](https://blitz-tests.pages.dev/live.html?example=realbug) — fast check +
  full pytest; [ufo (TypeScript)](https://blitz-tests.pages.dev/live.html?example=realbug-ts) — the
  TypeScript compiler + a minimal Vitest shim (the token-matched arm was not run for that case).
- **Recorded runs:** [demo.html](https://blitz-tests.pages.dev/demo.html?example=password&race=1)
  (swarm + parallel vs one at a time).
- **CLI:** `blitz run path/to/project` — Python (pytest), TypeScript (Vitest/Jest), Rust (beta,
  cargo test). TypeScript and Rust are CLI / local-app features; the hosted demo cannot run Node.js or
  Cargo (Cloudflare Workers), and says so on screen.

## Results

Strict: a bug counts as caught only if the generated test fails *with an assertion* on the buggy
commit and passes on the fixed one.

| Measurement | Blitz | Plain AI, same enforced 100k-token budget | Plain AI, one call |
|---|---|---|---|
| Held-out round 3: 10 unseen real bugs (frozen before any run; strict, audited) | **4 / 10** | 2 / 10 | 2 / 10 |
| Tokens · est. AI cost (10 cases) | 396k · $0.41 | 846k · $1.19 | 229k |
| Cases with a valid test | 7 / 10 | 5 / 10 | — |
| Real-world check: 10 recently merged open-source PRs (frozen list, PR bot defaults, Dec 20) | **9 / 10 ran** after the setup fixes (first run: 5 / 10); verified tests on toolz (86% → 100%, 3 verified tests), boltons (2), pathe (93% → 100%, 1), citty (1). Rerun with noise mutants excluded (docstring-only / type-only): pathe 92% → 100%, 1 verified test; citty 50% with 6 type-only mutants excluded, 3 verified tests; boltons incomplete, 0 verified tests | — | — |

**The limits, plainly:** the run-to-run spread (4/9 vs 2/9 on the same 9 bugs) is as large as the
gaps between arms, plain AI given 6 calls caught 6/9 on the earlier held-out set, and on the real
PRs the wins were partial — ohash found nothing, humanize, rou3 and the boltons rerun delivered no
verified test, and click had nothing to mutate. Every benchmark table, per-case win and loss by
name, audit, replay, the per-language table, Nexus cost data and speed numbers:
[docs/results.md](docs/results.md); the real-PR runs and reruns: [docs/real-prs.md](docs/real-prs.md).

## Judge in 2 minutes

1. **A real merged PR, recorded, no key:**
   [live.html?example=realpr-pathe](https://blitz-tests.pages.dev/live.html?example=realpr-pathe) —
   unjs/pathe PR #241 (a real merged pull request), from Blitz's recorded run on Dec 20. The real
   PR diff, the relative-path behaviour its tests missed (413 of the PR's tests pass on the planted
   regression), the mutant Blitz planted, the one verified test it wrote (Download button), and the
   recorded verdicts with raw vitest output: **mutation score 93% → 100%, 1 verified test**.
   Labelled "Real merged PR · recorded Blitz run · Dec 20".
2. **Referee an agent's pull request, live, no key (synthetic):**
   [live.html?example=agent-pr](https://blitz-tests.pages.dev/live.html?example=agent-pr) — a
   synthetic PR written in an AI agent's style (its own 5 tests, "All tests pass ✅ ready to merge").
   Blitz runs on page load: the planted bugs the agent's tests miss (precomputed, deterministic, then
   re-checked live), the swarm writing tests (free demo key; recorded replies when it is busy,
   labelled), and the verdict, e.g. "Agent's tests: 2 holes found · 2 proven tests added".
3. **A real bug the project's tests missed:**
   [live.html?example=realbug](https://blitz-tests.pages.dev/live.html?example=realbug) — boltons
   `76e92098de`: every plain-AI baseline missed it in every run, Blitz caught it; its saved test fails
   on the buggy commit and passes on the fixed one, right in your browser (also
   [TypeScript](https://blitz-tests.pages.dev/live.html?example=realbug-ts) and
   [Rust, recorded](https://blitz-tests.pages.dev/live.html?example=realbug-rs)).
4. **How agents use it:** as an **MCP tool** (the agent checks itself: `blitz_check`, `blitz_fix`),
   a **Claude Code Stop hook** (no AI calls; stops the agent once if its tests miss bugs), and a
   **PR bot** (GitHub Action comments the missed bugs + verified tests) — [docs/agents.md](docs/agents.md),
   [docs/pr-bot.md](docs/pr-bot.md).
5. **Replay real bugs with no key, one command:** `.venv/bin/python benchmarks/replay_case.py --lang python`
   (zero model calls; `--lang typescript`, `--lang rust --results benchmarks/rust_after_fix.json --cases benchmarks/rust_fix_cases.json` too).

## Also works in…

- **Your pull requests:** a GitHub Action posts the score for changed lines and opens a PR with
  verified tests. See [docs/pr-bot.md](docs/pr-bot.md). The hybrid fast path (120 s end-to-end
  budget) runs a one-shot regression pass first and publishes its test as soon as it is verified
  while the swarm continues; it reports completed / incomplete / failed / no eligible changes.
  Historical regressions: [benchmarks/regressions.md](benchmarks/regressions.md).
- **Your coding agent:** an MCP server for Claude Code, Codex, OpenCode and Cursor, plus a Claude
  Code stop hook. See [docs/agents.md](docs/agents.md).
- **VS Code:** squiggles on missed bugs, and "Write the missing test". See
  [docs/vscode.md](docs/vscode.md).
- **JavaScript / TypeScript:** Vitest and Jest. See [docs/typescript.md](docs/typescript.md).
- **Rust (beta):** Cargo crates, `cargo test`, tree-sitter mutants (uncompiled mutants aren't counted). See
  [docs/rust.md](docs/rust.md).
- **🛡 Security mode:** plants bugs like a removed permission check or refund limit, and reports a
  separate Security score. See [docs/security.md](docs/security.md).
- **Docker sandbox:** every test runs in a throwaway container. See
  [docs/sandbox.md](docs/sandbox.md).
- **⚔️ Race:** the swarm (parallel) vs one agent making one call at a time. See
  [docs/race.md](docs/race.md).

## Docs

[All results and evidence](docs/results.md) · [Demo runbook](docs/DEMO_RUNBOOK.md) ·
[How it works](docs/how-it-works.md) · [Live demo site](docs/live-demo.md) ·
[Web API](docs/api.md) · [All features](docs/features.md) · [Badge / dogfood](docs/badge.md) ·
[Limitations](docs/limitations.md) · [Fine-tuning notes](docs/finetune-notes.md) ·
[**How it was built**](docs/HOW_IT_WAS_BUILT.md) (with AI assistance, in one day) ·
[Build log](BUILD_LOG.md)

Built for the Fireworks Ultra-fast Buildathon (Dec 14–20, 2026). MIT license.
