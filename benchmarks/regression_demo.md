# Regression demo — one completed case, replayed

Run: `.venv/bin/python benchmarks/regression_demo.py --case toolz-d2eba0374a --method blitz`

```
  Case: toolz-d2eba0374a — Fix interpose([]) raising StopIteration (#635)
  Repo: https://github.com/pytoolz/toolz  buggy: 55ce42dc3b  fixed: d2eba0374a
  Method: blitz  scope: toolz/itertoolz.py
  Upstream regression test (kept out of prompts): toolz/tests/test_itertoolz.py::test_interpose_empty
  
  1. Baseline (existing tests on the buggy commit): PASS — 50 passed in 0.24s
     -> the bug shipped with the existing tests green (0.66 s)
  
  2. Generated test on the BUGGY commit: FAILS (good) — 1 failed in 0.04s
     Generated test on the FIXED commit: PASSES (good) — 1 passed in 0.04s
     -> catch: YES
  
  3. Reviewable patch (benchmarks/regression_demo.patch):
  
  --- /dev/null
  +++ b/tests/test_blitz_regression_demo.py
  @@ -0,0 +1,10 @@
  +"""Blitz verified test
  +
  +Each test was verified: it passes on the current code and fails on the planted bug it targets.
  +"""
  +
  +
  +def test_blitz_4_interpose_empty():
  +    from toolz.itertoolz import interpose
  +
  +    assert list(interpose("a", [])) == []
  
```

The test file is in [regression_demo/](regression_demo/) and the patch in [regression_demo.patch](regression_demo.patch).
