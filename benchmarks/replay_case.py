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
    .venv/bin/python benchmarks/replay_case.py --list               # cases / saved tests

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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="boltons-76e92098de")
    ap.add_argument("--test-id", default="0", help="saved test id: a mutant id or 'regression'")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--python", default=sys.executable)
    args = ap.parse_args()
    tests = saved_tests(None if args.list else args.case)
    if args.list:
        for cid, tid, catch, code in tests:
            print(f"{cid:28s} test-id {str(tid):10s} catch={catch} lines={len(code.splitlines())}")
        return 0
    want = str(args.test_id)
    match = [t for t in tests if str(t[1]) == want]
    if not match:
        print(f"no saved test {want!r} for case {args.case}; try --list")
        return 2
    cid, tid, catch, code = match[0]
    spec = json.loads(CASES.read_text())
    case = next(c for c in spec["cases"] if c["id"] == cid)
    print(f"Case: {cid} — {case['title']}")
    print(f"Repo: {case['url']}")
    print(f"Buggy commit: {case['buggy']}")
    print(f"Fixed commit: {case['fixed']}")
    print(f"Saved test: {cid} test-id {tid} (recorded catch={catch}), {len(code.splitlines())} lines\n")
    repo = ensure_repo(case["url"], WORK / case["repo"], case["fixed"])
    tmp = Path(tempfile.mkdtemp(prefix="blitz-replay-"))
    buggy, fixed = tmp / "buggy", tmp / "fixed"
    try:
        checkout(repo, case["buggy"], buggy)
        checkout(repo, case["fixed"], fixed)
        for tree in (buggy, fixed):
            p = tree / TEST_REL
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(code)
        print("=" * 78)
        print("1) the saved test on the BUGGY commit")
        print("=" * 78)
        rc_b, out_b = run_test(buggy, args.python)
        print(out_b)
        print()
        print("=" * 78)
        print("2) the same test on the FIXED commit")
        print("=" * 78)
        rc_f, out_f = run_test(fixed, args.python)
        print(out_f)
        print()
        buggy_assertion_failure = rc_b != 0 and re.search(r"\b\d+ failed\b", out_b) is not None \
            and re.search(r"\b\d+ error", out_b) is None
        fixed_passes = rc_f == 0 and re.search(r"\b\d+ passed\b", out_f) is not None
        ok = buggy_assertion_failure and fixed_passes
        print(f"buggy: rc={rc_b} assertion failure: {buggy_assertion_failure} ({summary_line(out_b)})")
        print(f"fixed: rc={rc_f} passes: {fixed_passes} ({summary_line(out_f)})")
        print(f"REPLAY {'OK' if ok else 'FAILED'}: "
              + ("the saved test fails on the buggy commit and passes on the fixed commit"
                 if ok else "the saved test did not behave as recorded"))
        return 0 if ok else 1
    finally:
        for tree in (buggy, fixed):
            if tree.exists():
                git(repo, "worktree", "remove", "--force", str(tree), check=False)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
