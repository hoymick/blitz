# Blitz — Feature: Real-repo mode + CLI + diff mode

Goal: Blitz works on REAL Python projects, not only pasted snippets. Keep everything
working; run `.venv/bin/pytest tests` + the web example flow before each commit.

## A. Engine refactor: project workspaces (commit: "Engine: project mode")
1. New module `project.py`: a Project = a folder copied into an isolated temp workspace.
   Detect: source files (src/ layout or flat), test files (tests/, test_*.py, *_test.py),
   pyproject/setup.cfg/requirements*.txt, conftest.py.
2. Create an isolated venv per project (cache it by hash of requirement files under
   ~/.blitz/venvs) and install the project + its test deps (pip install -e . or -r reqs).
   Clear errors if install fails. Timeout per install (5 min).
3. Baseline: run the project's test suite once (pytest -x -q, timeout configurable).
   Abort with a clear message if baseline fails.
4. Mutation in project mode: mutate one file at a time; for each mutant write the mutated
   file into a COPY of the workspace (or swap file in place under a per-worker copy) and run
   ONLY the relevant tests: tests that import the mutated module (static import scan), else
   the whole suite. Parallel workers = CPU count, each with its own workspace copy.
5. Limits: max files (default 20), max mutants per file (default 40), overall budget.
6. Reuse the same AST + smart-mutant + swarm + verification code paths; verified tests are
   written as `tests/test_blitz_<module>.py` in the project style (detect pytest style,
   fixtures, import paths).

## B. Diff mode (commit: "Diff mode: only changed lines")
- `--diff <git-ref>` (default `origin/main` or `HEAD~1`): use `git diff` to find changed
  lines in .py files and only create mutants on those lines. This makes runs on big repos
  fast and is what a PR bot needs.

## C. CLI (commit: "CLI: blitz command")
- Package Blitz with a console entry point `blitz` (pyproject.toml).
- Commands:
  - `blitz run [PATH] [--diff REF] [--smart/--no-smart] [--fix] [--swarm N] [--json out.json]
     [--html report.html] [--max-files N]`
  - `blitz fix` = run + write verified tests to the project (asks before writing, `--yes`)
  - `blitz serve` = start the web UI (current app).
- Pretty terminal output with `rich`: live progress, colored mutant table, final score
  before→after, Nexus calls summary (model, ms, tok/s).
- Exit code: non-zero if score < `--min-score` (for CI).

## D. Web: GitHub URL + upload (commit: "Web: repo mode")
- In /app add a "Project" tab: paste a PUBLIC GitHub repo URL (+ optional subfolder,
  branch) → server does a shallow clone (git clone --depth 1) into a temp dir, then project
  mode; or upload a .zip. Show detected files, test count, baseline result, then the normal
  live results (grouped by file) and fix flow.
- Safety: only github.com URLs, size limit (50 MB), timeouts, no secrets passed to the
  user code's environment (strip FIREWORKS_API_KEY and other env vars from subprocesses).

## E. Prove it on real code (commit: "Benchmarks: real projects")
- Add `benchmarks/` with a script that runs `blitz run --fix --json` on 3 small, popular,
  pure-Python open-source projects with good test suites (pick ones that install quickly,
  e.g. a small utility library; record exact repo URL + commit hash), limited to 3–5 files
  each.
- Save results (mutants, caught, missed, equivalent, verified tests, wall-clock, models)
  to `benchmarks/results.md` as a table with REAL measured numbers only.
- Link the table from the README.

## Done
Tell me the commands to try, and paste the summary table from benchmarks/results.md.
