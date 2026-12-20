"""Bundle the "Real bug" examples for live.html (committed JSON, built from files that exist):

  blitz/static/realbug.json     Python   boltons-76e92098de   (live.html?example=realbug)
  blitz/static/realbug-ts.json  TypeScript  ts-ufo-4d024df    (live.html?example=realbug-ts)

The Python case:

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

The TypeScript case: the only one of the 4 TypeScript smoke cases that Blitz caught in both runs
while the existing tests, plain one-shot and plain six-call (first run: min(6, Blitz's calls))
all missed; the token-matched arm was not run for TypeScript. Its files: ufo's src/*.ts at both
commits (unmodified), the existing tests (the buggy commit's test/query.test.ts, as the
benchmark ran them), Blitz's catching tests from benchmarks/after_smoke7_results.json.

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


def build_python():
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
    # real pytest (CPython) on both commits, run here at build time with the page's own runner
    # (blitz_live.run_project): shown on the page as "recorded at build" until the visitor
    # confirms with full pytest in the browser
    import tempfile
    sys.path.insert(0, str(ROOT / "site_src" / "py"))
    sys.path.insert(0, str(ROOT))
    import blitz_live
    blitz_live.WORK = tempfile.mkdtemp(prefix="blitz-realbug-")
    tests = {data["existing_tests"]["path"]: data["existing_tests"]["code"], data["blitz_test"]["path"]: data["blitz_test"]["code"]}
    data["build_pytest"] = {}
    for v in ("buggy", "fixed"):
        r = blitz_live.run_project(versions[v], tests)
        data["build_pytest"][v] = {k: {x: f[x] for x in ("passed", "failed", "errors", "exc_kinds", "output")}
                                   for k, f in r["per_file"].items()}
    # the exact command the page's "Full pytest run (recorded)" block replayed (blitz_live.run_project)
    data["pytest_cmd"] = "python -m pytest <test-file> -q --no-header -p no:cacheprovider --import-mode=importlib -rN"
    bp = data["build_pytest"]
    assert bp["buggy"][data["blitz_test"]["path"]]["failed"] == 1 and bp["buggy"][data["blitz_test"]["path"]]["exc_kinds"] == ["AssertionError"], bp
    assert bp["fixed"][data["blitz_test"]["path"]]["passed"] == 1 and bp["buggy"][data["existing_tests"]["path"]]["failed"] == 0, bp
    rec = data["recorded"]
    # the selection rule, asserted: every baseline missed in both runs, Blitz caught in both
    assert rec["after"]["Blitz"] and rec["before"]["Blitz"], rec
    assert not any(v for k, v in rec["after"].items() if k != "Blitz"), rec
    assert not any(v for k, v in rec["before"].items() if k != "Blitz"), rec
    OUT.write_text(json.dumps(data, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB)")


TS_CASE = "ts-ufo-4d024df"
TS_OUT = ROOT / "blitz" / "static" / "realbug-ts.json"


def build_ts():
    spec = {c["id"]: c for c in json.loads((ROOT / "benchmarks" / "smoke3_cases.json").read_text())["cases"]}
    case = spec[TS_CASE]
    trees = ROOT / "benchmarks" / ".work" / "smoke3" / TS_CASE
    if not (trees / "buggy").exists():
        sys.exit(f"build_realbug: no checkout at {trees} (run the benchmark's prepare_trees for {TS_CASE})")
    after = {c["id"]: c for c in json.loads((ROOT / "benchmarks" / "after_smoke7_results.json").read_text())["cases"]}
    before = {c["id"]: c for c in json.loads((ROOT / "benchmarks" / "smoke3_results.json").read_text())["cases"]}
    a, b = after[TS_CASE], before[TS_CASE]
    tests = [t for t in a["arms"]["blitz"]["tests"] if t.get("verdict") == "catch"]
    versions = {v: {f"src/{p.name}": p.read_text() for p in sorted((trees / v / "src").glob("*.ts"))}
                for v in ("buggy", "fixed")}
    diff = ""
    for rel in sorted(versions["fixed"]):
        if versions["buggy"].get(rel) != versions["fixed"][rel]:
            diff += "".join(difflib.unified_diff(
                versions["buggy"].get(rel, "").splitlines(True), versions["fixed"][rel].splitlines(True),
                f"a/{rel} ({case['buggy'][:7]}, buggy)", f"b/{rel} ({case['fixed'][:7]}, fixed)", n=2))
    existing_rel = case["test_files"][0]
    data = {
        "id": TS_CASE, "language": "typescript",
        "set": "TypeScript smoke cases (benchmarks/smoke3_cases.json, 4 ufo bug fixes)",
        "repo": case["repo"], "url": case["url"],
        "title": "parseQuery: build the result on a null-prototype object",
        "buggy": case["buggy"], "fixed": case["fixed"],
        "buggy_url": f"{case['url']}/commit/{case['buggy']}", "fixed_url": f"{case['url']}/commit/{case['fixed']}",
        "license": "ufo (unjs) — MIT licence; files bundled unmodified",
        "files": versions, "diff": diff,
        "existing_tests": {"path": existing_rel,
                           "code": _existing_ts_tests(trees, existing_rel)},
        "blitz_tests": [{"path": t["file"], "code": t["test_code"], "id": t["id"],
                         "source": f"benchmarks/after_smoke7_results.json, Blitz arm, saved test #{t['id']} (Dec 18 run)"}
                        for t in tests],
        "recorded": {
            "rows": ["Existing tests", "Plain AI, 1 call", "Plain AI, 6 calls", "Plain AI, same tokens as Blitz", "Blitz"],
            "before": {"Existing tests": bool(b["arms"]["existing"].get("catch")),
                       "Plain AI, 1 call": bool(b["arms"]["oneshot"].get("catch")),
                       "Plain AI, 6 calls": bool(b["arms"]["oneshot_matched"].get("catch")),
                       "Blitz": bool(b["arms"]["blitz"].get("catch"))},
            "after": {"Existing tests": bool(a["arms"]["existing"].get("catch")),
                      "Plain AI, 1 call": bool(a["arms"]["oneshot"].get("catch")),
                      "Plain AI, 6 calls": bool(a["arms"]["oneshot_matched"].get("catch")),
                      "Blitz": bool(a["arms"]["blitz"].get("catch"))},
            "notes": {"Plain AI, 6 calls": "first run: min(6, Blitz's calls) one-shot calls; Dec 18 run: 6 calls",
                      "Plain AI, same tokens as Blitz": "not run for TypeScript (either run)"},
        },
    }
    rec = data["recorded"]
    assert rec["after"]["Blitz"] and rec["before"]["Blitz"], rec
    assert not any(v for k, v in rec["after"].items() if k != "Blitz"), rec
    assert not any(v for k, v in rec["before"].items() if k != "Blitz"), rec
    assert "oneshot_token_matched" not in a["arms"] and "oneshot_token_matched" not in b["arms"]
    TS_OUT.write_text(json.dumps(data, indent=1) + "\n")
    print(f"wrote {TS_OUT.relative_to(ROOT)} ({TS_OUT.stat().st_size // 1024} KB)")


def _existing_ts_tests(trees, rel):
    """The existing tests as the benchmark ran them: the buggy commit's test file (prepare_trees
    copies it into the fixed tree too)."""
    return (trees / "fixed" / rel).read_text()


RS_CASE = "rs-semver-d92a4d8"
RS_OUT = ROOT / "blitz" / "static" / "realbug-rs.json"


def build_rs():
    """The Rust real bug (live.html?example=realbug-rs): RECORDED, because cargo can't run in a
    browser. Blitz's saved catching test from the Dec 19 rerun (benchmarks/rust_after_fix.json) is
    run here with real `cargo test` on both commits (the same way the strict audit does) and the
    output is stored; the page shows it labelled as a recorded run."""
    import re
    sys.path.insert(0, str(ROOT / "benchmarks"))
    import smoke3 as S
    spec = {c["id"]: c for c in json.loads((ROOT / "benchmarks" / "rust_fix_cases.json").read_text())["cases"]}
    case = spec[RS_CASE]
    _repo, buggy, fixed = S.open_trees(case)
    if not buggy.exists():
        sys.exit(f"build_realbug: no checkout for {RS_CASE}")
    after = {c["id"]: c for c in json.loads((ROOT / "benchmarks" / "rust_after_fix.json").read_text())["cases"]}[RS_CASE]
    before = {c["id"]: c for c in json.loads((ROOT / "benchmarks" / "after_smoke7_results.json").read_text())["cases"]}[RS_CASE]
    test = next(t for t in after["arms"]["blitz"]["tests"] if t.get("catch"))
    rel = test["file"]
    name = re.search(r"fn\s+(blitz_\w+)\s*\(", test["test_code"]).group(1)
    block = ("\n\n#[cfg(test)]\nmod blitz_tests {\n    use super::*;\n\n"
             + "\n".join("    " + l if l.strip() else l for l in test["test_code"].strip().splitlines()) + "\n}\n")
    runs = {}
    for v, tree in (("buggy", buggy), ("fixed", fixed)):
        path = tree / rel
        original = path.read_text()
        try:
            path.write_text(original.rstrip("\n") + block)
            status, out = S._rs_run(tree, f"blitz_tests::{name}", timeout=600, lib_only=True)
        finally:
            path.write_text(original)
        lines = out.splitlines()
        start = next((i for i, l in enumerate(lines) if l.startswith("running ")), 0)   # compiler warnings dropped
        keep = [l for l in lines[start:] if l.strip()]
        runs[v] = {"status": status, "kind": S._rs_kind(out) if status == "fail" else None,
                   "command": f"cargo test --lib blitz_tests::{name}", "output": "\n".join(keep[-40:])}
    assert runs["buggy"]["status"] == "fail" and runs["buggy"]["kind"] == "assertion", runs["buggy"]
    assert runs["fixed"]["status"] == "pass", runs["fixed"]
    src_b, src_f = (buggy / rel).read_text(), (fixed / rel).read_text()
    diff = "".join(difflib.unified_diff(src_b.splitlines(True), src_f.splitlines(True),
                                        f"a/{rel} ({case['buggy'][:7]}, buggy)", f"b/{rel} ({case['fixed'][:7]}, fixed)", n=2))
    arms = lambda r: {"Existing tests": bool(r["arms"]["existing"].get("catch")),   # noqa: E731
                      "Plain AI, 1 call": bool(r["arms"]["oneshot"].get("catch")),
                      "Plain AI, 6 calls": bool(r["arms"]["oneshot_matched"].get("catch")),
                      "Blitz": bool(r["arms"]["blitz"].get("catch"))}
    data = {
        "id": RS_CASE, "language": "rust", "repo": "semver (dtolnay)", "url": case["url"],
        "title": "Version::from_str: reject an empty string with ErrorKind::Empty",
        "buggy": case["buggy"], "fixed": case["fixed"],
        "buggy_url": f"{case['url']}/commit/{case['buggy']}", "fixed_url": f"{case['url']}/commit/{case['fixed']}",
        "license": "semver © David Tolnay, MIT / Apache-2.0; diff shown unmodified",
        "diff": diff, "file": rel,
        "blitz_test": {"path": rel, "name": name, "code": test["test_code"],
                       "source": f"benchmarks/rust_after_fix.json, Blitz arm, saved test #{test['id']} (Dec 19 rerun)"},
        "recorded_runs": runs,
        "recorded_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(timespec="minutes"),
        "recorded": {"rows": ["Existing tests", "Plain AI, 1 call", "Plain AI, 6 calls", "Blitz"],
                     "before": arms(before), "after": arms(after)},
    }
    rec = data["recorded"]
    assert rec["after"]["Blitz"] and not any(v for k, v in rec["after"].items() if k != "Blitz"), rec
    RS_OUT.write_text(json.dumps(data, indent=1) + "\n")
    print(f"wrote {RS_OUT.relative_to(ROOT)} ({RS_OUT.stat().st_size // 1024} KB)")


AP_OUT = ROOT / "blitz" / "static" / "agentpr-pytest.json"
AP_AGENT_TESTS = "tests/test_agent_pr.py"


def _ap_pytest_runner():
    import tempfile
    sys.path.insert(0, str(ROOT / "site_src" / "py"))
    sys.path.insert(0, str(ROOT))
    import blitz_live
    blitz_live.WORK = tempfile.mkdtemp(prefix="blitz-agentpr-")
    return blitz_live.run_project


def _ap_recorded_runs(ex, results):
    """Full-pytest runs for the agent-PR page, executed here at build time (real CPython pytest,
    no AI, no key): for every missed planted bug, the agent's own tests on the bugged code (they
    pass — the hole) and the proven Blitz test on the bugged code (fails by assertion); and every
    unique proven test on the agent's clean code (passes). Returns the recorded-runs dict."""
    run_project = _ap_pytest_runner()
    code, tests = ex["code"], ex["tests"]
    cmd = "python -m pytest <test-file> -q --no-header -p no:cacheprovider --import-mode=importlib -rN"
    out = {"command": cmd, "bugs": [], "agent_tests_clean": None}
    r = run_project({"code_under_test.py": code}, {AP_AGENT_TESTS: tests})
    f = r["per_file"][AP_AGENT_TESTS]
    out["agent_tests_clean"] = {k: f[k] for k in ("passed", "failed", "errors", "exc_kinds", "output")}
    assert f["passed"] >= 5 and not f["failed"] and not f["errors"], f
    seen = set()
    for res in results:
        key = (res["line"], res["before"], res["after"])
        if key in seen:
            continue
        seen.add(key)
        # apply the recorded mutant at its line (the recorded before/after can normalise quotes,
        # so match the line modulo quote style and write the recorded `after` verbatim)
        norm = lambda s: s.replace("'", '"').strip()  # noqa: E731
        lines = code.splitlines(True)
        i = res["line"] - 1
        assert 0 <= i < len(lines) and norm(lines[i]) == norm(res["before"]), (lines[i], res["before"])
        repl = res["after"] if res["after"].endswith("\n") else res["after"] + "\n"
        bugged = "".join(lines[:i] + [repl] + lines[i + 1:])
        assert bugged != code, res
        bug = {"id": res["id"], "line": res["line"], "before": res["before"], "after": res["after"]}
        r = run_project({"code_under_test.py": bugged}, {AP_AGENT_TESTS: tests})
        f = r["per_file"][AP_AGENT_TESTS]
        bug["agent_tests_on_bug"] = {k: f[k] for k in ("passed", "failed", "errors", "exc_kinds", "output")}
        assert f["passed"] >= 5 and not f["failed"] and not f["errors"], f   # the agent's tests miss it
        if res.get("verified") and res.get("test_code"):
            t = {"path": "tests/test_blitz_agent_pr.py", "code": res["test_code"], "id": res["id"]}
            r = run_project({"code_under_test.py": bugged}, {t["path"]: t["code"]})
            f = r["per_file"][t["path"]]
            t["on_bug"] = {k: f[k] for k in ("passed", "failed", "errors", "exc_kinds", "output")}
            # pytest's rewritten asserts can print `E  assert 5 == 0` without the exception name on
            # the E line; the traceback still ends "...: AssertionError"
            assert f["failed"] == 1 and "AssertionError" in f["output"], f
            r = run_project({"code_under_test.py": code}, {t["path"]: t["code"]})
            f = r["per_file"][t["path"]]
            t["on_clean"] = {k: f[k] for k in ("passed", "failed", "errors", "exc_kinds", "output")}
            assert f["passed"] == 1 and not f["failed"], f
            bug["blitz_test"] = t
        out["bugs"].append(bug)
    assert any(b.get("blitz_test") for b in out["bugs"]), out
    return out


