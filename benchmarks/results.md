# Blitz benchmarks — real open-source projects

Every number below was measured by `benchmarks/run_benchmarks.py` (`blitz run --fix --swarm 3 --max-mutants 25`, smart mutants on, Fireworks Nexus Auto). Full JSON per project is in `benchmarks/results/`.

| Project @ commit | Files | Mutants | Caught | Missed | ≡ Likely equiv. | Verified tests | Score before → after | Swarm attempts | Total wall-clock | Models (Nexus Auto) |
|---|---|---|---|---|---|---|---|---|---|---|
| [boltons](https://github.com/mahmoud/boltons/tree/d31d821d56c8f7756af9c30a864077f2e5855321) `d31d821` | `strutils.py`, `mathutils.py`, `queueutils.py` | 68 (12 AI) | 45 | 23 | 0 | 19 | 66% → **94%** | 69 in 133s | 368s | `deepseek-v4p1-flash-1017-ultrafast`, `glm-5p3`, `glm-5p3-flash` |
| [toolz](https://github.com/pytoolz/toolz/tree/451af60dec590a6010e2babdbf391ea8f815122f) `451af60` | `itertoolz.py`, `dicttoolz.py`, `functoolz.py` | 81 (18 AI) | 72 | 7 | 0 | 6 | 89% → **96%** | 21 in 373s | 678s | `deepseek-v4p1-flash-1017-ultrafast`, `glm-5p3`, `glm-5p3-flash` |
| [more-itertools](https://github.com/more-itertools/more-itertools/tree/a54fa18cd4c8be04382216eb026ec686fda69e3d) `a54fa18` | `recipes.py`, `more.py` | 62 (12 AI) | 45 | 11 | 0 | 7 | 73% → **79%** | 32 in 376s | 2517s | `deepseek-v4p1-flash-1017-ultrafast`, `glm-5p3`, `glm-5p3-flash` |
| [fastapi-book-project](https://github.com/jeffmaine/fastapi-book-project/tree/4edf4c3d3cbb9701a1c8ceb1560d740a4563df6c) `4edf4c3` | `api/routes/*.py` | 12 (3 AI) | 5 | 7 | 0 | 6 | 42% → **92%** | 21 in 44s | 99s | `deepseek-v4p1-flash-1017-ultrafast`, `deepseek-v4p1-flash-1214` |
| [semver](https://github.com/dtolnay/semver/tree/9e60e4c214ce1d6df47e0db031eb5bf9453789d4) `9e60e4c` | `parse.rs` | 25 (6 AI) | 23 | 2 | 0 | 0 | 92% → **92%** | 6 in 50s | 230s | `deepseek-v4p1-flash-1214-ultrafast` |
| [ufo](https://github.com/unjs/ufo/tree/f06c800d0c59f2a4a1b9ba65eb6cb61a84419be6) `f06c800` (TypeScript · Vitest) | `utils.ts`, `query.ts`, `parse.ts` | 76 (8 AI) | 67 | 9 | 1 | 7 | 88% → **97%** (adj. 99%) | 27 in 36s | 237s | `deepseek-v4p1-flash-1017-ultrafast`, `glm-5p3`, `glm-5p3-flash` |

**Totals:** 324 mutants, 59 missed by the existing suites, 45 new tests written and verified (each passes on the project's code and fails on the bug), 1 likely-equivalent mutants.

Notes: sampling is deterministic. Up to `--max-mutants` (25) AST mutants per file are taken evenly spaced (every k-th; no random seed is involved), plus up to 6 AI "smart" mutants per file. Swarm lanes use a fixed angle and temperature order. The AI's outputs (smart mutants, tests) vary between runs, so re-runs give similar but not identical numbers. Each mutant runs only the tests that import its module. "Score" is the mutation score on the sampled mutants before and after adding Blitz's verified tests. For Rust, mutants that don't compile are reported separately (see the JSON `run.uncompiled`) and not counted. Measured 2026-12-15.
