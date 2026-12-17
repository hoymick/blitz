"""Reproducible demo of one completed historical-regression case.

Shows, from the pinned commits in benchmarks/regressions.json and a generated test saved in
benchmarks/regressions_results.json (no AI call needed to replay it):

  1. the baseline miss: the repo's existing tests (without the upstream regression test) pass
     on the buggy commit
  2. the generated test FAILS on the buggy commit and PASSES on the fixed commit
  3. the reviewable patch: the generated test as a diff against the buggy commit

Usage: .venv/bin/python benchmarks/regression_demo.py [--case id] [--method blitz|oneshot]
Writes benchmarks/regression_demo/<test file> and benchmarks/regression_demo.patch.
"""

import argparse
import difflib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "benchmarks"))

import regressions as R  # noqa: E402


def pick_case(results, want=None, method=None):
    for r in results["cases"]:
        if want and r["id"] != want:
            continue
        for m in ([method] if method else ["blitz", "oneshot"]):
            d = r["methods"].get(m) or {}
            for t in d.get("verified_tests") or ([{"test_code": d.get("test_code"), "catch": d.get("catch")}]
                                                 if d.get("catch") else []):
                if t.get("catch") and t.get("test_code"):
                    return r, m, t["test_code"]
    raise SystemExit("no completed case with a catch in benchmarks/regressions_results.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case")
    ap.add_argument("--method", choices=["blitz", "oneshot"])
    args = ap.parse_args()
    spec = json.loads(R.CASES_FILE.read_text())
    results = json.loads(R.OUT_JSON.read_text())
    res, method, test_code = pick_case(results, args.case, args.method)
    case = next(c for c in spec["cases"] if c["id"] == res["id"])
    repo = R.ensure_repo(case["url"], R.WORK / case["repo"])
    base = R.WORK / "demo" / case["id"]
    buggy = R.materialize(repo, case["buggy"], base / "buggy")
    fixed = R.materialize(repo, case["fixed"], base / "fixed")
    R.strip_tests(fixed, case["test_files"], case["regression_tests"])
    python = R.project_python(fixed)

    rel = "tests/test_blitz_regression_demo.py"
    from blitz.project import merge_test_sources
    test_text = merge_test_sources([test_code], "Blitz verified test")

    print(f"Case: {case['id']} — {case['title']}")
    print(f"Repo: {case['url']}  buggy: {case['buggy'][:10]}  fixed: {case['fixed'][:10]}")
    print(f"Method: {method}  scope: {', '.join(case['scope'])}")
    print(f"Upstream regression test (kept out of prompts): {', '.join(case['regression_tests'])}\n")

    # 1) baseline miss: the existing tests (without the upstream regression test) on the buggy commit
    base_run = R.run_pytest(python, buggy, case["test_files"])
    base_ok = R.passed(base_run)
    print(f"1. Baseline (existing tests on the buggy commit): {'PASS' if base_ok else 'FAIL'} — "
          f"{base_run['out'].strip().splitlines()[-1] if base_run['out'].strip() else ''}")
    print(f"   -> the bug shipped with the existing tests green ({base_run['s']} s)\n")

    # 2) the generated test on both commits
    ev = R.evaluate_test(python, buggy, fixed, rel, test_text)
    buggy_line = ev["buggy"]["tail"].strip().splitlines()[-1] if ev["buggy"]["tail"].strip() else ""
    fixed_line = ev["fixed"]["tail"].strip().splitlines()[-1] if ev["fixed"]["tail"].strip() else ""
    print(f"2. Generated test on the BUGGY commit: {'FAILS (good)' if ev['buggy']['failed'] else 'does not fail'} — {buggy_line}")
    print(f"   Generated test on the FIXED commit: {'PASSES (good)' if ev['fixed']['passed'] else 'does not pass'} — {fixed_line}")
    print(f"   -> catch: {'YES' if ev['catch'] else 'NO'}\n")

    # 3) the reviewable patch
    diff = "".join(difflib.unified_diff([], test_text.splitlines(keepends=True),
                                        fromfile="/dev/null", tofile=f"b/{rel}", lineterm="\n"))
    out_dir = ROOT / "benchmarks" / "regression_demo"
    out_dir.mkdir(exist_ok=True)
    (out_dir / Path(rel).name).write_text(test_text)
    (ROOT / "benchmarks" / "regression_demo.patch").write_text(diff)
    print("3. Reviewable patch (benchmarks/regression_demo.patch):\n")
    print(diff)


if __name__ == "__main__":
    main()
