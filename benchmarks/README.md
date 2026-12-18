# Benchmarks: how to reproduce

Every number in [results.md](results.md) was produced by `run_benchmarks.py` from the commands
below. The JSON per project is in [results/](results/).

## Commands

```bash
# from the repo root, with FIREWORKS_API_KEY in .env (the AI steps); Docker for the sandboxed one
.venv/bin/pip install -e ".[test]"
.venv/bin/python benchmarks/run_benchmarks.py                    # all projects (~1 h)
.venv/bin/python benchmarks/run_benchmarks.py --only boltons,ufo # a subset
.venv/bin/python benchmarks/run_benchmarks.py --table-only       # rebuild results.md from the JSON
.venv/bin/python benchmarks/sandbox_overhead.py                  # sandbox.md (no AI)
```

Each project is cloned shallowly into `benchmarks/.work/<name>`. `results.md` links the exact commit
that was measured. To pin a different commit, `git checkout` it in `.work/<name>` before running.
For each project the script runs:

```bash
python -m blitz.cli run <project> --fix --swarm 3 --max-mutants 25 --include <files…> \
    [--sandbox docker] --json benchmarks/results/<name>.json -q
```

`fastapi-book-project` uses `--sandbox docker`, because its pins (pydantic-core, watchfiles) don't
build on Python 3.14; the sandbox uses Python 3.12.

## What is deterministic and what isn't

| Part | Deterministic? | How |
|---|---|---|
| Rule-based (AST) mutants | **yes** | the same code gives the same mutants in the same order |
| Sampling (`--max-mutants 25`) | **yes**, no random seed needed | every k-th mutant of each file (k = mutants / 25), not a random draw |
| Swarm lanes | **yes** | lane *i* always gets angle `ANGLES[i % 5]` and temperature `0.2 + 0.7·i/(N−1)` |
| Which tests run per mutant | **yes** | a static import scan |
| Smart mutants, test candidates, equivalence verdicts | **no** | they come from the AI (Nexus Auto picks the model per call); re-runs plant and write somewhat different things |
| Retry backoff | jittered | only affects timing after an API error |

So two runs give the same AST mutants and the same sampling, but the AI parts, and therefore the
final score, can differ by a few mutants. Every published number is a single real run. Nothing is
averaged or picked.

## Historical correctness regressions

```bash
.venv/bin/python benchmarks/regressions.py                  # all 10 frozen cases, 3 at a time, 15 min cap
.venv/bin/python benchmarks/regressions.py --only toolz-d2eba0374a --workers 1
.venv/bin/python benchmarks/regression_demo.py              # replay one completed case (no AI call)
```

`benchmarks/evidence.py` writes [regressions_evidence.md](regressions_evidence.md): the per-case
evidence table (pinned commits, each arm's outcome and timing, the saved test ids that can be
replayed). `.venv/bin/python benchmarks/replay_case.py --batch` replays the two cases Blitz caught
and one-shot missed; [regressions-plan.md](regressions-plan.md) is a plan (not run) for unseen
bugs across Python, TypeScript and Rust.

`benchmarks/regressions.json` is the frozen case list: 10 real bug-fix commits across
more-itertools, toolz and boltons, each with the buggy commit (the parent of the fix), the fixed
commit, the changed source files (input scope), the test files the fix touched and the upstream
regression test node ids (kept out of every prompt). Results: [regressions.md](regressions.md),
raw per-case JSON: [regressions_results.json](regressions_results.json). A catch counts only if
the generated test fails on the buggy commit and passes on the fixed commit.

Replay one saved catch with no API key (same test on the pinned buggy and fixed commits, in
temporary checkouts; succeeds only if the buggy commit fails with an assertion and the fixed one
passes): `.venv/bin/python benchmarks/replay_case.py` (defaults to `boltons-76e92098de`, test 0;
`--list` shows every saved verified test). The first run clones the repo into
`benchmarks/.work/regressions/` (network once) and uses pytest from the Python you run it with.

## Rust timeout rerun

`benchmarks/rust_timeout_rerun.json` is a rerun of the three frozen Rust cases (same commits, model,
prompts, 180 s cap, catch rule) after the Rust runner fixes (`cargo test --lib --tests`, deadline-aware
candidate verification, fast-mode judging cap, 20 s smart-mutant cap, `zero_tests` classification).
The original run stays in `benchmarks/smoke3_results.json`. Before/after table: `docs/results.md`.
Replay the rerun's saved tests with no key:
`.venv/bin/python benchmarks/replay_case.py --lang rust --results benchmarks/rust_timeout_rerun.json`
