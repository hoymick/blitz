"""Replay one saved Blitz catch on a historical bug — no API key, no AI call.

It takes the exact generated test saved in benchmarks/regressions_results.json, checks out the pinned buggy
and fixed commits into temporary directories, and runs that same test on both.

The replay succeeds only when:
  * the BUGGY commit fails with the expected assertion failure (pytest "1 failed"), and
  * the FIXED commit passes (pytest "1 passed").
A setup, import or collection error (pytest "error") fails the replay.

Usage:
    .venv/bin/python benchmarks/replay_case.py                      # boltons-76e92098de, test 0
    .venv/bin/python benchmarks/replay_case.py --case more-itertools-1f0053e0d9 --test-id regression
    .venv/bin/python benchmarks/replay_case.py --batch              # the two cases Blitz caught, one-shot missed
    .venv/bin/python benchmarks/replay_case.py --smoke3 [--case ID] [--arm oneshot|blitz|all]
    .venv/bin/python benchmarks/replay_case.py --lang python|typescript|rust   # one command per language
    .venv/bin/python benchmarks/replay_case.py --list               # cases / saved tests

`--lang` is the one documented command per language (no API key, zero model calls):
  python      the saved Python catches of the 10-case benchmark (regressions_results.json)
  typescript  every saved test of the TypeScript cases in smoke3_results.json (Vitest)
  rust        every saved test of the Rust cases in smoke3_results.json (cargo test)
Each replayed test prints the buggy outcome and the fixed outcome, is compared with the recorded
result, and the command exits nonzero if any test differs from what was recorded (or if the
language has no qualifying catch at all: replay status incomplete).

`--smoke3` replays the three-case smoke benchmark (benchmarks/smoke3_cases.json +
smoke3_results.json): Python with pytest, TypeScript with the project's Vitest, Rust with cargo
test. It prints one verdict per saved test and arm: PASS (assertion failure on buggy, pass on
fixed), MISS (not a catch), or ERROR (build/import/collection error or timeout). No model calls.

`--batch` replays every case where Blitz caught the bug and one-shot missed it, using the exact
saved Blitz test with the fewest lines (ties: mutant tests before the regression pass). It prints
one outcome per case: PASS (assertion failure on buggy, pass on fixed), MISSING (no saved
catching test), or ERROR (setup / import / collection error or unexpected result). Exit code 0
only when every case passes.

Needs: git and network access the first time (a small clone of the repo is cached in
benchmarks/.work/regressions/), and pytest in the Python you run it with (it is in .venv).
The replayed repos (boltons, more-itertools, toolz) have no runtime dependencies.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "benchmarks" / ".work" / "regressions"
CASES = ROOT / "benchmarks" / "regressions.json"
RESULTS = ROOT / "benchmarks" / "regressions_results.json"
TEST_REL = "tests/test_blitz_replay.py"


def git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:3])}: {r.stderr.strip()[:300]}")
    return r.stdout


def ensure_repo(url, dest, commit):
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        print(f"cloning {url} (first run only, cached in {dest.relative_to(ROOT)})…", flush=True)
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", "--no-checkout", url, str(dest)], check=True)
    have = subprocess.run(["git", "-C", str(dest), "cat-file", "-e", f"{commit}^{{commit}}"],
                          capture_output=True).returncode == 0
    if not have:
        git(dest, "fetch", "--quiet", "depth=1", "origin", commit)
    return dest


def checkout(repo, commit, dest):
    git(repo, "worktree", "prune")
    git(repo, "worktree", "add", "--force", "--detach", str(dest), commit)
    head = git(dest, "rev-parse", "HEAD").strip()
    if head != commit:
        raise RuntimeError(f"checkout mismatch: wanted {commit}, got {head}")
    return head


def run_test(tree, python):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"),
           "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([python, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider", "-o", "addopts=",
                        TEST_REL], cwd=tree, capture_output=True, text=True, timeout=180, env=env)
    out = ((r.stdout or "") + (r.stderr or "")).strip()
    return r.returncode, out


def summary_line(out):
    lines = [l for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else ""


def saved_tests(case_id=None):
    data = json.loads(RESULTS.read_text())
    out = []
    for c in data["cases"]:
        if case_id and c["id"] != case_id:
            continue
        for t in c["methods"]["blitz"].get("verified_tests", []):
            out.append((c["id"], t["id"], bool(t["catch"]), t["test_code"]))
    return out


def replay_one(case_id, test_id, python, quiet=False):
    """Replay one saved test; returns {case, test_id, outcome: PASS|MISSING|ERROR, detail}."""
    spec = json.loads(CASES.read_text())
    case = next((c for c in spec["cases"] if c["id"] == case_id), None)
    if case is None:
        return {"case": case_id, "test_id": str(test_id), "outcome": "MISSING", "detail": "case not in regressions.json"}
    saved = [t for t in saved_tests(case_id) if str(t[1]) == str(test_id)]
    if not saved:
        return {"case": case_id, "test_id": str(test_id), "outcome": "MISSING", "detail": "no saved test artifact for this id"}
    _cid, _tid, recorded_catch, code = saved[0]
    if not recorded_catch:
        return {"case": case_id, "test_id": str(test_id), "outcome": "ERROR",
                "detail": "saved test was not recorded as a catch"}
    print(f"Case: {case_id} — {case['title']}")
    print(f"Repo: {case['url']}")
    print(f"Buggy commit: {case['buggy']}")
    print(f"Fixed commit: {case['fixed']}")
    print(f"Saved test: {case_id} test-id {test_id}, {len(code.splitlines())} lines\n")
    repo = ensure_repo(case["url"], WORK / case["repo"], case["fixed"])
    tmp = Path(tempfile.mkdtemp(prefix="blitz-replay-"))
    buggy, fixed = tmp / "buggy", tmp / "fixed"
    try:
        try:
            checkout(repo, case["buggy"], buggy)
            checkout(repo, case["fixed"], fixed)
            for tree in (buggy, fixed):
                p = tree / TEST_REL
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(code)
        except Exception as exc:  # noqa: BLE001 - a setup failure is an ERROR outcome, not a pass
            print(f"SETUP ERROR: {exc}")
            return {"case": case_id, "test_id": str(test_id), "outcome": "ERROR", "detail": f"setup: {exc}"}
        print("=" * 78)
        print("1) the saved test on the BUGGY commit")
        print("=" * 78)
        rc_b, out_b = run_test(buggy, python)
        print(out_b)
        print()
        print("=" * 78)
        print("2) the same test on the FIXED commit")
        print("=" * 78)
        rc_f, out_f = run_test(fixed, python)
        print(out_f)
        print()
        collection_error = re.search(r"\b\d+ error", out_b) is not None or re.search(r"\b\d+ error", out_f) is not None
        buggy_assertion_failure = rc_b != 0 and re.search(r"\b\d+ failed\b", out_b) is not None and not collection_error
        fixed_passes = rc_f == 0 and re.search(r"\b\d+ passed\b", out_f) is not None
        if collection_error:
            outcome, detail = "ERROR", "import/collection error (pytest 'error')"
        elif buggy_assertion_failure and fixed_passes:
            outcome, detail = "PASS", "fails with an assertion on buggy, passes on fixed"
        else:
            outcome = "ERROR"
            detail = f"unexpected result: buggy rc={rc_b} ({summary_line(out_b)}), fixed rc={rc_f} ({summary_line(out_f)})"
        print(f"buggy: rc={rc_b} assertion failure: {buggy_assertion_failure} ({summary_line(out_b)})")
        print(f"fixed: rc={rc_f} passes: {fixed_passes} ({summary_line(out_f)})")
        print(f"OUTCOME {outcome}: {detail}")
        return {"case": case_id, "test_id": str(test_id), "outcome": outcome, "detail": detail}
    finally:
        for tree in (buggy, fixed):
            if tree.exists():
                git(repo, "worktree", "remove", "--force", str(tree), check=False)
        shutil.rmtree(tmp, ignore_errors=True)


def batch_cases():
    """Cases Blitz caught and one-shot missed, with the simplest saved catching Blitz test."""
    data = json.loads(RESULTS.read_text())
    out = []
    for c in data["cases"]:
        m = c["methods"]
        if not m.get("blitz", {}).get("catch") or m.get("oneshot", {}).get("catch"):
            continue
        catching = [t for t in m["blitz"].get("verified_tests", []) if t.get("catch") and t.get("test_code")]
        if not catching:
            out.append((c["id"], None, "no saved catching test"))
            continue
        catching.sort(key=lambda t: (len(t["test_code"].splitlines()), 1 if t["id"] == "regression" else 0, str(t["id"])))
        out.append((c["id"], catching[0]["id"], None))
    return out


ALL_ARMS = ("oneshot", "oneshot_matched", "blitz", "oneshot_token_matched", "blitz_budget", "plain_budget")


def _lang_status(cases):
    """Per-language summary of the smoke3 results: cases, catches, replay status."""
    out = {}
    for c in cases:
        lang = c["language"]
        d = out.setdefault(lang, {"cases": 0, "caught": 0, "tests": 0, "catches": 0})
        d["cases"] += 1
        arms = ("oneshot", "oneshot_matched", "blitz", "oneshot_token_matched", "blitz_budget", "plain_budget")
        if any((c["arms"].get(a) or {}).get("catch") for a in arms):
            d["caught"] += 1
        for arm in arms:
            for t in (c["arms"].get(arm) or {}).get("tests") or []:
                d["tests"] += 1
                d["catches"] += 1 if t.get("catch") else 0
    return out


def smoke3_replay(case_id=None, arm="all", lang=None, results_file=None, cases_file=None):
    """Replay the saved tests of a smoke3-format benchmark (no model calls) for one language or all."""
    import smoke3 as S3
    spec = json.loads((Path(cases_file) if cases_file else ROOT / "benchmarks" / "smoke3_cases.json").read_text())
    rpath = Path(results_file) if results_file else (ROOT / "benchmarks" / "smoke3_results.json")
    if not rpath.is_absolute():
        rpath = ROOT / rpath
    results = json.loads(rpath.read_text())
    by_id = {c["id"]: c for c in results["cases"]}
    verdicts, mismatches = [], 0
    status = _lang_status(results["cases"])
    if lang:
        st = status.get(lang)
        if not st:
            print(f"{lang}: no cases in smoke3_results.json")
            return 2
        print(f"{lang}: {st['cases']} cases, {st['caught']} with a catch, {st['catches']} catching test(s) of {st['tests']} saved")
        if st["catches"] == 0:
            print(f"{lang}: NO QUALIFYING CATCH in the saved results — replay status: incomplete (nothing to replay).")
            return 2
    for case in spec["cases"]:
        if case_id and case["id"] != case_id:
            continue
        if lang and case["language"] != lang:
            continue
        saved = by_id.get(case["id"])
        if saved is None:
            verdicts.append((case["id"], "-", "-", "MISSING", "no saved result for this case"))
            mismatches += 1
            continue
        print("#" * 78)
        print(f"# {case['id']} ({case['language']}, {case['runner']})  buggy {case['buggy'][:10]} -> fixed {case['fixed'][:10]}")
        print("#" * 78)
        repo, buggy, fixed = S3.prepare_trees(case)
        ctx = S3._ts_runner(fixed) if case["language"] == "typescript" else None
        arms = [a for a in ALL_ARMS if a in saved["arms"]] if arm == "all" else [arm]
        for a in arms:
            tests = saved["arms"].get(a, {}).get("tests") or []
            if not tests:
                # the arm produced no saved tests for this case (recorded as a miss or incomplete run):
                # nothing to replay; not a mismatch
                arm_res = saved["arms"].get(a, {})
                msg = arm_res.get("error") or (f"recorded {arm_res.get('status') or 'no catch'}, no verified tests saved")
                print(f"  MISSING  {case['id']} {a}: no saved test — {msg}")
                verdicts.append((case["id"], a, "-", "MISSING", str(msg)[:80]))
                continue
            for t in tests:
                if t.get("verdict") == "timeout" and "not scored" in (t.get("error") or ""):
                    print(f"  SKIP  {case['id']} {a} test-id {t['id']} — not scored in the benchmark (arm deadline)")
                    verdicts.append((case["id"], a, t["id"], "NOT_SCORED", "not scored within the arm's cap"))
                    continue
                ev = S3.eval_test(case, buggy, fixed, t["file"], t["test_code"], ctx)
                outcome = {"catch": "PASS", "miss": "MISS", "zero_tests": "ZERO_TESTS", "timeout": "TIMEOUT",
                           "bug_crash": "BUG_CRASH", "broken_test": "BROKEN_TEST"}.get(ev["verdict"], "ERROR")
                rec_v = t.get("verdict")
                if rec_v is None:   # results written before verdicts existed: the old binary outcome
                    rec_v = "catch" if t.get("catch") else ("error" if (t.get("error") or "").startswith(("build", "timeout")) else "miss")
                recorded = {"catch": "PASS", "miss": "MISS", "zero_tests": "ZERO_TESTS", "timeout": "TIMEOUT",
                            "bug_crash": "BUG_CRASH", "broken_test": "BROKEN_TEST",
                            "failure_not_assertion": "NOT_ASSERTION"}.get(rec_v, "ERROR")
                # results recorded before the split stored one "failure_not_assertion" group
                same = outcome == recorded or (recorded == "NOT_ASSERTION" and outcome in ("BUG_CRASH", "BROKEN_TEST"))
                mismatches += 0 if same else 1
                b_line = S3._tail_line(ev["buggy"].get("tail", ""), ev["buggy"].get("counts"), ev["buggy"].get("kind"))
                f_line = S3._tail_line(ev["fixed"].get("tail", ""), ev["fixed"].get("counts"))
                print(f"  {outcome:5s} {case['id']} {a} test-id {t['id']}")
                print(f"        buggy: {ev['buggy']['status']} — {b_line}")
                print(f"        fixed: {ev['fixed']['status']} — {f_line}")
                print(f"        recorded: {recorded} · matches recorded result: {'yes' if same else 'NO'}")
                verdicts.append((case["id"], a, t["id"], outcome, f"buggy {ev['buggy']['status']} / fixed {ev['fixed']['status']} · recorded {recorded}"))
    print("=" * 78)
    print("REPLAY SUMMARY")
    print("=" * 78)
    for cid, a, tid, outcome, detail in verdicts:
        print(f"  {outcome:7s} {cid} {a} test-id {tid} — {detail}")
    passed = sum(1 for v in verdicts if v[3] == "PASS")
    print(f"{passed}/{len(verdicts)} replayed tests pass (PASS = the exact saved test fails with an assertion on the "
          "buggy revision and passes (>= 1 test run) on the fixed one; BUG_CRASH is reported separately; BROKEN_TEST, ZERO_TESTS, ERROR, TIMEOUT never count)")
    print(f"mismatches vs recorded results: {mismatches}")
    any_pass = any(v[3] == "PASS" for v in verdicts)
    return 0 if verdicts and mismatches == 0 and any_pass else 1


def python_lang_replay(case_id=None):
    """--lang python: replay the saved Python catches of the 10-case benchmark (no model calls)."""
    cases = batch_cases()
    if case_id:
        cases = [c for c in cases if c[0] == case_id] or [(case_id, "0", None)]
    results, bad = [], 0
    for cid, tid, problem in cases:
        print("#" * 78)
        print(f"# python case {cid} (test-id {tid})")
        print("#" * 78)
        if tid is None:
            print(f"  MISSING  {cid}: {problem}")
            results.append((cid, "MISSING", problem))
            bad += 1
            continue
        r = replay_one(cid, tid, sys.executable)
        results.append((cid, r["outcome"], r["detail"]))
        bad += 0 if r["outcome"] == "PASS" else 1
    print("=" * 78)
    print("PYTHON REPLAY SUMMARY")
    print("=" * 78)
    for cid, outcome, detail in results:
        print(f"  {outcome:7s} {cid} — {detail}")
    print(f"{sum(1 for r in results if r[1] == 'PASS')}/{len(results)} passed")
    return 0 if results and bad == 0 else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="boltons-76e92098de")
    ap.add_argument("--test-id", default="0", help="saved test id: a mutant id or 'regression'")
    ap.add_argument("--batch", action="store_true", help="replay the cases Blitz caught and one-shot missed")
    ap.add_argument("--smoke3", action="store_true", help="replay the smoke benchmark (all languages)")
    ap.add_argument("--lang", choices=["python", "typescript", "rust"], default=None,
                    help="one command per language: replay its saved tests (no API key, zero model calls)")
    ap.add_argument("--arm", default="all", choices=["all", *ALL_ARMS])
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--cases", default=None,
                    help="case manifest for --lang/--smoke3 (default benchmarks/smoke3_cases.json), "
                         "e.g. benchmarks/heldout_cases.json")
    ap.add_argument("--results", default=None,
                    help="smoke3 results JSON to replay from (default benchmarks/smoke3_results.json), "
                         "e.g. benchmarks/rust_timeout_rerun.json")
    args = ap.parse_args()
    if args.list:
        for cid, tid, catch, code in saved_tests(None):
            print(f"{cid:28s} test-id {str(tid):10s} catch={catch} lines={len(code.splitlines())}")
        return 0
    if args.lang == "python":
        return python_lang_replay(None if args.case == "boltons-76e92098de" else args.case)
    if args.lang:
        return smoke3_replay(None if args.case == "boltons-76e92098de" else args.case, args.arm, args.lang, args.results,
                             args.cases)
    if args.smoke3:
        return smoke3_replay(None if args.case == "boltons-76e92098de" else args.case, args.arm, None, args.results,
                             args.cases)
    if args.batch:
        cases = batch_cases()
        results = []
        for cid, tid, problem in cases:
            print("#" * 78)
            print(f"# batch case {cid}" + (f" (test-id {tid})" if tid is not None else ""))
            print("#" * 78)
            if tid is None:
                print(f"OUTCOME MISSING: {problem}")
                results.append({"case": cid, "test_id": None, "outcome": "MISSING", "detail": problem})
            else:
                results.append(replay_one(cid, tid, args.python))
            print()
        print("=" * 78)
        print("BATCH SUMMARY")
        print("=" * 78)
        for r in results:
            print(f"  {r['outcome']:7s} {r['case']} test-id {r['test_id']} — {r['detail']}")
        passed = sum(1 for r in results if r["outcome"] == "PASS")
        print(f"{passed}/{len(results)} passed"
              + (f" · missing: {', '.join(r['case'] for r in results if r['outcome'] == 'MISSING')}"
                 if any(r["outcome"] == "MISSING" for r in results) else "")
              + (f" · errors: {', '.join(r['case'] for r in results if r['outcome'] == 'ERROR')}"
                 if any(r["outcome"] == "ERROR" for r in results) else ""))
        return 0 if results and passed == len(results) else 1
    tests = saved_tests(args.case)
    want = str(args.test_id)
    match = [t for t in tests if str(t[1]) == want]
    if not match:
        print(f"MISSING: no saved test {want!r} for case {args.case}; try --list")
        return 2
    r = replay_one(args.case, args.test_id, args.python)
    return 0 if r["outcome"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
