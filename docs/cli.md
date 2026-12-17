# Run Blitz locally: web app and CLI

## Run it

You need Python 3.11+.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env            # then add your key (see below)
.venv/bin/uvicorn app:app --reload
```

Open **http://127.0.0.1:8000** for the landing page, or go straight to the
workspace at **http://127.0.0.1:8000/app**. Pick an example and click
**Run Blitz**. `/app?example=bank` (or `cart`, `password`, `vote`) opens with
that example already loaded.

The landing page's "By the numbers" figures come from a local `stats.json`
(gitignored). It is updated after every run and fix, and shows "—" until the
first run. Delete it to reset the totals.

### Setting `FIREWORKS_API_KEY`

Put your Fireworks key in `.env`:

```
FIREWORKS_API_KEY=fw_...
```

Restart the server after changing it. `.env` is gitignored. Without a key,
Blitz still runs plain mutation testing. The page shows "Add
FIREWORKS_API_KEY to .env to enable AI test writing", and the smart mutants
and test writing are hidden.

### Run Blitz's own tests

```bash
.venv/bin/pytest tests
```

These cover the mutator (each operator), the runner (pass/fail/timeout,
isolation), the fixer's verification logic (with a stubbed AI client, so no
network is used), and the API limits.

## Use it on a real project (CLI)

```bash
.venv/bin/pip install -e .                    # installs the `blitz` command (into the venv)

blitz run path/to/project                     # judge the tests: score + missed mutants
blitz run . --diff origin/main                # only lines changed vs a git ref (what the PR bot uses)
blitz run . --fix --swarm 5 --html report.html --json blitz.json
blitz fix . --yes                             # run + write the verified tests into tests/test_blitz_<module>.py
blitz run . --min-score 70                    # exit 1 below 70% (CI gate)
blitz serve                                   # the web UI on http://127.0.0.1:8000/app
blitz check . --diff HEAD                     # compact: score + one line per missed bug (agents, hooks)
blitz mcp                                     # MCP server for coding agents (pip install -e ".[mcp]")
blitz agents install claude --hook            # register it with Claude Code / codex / opencode / cursor
```

How project mode works:
1. **Detect.** Blitz finds source files (`src/` or flat layout), test files (pytest `testpaths` if
   set), configs and `conftest.py`.
2. **Set up an isolated venv.** It creates one per project, cached in `~/.blitz/venvs` by a hash of
   the dependency spec, and installs the dependencies and pytest. Your project itself is put on
   `PYTHONPATH` from a temp workspace copy, so mutated copies always shadow it.
3. **Run a baseline.** The suite must pass before mutation; otherwise Blitz stops with the pytest
   output.
4. **Mutate per file.** Each mutant runs only the tests that import its module (static import scan),
   in parallel worker copies, one per CPU (up to 8).
5. **Same AI pipeline as the web app.** Smart mutants, the swarm, two-way verification, equivalence
   checks and breaking inputs all work as they do in the web UI. Verified tests are written in your
   project's style to `tests/test_blitz_<module>.py`.

Limits: `--max-files` (default 20), `--max-mutants` per file (default 40, sampled evenly), `--budget`
seconds. The CLI reads `FIREWORKS_API_KEY` from the environment or from a `.env` in the current
folder. In the web app, the **Project** tab does the same for a public GitHub URL or an uploaded `.zip`.


---
[← Back to the README](../README.md)