def build_agentpr():
    """The agent-PR page's "Full pytest run (recorded)" block: everything comes from the bundled
    example (blitz/examples.py, id 'agent-pr') and its recorded replay (site/replays/agent-pr.json)
    — a synthetic PR, so there are no commit hashes; the exact code and tests ship with the repo."""
    from blitz.examples import EXAMPLES
    ex = next(e for e in EXAMPLES if e["id"] == "agent-pr")
    rep = json.loads((ROOT / "site" / "replays" / "agent-pr.json").read_text())
    results = [x["event"]["result"] for x in rep["fix"] if x["event"].get("type") == "result"]
    data = _ap_recorded_runs(ex, results)
    data["recorded_at"] = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(timespec="minutes")
    data["note"] = ("Synthetic pull request bundled with this page (blitz/examples.py, id 'agent-pr') — "
                    "not a real repo, so there are no commit hashes; the exact code and tests ship with the repo. "
                    "These are real full-pytest runs executed when the page was built.")
    data["replay_cmd"] = ".venv/bin/python scripts/replay_agent_pr.py"
    data["agent"] = ex["agent"]
    AP_OUT.write_text(json.dumps(data, indent=1) + "\n")
    print(f"wrote {AP_OUT.relative_to(ROOT)} ({AP_OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    build_python()
    build_ts()
    build_rs()
    build_agentpr()
