# Hero run: Blitz on a real AI-written change

A real public repo, a real change written by a coding agent, and Blitz run on exactly that
diff. Every number below comes from the files in [`hero-run/`](hero-run/), measured 2026-12-15.

## The setup

- **Repo:** [jeffmaine/fastapi-book-project](https://github.com/jeffmaine/fastapi-book-project) at
  commit [`4edf4c3`](https://github.com/jeffmaine/fastapi-book-project/tree/4edf4c3d3cbb9701a1c8ceb1560d740a4563df6c).
  It's a small FastAPI books API with an in-memory DB and 6 pytest tests. Its requirements pin
  `pytest==8.3.4`.
- **The agent:** Claude Code, run headless (`claude -p`). It could read and edit files and run
  `python -m pytest`, and nothing else; it had no Blitz tools and no hook. It got two everyday
  requests, verbatim in the linked files:
  1. [Add a `GET /books/search` endpoint](hero-run/prompt-1-search.md) with filters, sorting and a
     400 on a bad year range, "add tests … make sure the whole suite passes". It took 15 turns and
     74 s.
  2. [Add a `GET /books/stats` endpoint](hero-run/prompt-2-stats.md) with count, per-genre counts,
     oldest/newest year, the average year rounded to 1 decimal and the span, plus a 404 when
     empty, "Add a test for it". It took 9 turns and 24 s.
- **Result:** +60 lines in `api/routes/books.py` and **12 new tests** (+206 lines). All 18 tests
  pass. The full diff is in [`hero-run/agent-change.diff`](hero-run/agent-change.diff).
- **Blitz:** `blitz fix <repo> --diff HEAD~2 --swarm 3 --sandbox docker --yes` checks only the
  lines the agent changed. Every test ran in Blitz's Docker sandbox (Python 3.12, with the
  project's own pinned dependencies).

## Results

| | Run 1: default | Run 2: `--security` |
|---|---|---|
| Planted bugs on the changed lines | 16 (10 AST + 6 from Nexus Auto) | 19 (incl. 9 🛡 security, 6 from Nexus Auto) |
| Caught by the agent's own tests | **16 / 16: score 100%** | 18 / 19: **95%**, 🛡 8/9 = **89%** |
| Verified tests Blitz added | 0 (nothing to fix) | **1** |
| Score after | 100% | **100%**, 🛡 **100%** |
| Baseline (the project's 18 tests, sandboxed) | 8.2 s | 4.5 s |
| Smart mutants (1 Nexus call) | 9.7 s | 21.1 s |
| Judging all mutants (sandbox) | 34.0 s | 59.7 s |
| Swarm (3 agents × 1 bug, 3 calls in parallel) | — | 36.7 s wall-clock (14.6 s summed call time) |
| Re-score with the new test | — | 52.3 s |
| **Total wall-clock** | **62.5 s** | **181.0 s** |
| Models that answered (each response's `model` field) | `deepseek-v4p1-flash-1214-ultrafast` (1 call) | `deepseek-v4p1-flash-1214-ultrafast` (4 calls) |

**Run 1.** The agent's tests caught every planted bug on its change. For this change, that's
Blitz's answer: the tests are protective. The check took a minute, and nothing needed fixing.

**Run 2.** The gap was a rounding rule. The `/books/stats` code computes
`round(sum(years) / len(years), 1)`. Security mode replaces that rounding with truncation, which
cuts off digits instead of rounding, and the agent's tests still passed. Its test data averages
to 1990.333…, where rounding and truncation both give 1990.3. Blitz's swarm wrote this test, and
Blitz verified that it passes on the agent's code and fails on the truncation bug.
The file is saved verbatim in [`hero-run/blitz-verified-test.py`](hero-run/blitz-verified-test.py):

```python
def test_blitz_11_average_year_rounding_boundary():
    from tests import client
    from api.routes.books import Book, Genre, db

    original_books = db.books
    try:
        db.books = {
            1: Book(id=1, title="A", author="Author A", publication_year=2000, genre=Genre.FANTASY),
            2: Book(id=2, title="B", author="Author B", publication_year=2001, genre=Genre.FANTASY),
            3: Book(id=3, title="C", author="Author C", publication_year=2001, genre=Genre.FANTASY),
        }
        response = client.get("/books/stats")
        assert response.status_code == 200
        assert response.json()["average_year"] == 2000.7
    finally:
        db.books = original_books
```

The swarm explained why the existing tests missed it: *"Existing tests never check the exact
`average_year` value at a rounding boundary where `round()` and truncation disagree."*

## Honest reading

- **A strong agent writes strong tests.** Claude Code's tests caught every ordinary bug Blitz
  planted on this change. A weak test suite would leave far more to fix; see the
  [agent demo](../examples/agent-demo/RUN.md), where a "quick test" left 6 of 10 bugs uncaught.
- **The value here is proof plus one real gap.** In one minute you know the agent's tests are
  protective. With `--security`, Blitz found the one edge they couldn't see, and fixed it with a
  test that has been run.
- **One run each.** The AI parts (smart mutants, the swarm) vary between runs, so a re-run can
  plant a few different bugs.

## Human baseline: not yet measured

How long would a person take to write the same tests by hand? **Not yet measured.** We don't
estimate it. To measure it once, run:

```bash
scripts/human_baseline.sh
```

The script sets up the same repo state (the pinned commit plus the agent's change) and starts a
clock. It stops when you press Enter, and re-runs
`blitz check --diff HEAD~1 --security --sandbox docker` to confirm your tests catch every planted
bug. It writes `docs/hero-run/human-baseline.json`. Until that file exists, the comparison stays
**not yet measured**.

---
[← Back to the README](../README.md)
