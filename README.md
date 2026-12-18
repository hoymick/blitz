<p><img src="brand/logo.svg" alt="Blitz" height="56"></p>

# Blitz

[![CI](https://github.com/hoymick/blitz/actions/workflows/ci.yml/badge.svg)](https://github.com/hoymick/blitz/actions/workflows/ci.yml)
[![Blitz score](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/hoymick/blitz/main/blitz-badge.json)](docs/badge.md)

**Blitz finds the bugs your tests would miss, then writes tests that are proven to catch them.**

`Indie track · Nexus Auto (Open + closed)` · **Python · TypeScript · Rust (beta)** · MIT

## Judge in 2 minutes

1. **Try it free in your browser — no key needed:** [blitz-tests.pages.dev/live.html?example=vote](https://blitz-tests.pages.dev/live.html?example=vote).
   Python + pytest run in your page; AI test writing uses the free demo key for the bundled examples.
2. **Replay real bugs with no key, one command:** `.venv/bin/python benchmarks/replay_case.py --lang python`
   replays two real regressions one-shot missed (2/2 strict passes, zero model calls); `--lang typescript`
   and `--lang rust --results benchmarks/rust_capped_matched_rerun.json` replay the others. No key, no AI.
3. **Watch the 3-minute video:** [PLACEHOLDER — video link](https://github.com/hoymick/blitz) (to be filled).

## Why Blitz

- **Tests are verified both ways:** every test Blitz keeps passes on your real code and fails on the
  planted bug it targets. Nothing else is kept.
- **A parallel swarm on Ultra-fast models:** several agents write candidates at once through
  Fireworks Nexus Auto; the simplest verified one wins (measured fan-out: 12 calls, 7.9 s wall-clock
  vs 41.6 s summed call time — [docs/nexus-telemetry.json](docs/nexus-telemetry.json)). Same job on
  the standard `firerouter` route: 17.6 s vs 12.8 s on Nexus Auto ([docs/nexus-compare.json](docs/nexus-compare.json)).
- **Real bugs, measured with a strict rule** (a catch = the generated test fails *with an assertion*
  on the buggy commit and passes on the fixed one; crashes, broken tests, zero-test runs and timeouts
  don't count):

  Earlier runs (before the verification change), audited:

  | Language | Blitz | One-shot Nexus Auto | Matched calls | Before audit (Blitz vs one-shot) |
  |---|---|---|---|---|
  | Python, 10 historical regressions | **7/10** (16 tests) | 4/10 | — | 10/10 vs 8/10 |
  | TypeScript, 4 cases | **2/4** (4 tests) | 2/4 | 2/4 | 3/4 vs 2/4 |
  | Rust (beta), 3 cases, equal 6-call budget, 180 s cap | **0/3** | 1/3 | 1/3 | 1/3 vs 1/3 |

  Counting tests where the buggy code itself crashed (and the same test passes on the fixed code)
  as well: Python Blitz 8/10 vs one-shot 6/10, TypeScript Blitz 3/4 vs 2/4, Rust Blitz 0/3 vs 2/3.

  **Held-out set, 9 unseen real bug fixes** (frozen and committed before any run; 180 s cap;
  Blitz and the equal-call baseline both get 6 calls; the token-matched baseline gets Blitz's
  actual token total, and overshoots it by up to one call because each call is at least one
  full plain-AI request):

  | Arm | Bugs caught (strict) | Tokens | Est. cost |
  |---|---|---|---|
  | Plain AI, equal calls (6) | **6/9** | 2,515,871 | $1.77–2.14 |
  | Plain AI, token-matched | **5/9** | 522,636 | $0.39 |
  | **Blitz** | **4/9** | 279,597 | $0.23 |
  | Plain AI, one call | 3/9 | 317,073 | $0.21 |
  | Existing tests | 0/9 | — | — |

  Blitz loses on the held-out set to both matched plain-AI baselines. After the stricter
  assertion-only verification, a rerun of the frozen cases went from 6 to 4 of 13 valid cases for
  Blitz (one-shot also went 6 → 4). 4 of the Python cases are still being rerun: the Fireworks usage
  cap refused their AI calls. Per-case tables, why each miss happened, the audit and every replay:
  [docs/results.md](docs/results.md).
- **Python, TypeScript and Rust (beta)**, in the CLI and the local app; the hosted browser demo
  runs Python. Rust works end to end but is slower and weaker on real crates — hence beta.
- **Where you work:** GitHub Action (PR comment + verified tests), MCP server for coding agents,
  VS Code extension.

## Try it free — no key needed

- **Hosted browser demo:** [live.html](https://blitz-tests.pages.dev/live.html?example=vote) — Python
  runs in your browser (Pyodide). The check needs no key. AI test writing: **free demo key** for the
  bundled examples (capped; the page shows a badge "Free demo AI: on (N left today)" or says it is
  off), your own key for custom code.
- **Recorded runs:** [demo.html](https://blitz-tests.pages.dev/demo.html?example=password&race=1)
  (swarm + parallel vs one at a time).
- **CLI:** `blitz run path/to/project` — Python (pytest), TypeScript (Vitest/Jest), Rust (beta,
  cargo test). TypeScript and Rust are CLI / local-app features; the hosted demo cannot run Node.js or
  Cargo (Cloudflare Workers), and says so on screen.

## Speed, with its boundaries

| What | Time | Measured in |
|---|---|---|
| First verified test, median over 10 real bugs | **4.5 s** | [benchmarks/regressions_results.json](benchmarks/regressions_results.json) (`median_first_catch_s`) |
| Full run on the Password checker example (check 10.3 s + fix 25.1 s) | **35.5 s** | [site/replays/password.json](site/replays/password.json) |
| Real-repo PR check, median over the same 10 bugs (Blitz run; end-to-end 72.1 s) | **71.0 s** | [benchmarks/regressions_results.json](benchmarks/regressions_results.json) (`run_p50_s`, `e2e_p50_s`) |
| Real PR on GitHub (PR #1): first verified test / complete run | **1.6 s / 59.4 s** | [docs/pr-bot.md](docs/pr-bot.md) |
| TypeScript cases: first verified test / full run | **3.8–9.7 s / 32.7–70.9 s** | [benchmarks/smoke3_results.json](benchmarks/smoke3_results.json) |

"First verified test" is when Blitz has one test that passes on the code and fails on a planted
bug; the full run also judges every mutant, writes the rest of the tests and re-scores. They are
different boundaries and are never mixed.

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
