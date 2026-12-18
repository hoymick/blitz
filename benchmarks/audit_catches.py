"""Audit every saved catching test with the strict classification (no model calls).

For each test recorded as a catch in a results file, re-run the exact saved test on the pinned
buggy and fixed revisions and classify both runs from the runner's own output:

  catch                  buggy: failed with an assertion · fixed: passed with >= 1 test run
  failure_not_assertion  buggy: failed some other way (panic / exception) · fixed: passed
  zero_tests             a run executed 0 tests
  error / timeout / miss as usual

Sources: benchmarks/regressions_results.json (Python, 10 cases), benchmarks/smoke3_results.json
(Python smoke + TypeScript + Rust) and any extra smoke3-format files given with --smoke3-file.

Usage: .venv/bin/python benchmarks/audit_catches.py [--langs python,typescript,rust]
                                                     [--smoke3-file benchmarks/rust_timeout_rerun.json]
Writes benchmarks/audit_catches.json.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "benchmarks"))

import regressions as R  # noqa: E402
import smoke3 as S  # noqa: E402

OUT = ROOT / "benchmarks" / "audit_catches.json"


def audit_regressions():
    """The 10-case Python benchmark: every saved catching test of every arm."""
    spec = {c["id"]: c for c in json.loads(R.CASES_FILE.read_text())["cases"]}
    data = json.loads(R.OUT_JSON.read_text())
    rows = []
    from blitz.project import merge_test_sources
    for res in data["cases"]:
        case = spec[res["id"]]
        tests = []
        for arm in ("oneshot", "blitz"):
            a = res["methods"].get(arm) or {}
            if arm == "oneshot" and a.get("catch") and a.get("test_code"):
                tests.append((arm, "oneshot", a["test_code"]))
            for t in a.get("verified_tests") or []:
                if t.get("catch"):
                    tests.append((arm, str(t["id"]), merge_test_sources([t["test_code"]], "Blitz verified test")))
        if not tests:
            continue
        repo = R.ensure_repo(case["url"], R.WORK / case["repo"])
        base = R.WORK / "audit" / case["id"]
        buggy = R.materialize(repo, case["buggy"], base / "buggy")
        fixed = R.materialize(repo, case["fixed"], base / "fixed")
        R.strip_tests(fixed, case["test_files"], case["regression_tests"])
        scase = {"language": "python", "scope": case["scope"]}
        for arm, tid, code in tests:
            ev = S.eval_test(scase, buggy, fixed, "tests/test_blitz_audit.py", code)
            rows.append({"source": "regressions_results.json", "case": case["id"], "language": "python", "arm": arm,
                         "test_id": tid, "recorded": "catch", "audited": ev["verdict"],
                         "buggy": {k: ev["buggy"].get(k) for k in ("status", "kind", "counts", "why")},
                         "fixed": {k: ev["fixed"].get(k) for k in ("status", "counts")}})
            print(f"{case['id']:28s} {arm:8s} {tid:10s} -> {ev['verdict']:22s} buggy {ev['buggy']['status']}/{ev['buggy'].get('kind')} "
                  f"{ev['buggy'].get('counts')} fixed {ev['fixed']['status']} {ev['fixed'].get('counts')}", flush=True)
    return rows


def audit_smoke3(path, langs, cases_file=None):
    spec = {c["id"]: c for c in json.loads(Path(cases_file or S.CASES_FILE).read_text())["cases"]}
    data = json.loads(Path(path).read_text())
    rows = []
    for res in data["cases"]:
        case = spec.get(res["id"])
        if case is None or case["language"] not in langs:
            continue
        tests = [(arm, t) for arm in ("oneshot", "oneshot_matched", "blitz", "oneshot_token_matched", "blitz_budget", "plain_budget")
                 for t in (res["arms"].get(arm) or {}).get("tests") or []
                 if t.get("catch") or t.get("verdict") in ("failure_not_assertion", "bug_crash", "broken_test")]
        if not tests:
            continue
        _repo, buggy, fixed = S.prepare_trees(case)
        ctx = S._ts_runner(fixed) if case["language"] == "typescript" else None
        for arm, t in tests:
            ev = S.eval_test(case, buggy, fixed, t["file"], t["test_code"], ctx)
            rows.append({"source": Path(path).name, "case": case["id"], "language": case["language"], "arm": arm,
                         "test_id": str(t["id"]), "recorded": t.get("verdict") or "catch", "audited": ev["verdict"],
                         "buggy": {k: ev["buggy"].get(k) for k in ("status", "kind", "counts", "why")},
                         "fixed": {k: ev["fixed"].get(k) for k in ("status", "counts")}})
            print(f"{case['id']:28s} {arm:16s} {str(t['id']):10s} -> {ev['verdict']:22s} buggy {ev['buggy']['status']}/"
                  f"{ev['buggy'].get('kind')} {ev['buggy'].get('counts')} fixed {ev['fixed']['status']} {ev['fixed'].get('counts')}",
                  flush=True)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--langs", default="python,typescript,rust")
    ap.add_argument("--smoke3-file", action="append", default=[],
                    help="results.json or results.json=manifest.json (smoke3 format) to audit")
    ap.add_argument("--out", default=None, help="audit JSON to write (default benchmarks/audit_catches.json)")
    ap.add_argument("--only-files", action="store_true",
                    help="audit only the --smoke3-file results (skip regressions_results.json and smoke3_results.json)")
    args = ap.parse_args()
    global OUT
    if args.out:
        OUT = Path(args.out)
    langs = set(args.langs.split(","))
    rows = json.loads(OUT.read_text())["rows"] if OUT.exists() and not args.only_files else []
    keep = [r for r in rows if r["language"] not in langs]
    # per case: strict (assertion) and strict + bug_crash, per arm — written with the rows
    new = []
    if "python" in langs and not args.only_files:
        new += audit_regressions()
    defaults = [] if args.only_files else [str(ROOT / "benchmarks" / "smoke3_results.json")]
    for f in [*defaults, *args.smoke3_file]:
        path, _, cases = f.partition("=")
        new += audit_smoke3(path, langs, cases or None)
    rows = keep + new
    summary = {}
    for r in rows:
        k = f"{r['source']} · {r['language']}"
        d = summary.setdefault(k, {"recorded_catches": 0})
        d["recorded_catches"] += 1
        d[r["audited"]] = d.get(r["audited"], 0) + 1
    per_case = {}
    for r in rows:
        key = f"{r['source']}|{r['case']}"
        arm = per_case.setdefault(key, {"source": r["source"], "case": r["case"], "language": r["language"], "arms": {}})
        a = arm["arms"].setdefault(r["arm"], {"strict": 0, "bug_crash": 0, "broken_test": 0, "other": 0})
        k = {"catch": "strict", "bug_crash": "bug_crash", "broken_test": "broken_test"}.get(r["audited"], "other")
        a[k] += 1
    OUT.write_text(json.dumps({"rule": "strict catch = assertion failure on buggy AND pass (>= 1 test run) on fixed; "
                               "bug_crash = the code under test raised/panicked on buggy AND the test passes on fixed "
                               "(reported separately); broken_test = missing symbol / import / attribute, or an error "
                               "raised in the test's own code (never a catch)",
                               "summary": summary, "per_case": list(per_case.values()), "rows": rows}, indent=1))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
