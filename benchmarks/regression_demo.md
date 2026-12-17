# Regression demo — one completed case, replayed

Run: `.venv/bin/python benchmarks/regression_demo.py --method blitz` (picks the first case with a Blitz catch in [regressions_results.json](regressions_results.json))

```
  Case: more-itertools-7807902599 — Validate platform range before random_product consumes inputs
  Repo: https://github.com/more-itertools/more-itertools  buggy: e3f79f4fde  fixed: 7807902599
  Method: blitz  scope: more_itertools/recipes.py
  Upstream regression test (kept out of prompts): tests/test_recipes.py::RandomProductTests::test_zero_repeat_does_not_open_input, tests/test_recipes.py::RandomProductTests::test_zero_repeat_preserves_input
  
  1. Baseline (existing tests on the buggy commit): PASS — 145 passed, 9876 subtests passed in 10.74s
     -> the bug shipped with the existing tests green (11.48 s)
  
  2. Generated test on the BUGGY commit: FAILS (good) — 1 failed in 0.05s
     Generated test on the FIXED commit: PASSES (good) — 1 passed in 0.14s
     -> catch: YES
  
  3. Reviewable patch (benchmarks/regression_demo.patch):
  
  --- /dev/null
  +++ b/tests/test_blitz_regression_demo.py
  @@ -0,0 +1,13 @@
  +"""Blitz verified test
  +
  +Each test was verified: it passes on the current code and fails on the planted bug it targets.
  +"""
  +
  +
  +def test_blitz_1_lower_repeat_boundary():
  +    import pytest
  +    from sys import maxsize
  +    from more_itertools.recipes import random_product
  +
  +    with pytest.raises(ValueError):
  +        random_product('abc', repeat=-maxsize - 1)
  
```

The test file is in [regression_demo/](regression_demo/) and the patch in [regression_demo.patch](regression_demo.patch).
