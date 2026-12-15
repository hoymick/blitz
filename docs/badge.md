# Badge: Blitz on itself (dogfood)

**Blitz raised its own mutation score from 47% to 86% by writing 40 verified tests for itself.**

The badge at the top (currently **83%**, re-measured) is Blitz's mutation score on its own core: `blitz/mutator.py`,
`smart_mutants.py`, `stats.py`, `badge.py` and `runner.py`, 74 plain AST mutants, no AI in the
measurement. Measured 2026-12-15:

| | Score | Caught | |
|---|---|---|---|
| Before (Blitz's own tests) | 47% | 35 / 74 | the first badge said 28% on 4 of these files |
| `blitz run . --fix --swarm 3` | — | 40 of 43 missed mutants got a verified test | `smart_mutants` tested with a stubbed AI client (it takes the chat function as an argument) |
| After review, tests kept in `tests/test_blitz_*.py` | **86%** | 64 / 74 | |
| **Re-measured after adding the sandbox + security code** (same command, 2026-12-15) | **83%** | 73 / 88 | the badge; the new `runner.py` sandbox paths and the security angle in `smart_mutants.py` added 14 mutants, some untested |

Every generated test was reviewed by hand before it was kept:
- **Consolidated.** Duplicates were merged into parametrised tables (the 10 badge tests were 5
  identical pairs), so 40 tests became 23.
- **Dropped (3).** A timeout test that relied on a `SIGALRM` trick (slow, Unix-only); a test
  that subclassed `str` to fake `find`/`rfind`; and a test pinning the JSON file's exact
  indentation. Their 3 mutants stay uncaught.
- **Still missed (7).** These are uncaught on purpose: 3 mutator counters Blitz couldn't verify
  a test for (1 likely equivalent), and 4 `_extract_json` edge cases Blitz didn't target.

Two engine fixes came out of this run: project workspaces no longer copy `.env` files (user code
could otherwise read the key from disk), and `from pkg import sibling` no longer makes a test
"relevant" to every module of `pkg` (judging these 74 mutants took 1296s before the fix, 42s after).

Make one for your own project:

```bash
blitz run . --json blitz.json && blitz badge blitz.json --out blitz-badge.json   # commit it, then:
# ![Blitz score](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/OWNER/REPO/main/blitz-badge.json)
```


---
[← Back to the README](../README.md)
