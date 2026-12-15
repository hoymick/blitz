# All features

- **🛡 Security mode.** It plants the bugs that cost money or leak data (a removed permission
  check, a refund limit, a double charge, a missing lockout, a secret in an error message) and
  reports a separate Security score. The fintech example (written for Blitz) goes from 8% to 100%.
- **Mutation testing, streamed live.** AST mutants plus 🧠 *smart mutants* (realistic bugs proposed
  by Nexus Auto), each judged by pytest in parallel, results streamed to the grid as they land.
- **🐝 Test-writing swarm.** For each missed bug, N agents (default 5) write competing tests in
  parallel. Every candidate is verified both ways (it passes on your code and fails on the bug),
  and the simplest deterministic one wins. The UI shows each lane racing.
- **⚡ Routing.** Nexus Auto picks the model per call; the UI shows how many swarm calls an Ultra-fast
  model answered (from each response's `model` field). (An explicit "Ultra-fast first" switch was
  removed: the explicit Ultra-fast router id returns 403 on this Nexus plan; the CLI's `--ultrafast` still
  tries it and falls back to
  Nexus Auto by itself when the plan doesn't include it. The Nexus panel shows p50/p95 latency and
  tok/s per step.
- **Honest score.** Survivors without a verified test get an equivalence check. If the AI proposes
  an input that tells original and mutant apart, Blitz *runs* it. The adjusted score leaves out only
  likely-equivalent mutants. Tests that inspect bytecode or stack frames, or monkeypatch built-ins
  or the code under test, are rejected.
- **Breaking inputs.** Every fixed bug shows the concrete call that exposes it, e.g.
  `password_ok('Abcdefg1') → original True, bug False`.
- **VS Code extension.** Missed bugs show as squiggles on save, a CodeLens writes the verified
  test, and the status bar shows the score.
- **⚔️ Race mode.** The same fix job as Blitz swarm vs one sequential agent, with live timers and
  a measured wall-clock ratio ("swarm + parallel finished X× sooner than one-at-a-time").
- **🔒 Sandbox.** `--sandbox docker` runs every test in a throwaway container: no network,
  read-only, non-root, CPU/memory/pid limits. The overhead is measured and published.
- **JavaScript / TypeScript.** Vitest and Jest projects, and TS snippets in the web app, use the
  same mutants, swarm, two-way verification and breaking inputs as Python.
- **Real repos.** The CLI (`blitz run|fix|serve|badge`) and the web **Project** tab work on whole
  projects (local folder, public GitHub URL or `.zip`). Each project gets a cached isolated venv,
  and only the relevant tests run per mutant. Diff mode (`--diff REF`) tests only changed lines.
- **🤖 Inside your coding agent.** `blitz mcp` is an MCP server (`blitz_check`, `blitz_fix`,
  `blitz_explain`); `blitz agents install claude|codex|opencode|cursor` registers it. Claude
  Code also gets a `/blitz` skill and a Stop hook. In a real run, the hook stopped Claude at
  40% on its changed lines and `blitz_fix` took it to 90% (100% adjusted), on a small shop project written
  for the demo. See
  [docs/agents.md](agents.md).
- **PR bot.** A GitHub Action posts a sticky score comment on each pull request and opens a PR
  with the verified tests.
- **[Benchmarks](../benchmarks/results.md)** on boltons, toolz and more-itertools, plus a
  [badge](badge.md) with Blitz's own score.


---
[← Back to the README](../README.md)
