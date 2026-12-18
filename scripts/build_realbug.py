"""Bundle the "Real bug" example for live.html: blitz/static/realbug.json (committed).

One real open-source regression from the Python-10 set, chosen by a fixed rule (stated on the
page): the only case where the project's existing tests and every plain-AI baseline missed the
bug in every run, and Blitz caught it in both runs. Everything here is copied from files that
already exist (no AI call, no benchmark run):

  - the case (repo, commits, fix title)            benchmarks/regressions.json
  - the buggy / fixed source files, unmodified     the benchmark's checkouts (benchmarks/.work/smoke3/<id>)
  - the existing tests (upstream regression tests  the same checkout's tests/, as the benchmark's
    removed, exactly what the benchmark ran)        "existing tests" arm ran them
  - Blitz's saved catching test                    benchmarks/after_python10_v2_merged.json
  - every arm's recorded verdict, both runs        after_python10_v2_merged.json, regressions_results.json

Usage: .venv/bin/python scripts/build_realbug.py   (needs the benchmark checkouts; run
benchmarks/smoke3.py's prepare_trees once if they are missing)
"""

import difflib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASE_ID = "boltons-76e92098de"
OUT = ROOT / "blitz" / "static" / "realbug.json"
# the package files the test imports, per version (tableutils imports .typeutils)
FILES = ["boltons/__init__.py", "boltons/typeutils.py", "boltons/tableutils.py"]
ARMS_AFTER = {"existing": "Existing tests", "oneshot": "Plain AI, 1 call", "oneshot_matched": "Plain AI, 6 calls",
              "oneshot_token_matched": "Plain AI, same tokens as Blitz", "blitz": "Blitz"}


def main():
    spec = {c["id"]: c for c in json.loads((ROOT / "benchmarks" / "regressions.json").read_text())["cases"]}
    case = spec[CASE_ID]
    trees = ROOT / "benchmarks" / ".work" / "smoke3" / CASE_ID
    if not (trees / "buggy").exists():
        sys.exit(f"build_realbug: no checkout at {trees} (run the benchmark's prepare_trees for {CASE_ID})")
    after = {c["id"]: c for c in json.loads((ROOT / "benchmarks" / "after_python10_v2_merged.json").read_text())["cases"]}
    before = {c["id"]: c for c in json.loads((ROOT / "benchmarks" / "regressions_results.json").read_text())["cases"]}
    a, b = after[CASE_ID], before[CASE_ID]
    test = next(t for t in a["arms"]["blitz"]["tests"] if t.get("verdict") == "catch")
    existing_rel = case["test_files"][0]
    versions = {}
    for v in ("buggy", "fixed"):
        versions[v] = {f: (trees / v / f).read_text() for f in FILES}
    src = "boltons/tableutils.py"
    diff = "".join(difflib.unified_diff(versions["buggy"][src].splitlines(True), versions["fixed"][src].splitlines(True),
                                        f"a/{src} ({case['buggy'][:10]}, buggy)", f"b/{src} ({case['fixed'][:10]}, fixed)", n=2))
    data = {
        "id": CASE_ID, "set": "Python-10 historical regressions (benchmarks/regressions.json)",
        "repo": case["repo"], "url": case["url"], "title": case["title"],
        "buggy": case["buggy"], "fixed": case["fixed"],
        "buggy_url": f"{case['url']}/commit/{case['buggy']}", "fixed_url": f"{case['url']}/commit/{case['fixed']}",
        "license": "boltons © Mahmoud Hashemi, BSD 3-clause licence; files bundled unmodified",
        "files": versions, "diff": diff,
        # the fast check (MicroPython) leaves these out; pytest always runs every file unmodified
        "fast_skip": {"boltons/typeutils.py": "needs sys._getframe, which MicroPython lacks; tableutils then uses its "
                                              "own fallback sentinel (its `except ImportError` branch)"},
        "existing_tests": {"path": existing_rel, "code": (trees / "fixed" / existing_rel).read_text()},
        "blitz_test": {"path": "tests/test_blitz_tableutils.py", "code": test["test_code"],
                       "source": f"benchmarks/after_python10_v2_merged.json, Blitz arm, saved test #{test['id']} "
                                 "(Dec 18 run; the boltons cases were rerun after the usage cap cleared)"},
        "recorded": {
            "after": {ARMS_AFTER[k]: bool((a["arms"].get(k) or {}).get("catch")) for k in ARMS_AFTER},
            "before": {"Existing tests": bool(b["methods"]["existing"].get("catch")),
                       "Plain AI, 1 call": bool(b["methods"]["oneshot"].get("catch")),
                       "Blitz": bool(b["methods"]["blitz"].get("catch"))},
        },
    }
    rec = data["recorded"]
    # the selection rule, asserted: every baseline missed in both runs, Blitz caught in both
    assert rec["after"]["Blitz"] and rec["before"]["Blitz"], rec
    assert not any(v for k, v in rec["after"].items() if k != "Blitz"), rec
    assert not any(v for k, v in rec["before"].items() if k != "Blitz"), rec
    OUT.write_text(json.dumps(data, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
