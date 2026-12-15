# Limitations

- **It runs your code.** Without `--sandbox docker` (CLI default) every mutant runs as a plain
  subprocess in a temp dir, with a timeout and a stripped environment (no API keys or tokens), but
  **not sandboxed**. Use the Docker sandbox (the web server's default when Docker is running) for
  code you don't trust; it costs 2–3.5× in judging time.
- Snippet mode: code and tests are limited to 50 KB together and 60 mutants per run, and tests
  import from `code_under_test`. Project mode: pytest only; the project's suite must pass first;
  large repos are sampled (`--max-files`, `--max-mutants`, `--budget`).
- Swarm speed depends on prompt size. Very large files are sent as a ±80-line excerpt, but their
  swarms are still slower (boltons `strutils.py`: 116s).
- The Ultra-fast router id needs a plan that includes it. Otherwise Blitz uses Nexus Auto.
- **No self-trained test-writer model (yet).** Fireworks trains a GLM 5.3 Flash LoRA for free,
  but evaluating and serving it is billed per token, and our Nexus plan key can't call
  non-router models, so this was stopped before spending anything. What's needed is in
  [docs/finetune-notes.md](finetune-notes.md).
- The AST mutation operators are deliberately simple. Some mutants are
  "equivalent" (they behave the same as the original), and no test can
  catch those.
- AI output varies from run to run. Smart mutants and generated tests can
  differ each time, but Blitz only keeps tests that pass verification.
- Fix jobs for the JSON API are kept in memory and are lost on restart.

---

**How it was built:** in one day with Claude Code (an AI coding agent) routed through Fireworks
Nexus Auto, directed by task specs the builder wrote with AI assistance. See
[docs/HOW_IT_WAS_BUILT.md](HOW_IT_WAS_BUILT.md) for who did what, the timeline, measured
outcomes, what was hard and the honest limitations. The specs are in
[docs/build-specs/](build-specs/), and every measured number has a row in
[BUILD_LOG.md](../BUILD_LOG.md).


---
[← Back to the README](../README.md)
