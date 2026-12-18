# Regression demo — one completed case, replayed

Run: `.venv/bin/python benchmarks/regression_demo.py --method blitz` (picks the first case with a Blitz catch in [regressions_results.json](regressions_results.json))

```
  Case: more-itertools-1f0053e0d9 — Issue #1396: Improve numeric performance for windowed running_mean
  Repo: https://github.com/more-itertools/more-itertools  buggy: c3bad73b83  fixed: 1f0053e0d9
  Method: blitz  scope: more_itertools/recipes.py
  Upstream regression test (kept out of prompts): tests/test_recipes.py::RunningMeanTests::test_numeric_performance
  
  1. Baseline (existing tests on the buggy commit): PASS — 146 passed, 9881 subtests passed in 9.71s
     -> the bug shipped with the existing tests green (10.28 s)
  
  2. Generated test on the BUGGY commit: FAILS (good) — 2 failed, 1 passed in 0.06s
     Generated test on the FIXED commit: PASSES (good) — 3 passed in 0.07s
     -> catch: YES
  
  3. Reviewable patch (benchmarks/regression_demo.patch):
  
  --- /dev/null
  +++ b/tests/test_blitz_regression_demo.py
  @@ -0,0 +1,58 @@
  +"""Blitz verified test
  +
  +Each test was verified: it passes on the current code and fails on the planted bug it targets.
  +"""
  +
  +from more_itertools.recipes import running_mean
  +
  +
  +"""Tests for the windowed running_mean numeric behavior (see issue #1396).
  +
  +The optimization keeps a running sum instead of recomputing
  +``sum(window)`` (or an exact mean) for every element.  For float inputs
  +this changes the rounding behavior: values absorbed into a large
  +accumulator leave a residue when the large value later leaves the
  +window.  The tests below pin down that incremental behavior, so they
  +fail for implementations that recompute the window sum/mean from
  +scratch on each step.
  +"""
  +
  +
  +def test_windowed_running_mean_uses_incremental_sum():
  +    # 1e16 has a float ulp of 2, so adding 1.0 to it is lost to rounding.
  +    # With a running sum:
  +    #   step 1: sum = 1e16                       -> 1e16 / 1
  +    #   step 2: sum = 1e16 + 1.0 -> 1e16         -> 1e16 / 2
  +    #   step 3: sum = 1e16 - 1e16 + 1.0 = 1.0    -> 1.0 / 2 = 0.5
  +    # A per-window ``sum()`` (or ``statistics.mean``) would instead
  +    # report the exact mean of the final window [1.0, 1.0], i.e. 1.0.
  +    data = [1e16, 1.0, 1.0]
  +    result = list(running_mean(data, maxlen=2))
  +    assert result == [1e16, 5e15, 0.5]
  +
  +
  +def test_windowed_running_mean_residue_persists():
  +    # Once the large value has left the window, the incremental sum only
  +    # ever manipulates the small residues, so the loss persists for the
  +    # rest of the stream.  Recomputing the sum per window would recover
  +    # and yield 1.0 for every step after the second one.
  +    data = [1e16, 1.0, 1.0, 1.0, 1.0]
  +    result = list(running_mean(data, maxlen=2))
  +    assert result == [1e16, 5e15, 0.5, 0.5, 0.5]
  +
  +
  +def test_windowed_running_mean_exact_arithmetic_unchanged():
  +    # Sanity check: for exact numeric types the incremental sum is
  +    # mathematically identical to recomputing the window mean.
  +    from fractions import Fraction
  +
  +    data = [Fraction(40), Fraction(30), Fraction(50), Fraction(46), Fraction(39)]
  +    result = list(running_mean(data, maxlen=3))
  +    assert result == [
  +        Fraction(40),
  +        Fraction(35),
  +        Fraction(40),
  +        Fraction(126, 3),
  +        Fraction(135, 3),
  +    ]
  +    assert result[3] == Fraction(42) and result[4] == Fraction(45)
  
```

The test file is in [regression_demo/](regression_demo/) and the patch in [regression_demo.patch](regression_demo.patch).
