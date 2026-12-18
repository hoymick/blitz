"""Historical correctness regressions: does a generated test catch a real bug that shipped?

For each frozen case (benchmarks/regressions.json): a public repo, the buggy commit (the parent
of a fix) and the fixed commit. The fix diff and the upstream regression test are kept out of
every prompt. Three methods are compared under the same model (Nexus Auto, model="auto"), the
same input scope (the source files the fix changed) and the same wall-clock budget:

  existing  the repo's existing tests in the test files the fix touched (without the upstream
            regression test), run against the buggy and the fixed commit
  oneshot   one Nexus Auto call: fixed source of the scope files + the existing tests + the
            commit title -> one pytest file
  blitz     Blitz on the fixed commit (same scope, upstream regression test removed):
            mutants -> swarm writes verified tests -> each verified test is evaluated

A catch counts only if the generated test FAILS on the buggy commit (a real test failure, not a
collection error) and PASSES on the fixed commit.

Usage:
    .venv/bin/python benchmarks/regressions.py [--only id,id] [--workers 3] [--max-minutes 15]
    .venv/bin/python benchmarks/regressions.py --summary-only
"""

import argparse
import ast
import json
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

WORK = ROOT / "benchmarks" / ".work" / "regressions"
CASES_FILE = ROOT / "benchmarks" / "regressions.json"
OUT_JSON = ROOT / "benchmarks" / "regressions_results.json"
OUT_MD = ROOT / "benchmarks" / "regressions.md"
EVAL_REL = "tests/test_blitz_regression.py"
METHODS = ("existing", "oneshot", "blitz")

_lock = threading.Lock()


# --- git ---------------------------------------------------------------------------------------

def git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:3])}: {r.stderr.strip()[:300]}")
    return r.stdout


def ensure_repo(url, dest):
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", "--no-checkout", url, str(dest)],
                       check=True, capture_output=True)
    return dest


def materialize(repo, sha, dest):
    """A clean checkout of `sha` in its own directory (a git worktree of the cached clone)."""
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    git(repo, "worktree", "prune")
    git(repo, "worktree", "add", "--force", "--detach", str(dest), sha)
    return dest


# --- regression test removal -------------------------------------------------------------------

def strip_tests(tree, test_files, node_ids):
    """Delete the upstream regression test functions from the test files in `tree`."""
    by_file = {}
    for node in node_ids:
        parts = node.split("::")
        parts[-1] = parts[-1].split("[")[0]      # parametrized ids: test_x[param] -> test_x
        by_file.setdefault(parts[0], []).append(tuple(parts[1:]))
    for rel, names in by_file.items():
        path = tree / rel
        src = path.read_text()
        lines = src.splitlines(keepends=True)
        tree_ast = ast.parse(src)
        kill = set()

        def mark(fn):
            start = min([fn.lineno] + [d.lineno for d in fn.decorator_list]) - 1
            kill.update(range(start, fn.end_lineno))

        def visit(body, prefix):
            for n in body:
                if isinstance(n, ast.ClassDef):
                    path = tuple(prefix + [n.name])
                    if any(name[:len(path)] == path for name in names):   # a class on the way to a test
                        visit(n.body, list(path))
                elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and tuple(prefix + [n.name]) in names:
                    mark(n)
        visit(tree_ast.body, [])
        if not kill:
            raise RuntimeError(f"regression test not found in {rel}: {names}")
        path.write_text("".join(l for i, l in enumerate(lines) if i not in kill))


def trim_tests(tree, keep):
    """Keep only the scope's test files in the tree (same input scope for every method)."""
    keep = set(keep)
    for p in list(tree.rglob("*.py")):
        rel = p.relative_to(tree).as_posix()
        name = p.name
        is_test = (name.startswith("test_") or name.endswith("_test.py")) and rel not in keep
        if is_test and ("tests" in p.parts or "test" in p.parts):
            p.unlink()


# --- running tests -----------------------------------------------------------------------------

def project_python(tree):
    from blitz.project import ensure_venv
    python, _key, _cached = ensure_venv(tree, lambda ev: None)
    return python


def run_pytest(python, tree, targets, timeout=180):
    t0 = time.perf_counter()
    try:
        res = subprocess.run([python, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider",
                              "-o", "addopts=", *targets], cwd=tree, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"rc": "timeout", "out": "", "s": round(time.perf_counter() - t0, 2)}
    return {"rc": res.returncode, "out": (res.stdout or "") + (res.stderr or ""),
            "s": round(time.perf_counter() - t0, 2)}


def real_failure(r):
    """A test ran and failed (not a collection/import error)."""
    return r["rc"] not in (0, "timeout") and re.search(r"\b\d+ failed\b", r["out"]) is not None


def passed(r):
    return r["rc"] == 0 and re.search(r"\b\d+ passed\b", r["out"]) is not None


def evaluate_test(python, buggy, fixed, rel, text, timeout=120):
    """Write the generated test into both trees and run it: a catch fails on buggy, passes on fixed."""
    out = {}
    for name, tree in (("buggy", buggy), ("fixed", fixed)):
        p = tree / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        out[name] = run_pytest(python, tree, [rel], timeout=timeout)
        p.unlink()
    return {"catch": real_failure(out["buggy"]) and passed(out["fixed"]),
            "buggy": {"rc": out["buggy"]["rc"], "failed": bool(real_failure(out["buggy"])),
                      "tail": out["buggy"]["out"][-300:]},
            "fixed": {"rc": out["fixed"]["rc"], "passed": bool(passed(out["fixed"])),
                      "tail": out["fixed"]["out"][-300:]}}


# --- the three methods -------------------------------------------------------------------------

def method_existing(python, case, buggy, fixed):
    t0 = time.perf_counter()
    r_buggy = run_pytest(python, buggy, case["test_files"])
    r_fixed = run_pytest(python, fixed, case["test_files"])
    catch = real_failure(r_buggy) and passed(r_fixed)
    return {"method": "existing", "catch": catch, "verified": 0, "tests": 0,
            "first_catch_s": round(time.perf_counter() - t0, 1) if catch else None,
            "e2e_s": round(time.perf_counter() - t0, 2), "error": None,
            "detail": f"buggy rc={r_buggy['rc']}, fixed rc={r_fixed['rc']}"}


ONESHOT_PROMPT = """You are reviewing a change to a Python project. One commit changed this source file.

Commit title (what the change is for): {title}

The file after the change:

```python
{source}
```

The existing tests for this file (the commit's own new tests are not shown):

```python
{tests}
```

Write ONE new pytest test file that checks the behaviour this change is meant to provide, so that
it would fail on the code from before the change (which you do not see) and pass on the code above.
It must import what it needs (e.g. `from {module} import ...`) and be deterministic.

Reply with the test file in a single ```python code block and nothing else."""


def _existing_tests_text(tree, case, limit=6000):
    parts = []
    for rel in case["test_files"]:
        p = tree / rel
        if p.exists():
            parts.append(f"# {rel}\n" + p.read_text())
    return "\n\n".join(parts)[:limit]


def method_oneshot(python, case, buggy, fixed, budget):
    from blitz import ai
    t0 = time.perf_counter()
    source = (fixed / case["scope"][0]).read_text()
    module = case["scope"][0].removesuffix(".py").replace("/", ".")
    prompt = ONESHOT_PROMPT.format(title=case["title"], source=source,
                                   tests=_existing_tests_text(fixed, case), module=module)
    try:
        reply, rec = ai.chat(prompt, step="regression one-shot", group="oneshot")
    except Exception as exc:  # noqa: BLE001 - blocked inference: record and continue
        return {"method": "oneshot", "catch": False, "verified": 0, "tests": 0, "first_catch_s": None,
                "e2e_s": round(time.perf_counter() - t0, 2), "error": f"{type(exc).__name__}: {str(exc)[:200]}",
                "model": None, "detail": "AI call failed"}
    call_s = round((rec.get("ms") or 0) / 1000, 2)
    m = re.search(r"```(?:python)?\s*\n([\s\S]*?)```", reply)
    code = (m.group(1) if m else reply).strip() + "\n"
    if "def test_" not in code:
        return {"method": "oneshot", "catch": False, "verified": 1, "tests": 0, "first_catch_s": None,
                "e2e_s": round(time.perf_counter() - t0, 2), "error": "reply had no test function",
                "model": rec.get("model"), "detail": code[:200]}
    ev = evaluate_test(python, buggy, fixed, EVAL_REL, code, timeout=max(30, budget))
    e2e = round(time.perf_counter() - t0, 2)
    return {"method": "oneshot", "catch": ev["catch"], "verified": 1, "tests": 1,
            "first_catch_s": e2e if ev["catch"] else None, "e2e_s": e2e, "error": None,
            "model": rec.get("model"), "call_s": call_s, "eval": ev, "test_code": code}


def method_blitz(python, case, buggy, fixed, budget, deadline):
    from blitz.project import merge_test_sources, run_project
    t0 = time.perf_counter()
    if deadline is not None and time.perf_counter() >= deadline:
        return {"method": "blitz", "catch": False, "verified": 0, "tests": 0, "first_catch_s": None,
                "e2e_s": 0.0, "error": "time cap", "detail": "not run (benchmark time cap)"}
    try:
        # the scoped PR check, hybrid fast path: one-shot regression pass first (published as soon
        # as it is verified) + the swarm concurrently; mutants on the changed lines (fallback to
        # the whole changed files when those lines have no mutants); same budget
        out = run_project(fixed, include=case["scope"], diff_ref=case["buggy"], max_mutants_per_file=25,
                          smart=True, fix=True, swarm=3, end_to_end_budget=budget, fast=True,
                          regression_pass=True, emit=lambda ev: None)
    except Exception as exc:  # noqa: BLE001
        return {"method": "blitz", "catch": False, "verified": 0, "tests": 0, "first_catch_s": None,
                "e2e_s": round(time.perf_counter() - t0, 2), "error": f"{type(exc).__name__}: {str(exc)[:200]}",
                "detail": "blitz run failed"}
    run, fix = out.get("run") or {}, out.get("fix") or {}
    verified = [r for r in fix.get("results", []) if r.get("verified") and r.get("test_code") and not r.get("duplicate")]
    from blitz import hybrid
    tests, first = [], None
    from concurrent.futures import ThreadPoolExecutor
    seen, distinct = set(), []
    for r in verified:      # dedupe: each distinct test counts once
        k = hybrid.normalize_test(r["test_code"])
        if k not in seen:
            seen.add(k)
            distinct.append(r)
    verified = distinct
    work = [(i, r, f"tests/test_blitz_regression_{i}.py", merge_test_sources([r["test_code"]], "Blitz verified test"))
            for i, r in enumerate(verified)]
    with ThreadPoolExecutor(max_workers=3) as pool:
        evs = list(pool.map(lambda w: evaluate_test(python, buggy, fixed, w[2], w[3], timeout=max(30, budget)), work))
    for (i, r, rel, text), ev in zip(work, evs):
        tests.append({"id": r["id"], "line": r["line"], "file": r.get("file"), "catch": ev["catch"],
                      "buggy": ev["buggy"], "fixed": ev["fixed"], "test_code": r["test_code"]})
    catches = [t for t in tests if t["catch"]]
    reg = next((t for t in tests if t["id"] == "regression"), None)
    if reg and reg["catch"]:
        # the regression pass is the first verified test: its verification time is when Blitz published it
        first = round((out.get("first_verified_ms") or 0) / 1000, 1)
    elif catches:
        first = round(time.perf_counter() - t0, 1)   # upper bound: the run finished, then the catch was evaluated
    models = sorted({(c.get("model") or "?").rsplit("/", 1)[-1] for c in out.get("calls", [])})
    return {"method": "blitz", "catch": bool(catches), "catches": len(catches), "verified": len(verified),
            "tests": len(tests), "first_catch_s": first, "e2e_s": round(time.perf_counter() - t0, 2),
            "run_s": round(out.get("total_ms", 0) / 1000, 1), "eval_s": round(time.perf_counter() - t0 - out.get("total_ms", 0) / 1000, 1),
            "error": None, "status": out.get("status"), "budget": out.get("budget"),
            "mutants": {k: run.get(k) for k in ("total", "caught", "missed", "smart", "score")},
            "score_after": fix.get("score_after"), "first_verified_ms": out.get("first_verified_ms"),
            "models": models, "verified_tests": tests, "regression_pass": fix.get("regression_pass"),
            "duplicates_removed": fix.get("duplicates_removed", 0),
            "new_test_files": list((fix.get("new_test_files") or {}))}


# --- one case ----------------------------------------------------------------------------------

def run_case(case, budget, deadline):
    repo = ensure_repo(case["url"], WORK / case["repo"])
    base = WORK / "trees" / case["id"]
    buggy = materialize(repo, case["buggy"], base / "buggy")
    fixed_full = materialize(repo, case["fixed"], base / "fixed")
    fixed = materialize(repo, case["fixed"], base / "fixed_blitz")   # same commit, own worktree (.git for --diff)
    strip_tests(fixed, case["test_files"], case["regression_tests"])   # the upstream regression test stays out
    # same input scope as the other methods (the touched test files); if those have no tests left
    # besides the upstream regression test, keep the repo's other tests
    if any("def test_" in (fixed / rel).read_text() for rel in case["test_files"]):
        trim_tests(fixed, case["test_files"])
    python = project_python(fixed)
    res = {"id": case["id"], "repo": case["repo"], "url": case["url"], "buggy": case["buggy"],
           "fixed": case["fixed"], "title": case["title"], "scope": case["scope"],
           "regression_tests": case["regression_tests"], "methods": {}}
    res["methods"]["existing"] = method_existing(python, case, buggy, fixed)
    res["methods"]["oneshot"] = method_oneshot(python, case, buggy, fixed, budget)
    res["methods"]["blitz"] = method_blitz(python, case, buggy, fixed, budget, deadline)
    return res


# --- summary -----------------------------------------------------------------------------------

def pct(values, p):
    if not values:
        return None
    s = sorted(values)
    if len(s) == 1:
        return s[0]
    k = (len(s) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return round(s[lo] + (s[hi] - s[lo]) * (k - lo), 1)


def summarize(results):
    rows = []
    for m in METHODS:
        ms = [r["methods"][m] for r in results if m in r.get("methods", {}) and not (r["methods"][m].get("error") == "time cap")]
        if not ms:
            continue
        catches = sum(1 for x in ms if x.get("catch"))
        verified_catches = sum(x.get("catches", 1 if x.get("catch") else 0) for x in ms)
        generated = sum(x.get("tests", 0) for x in ms)
        failures = sum(max(0, x.get("tests", 0) - x.get("catches", 1 if x.get("catch") else 0)) for x in ms)
        firsts = [x["first_catch_s"] for x in ms if x.get("first_catch_s") is not None]
        e2e = [x["e2e_s"] for x in ms if x.get("e2e_s") is not None]
        runs = [x["run_s"] for x in ms if x.get("run_s") is not None]
        errors = [x["error"] for x in ms if x.get("error")]
        rows.append({"method": m, "cases": len(ms), "cases_with_catch": catches, "verified_catches": verified_catches,
                     "generated_tests": generated, "failures": failures, "errors": len(errors),
                     "median_first_catch_s": round(statistics.median(firsts), 1) if firsts else None,
                     "e2e_p50_s": pct(e2e, 50), "e2e_p90_s": pct(e2e, 90),
                     "run_p50_s": pct(runs, 50) if runs else None, "run_p90_s": pct(runs, 90) if runs else None})
    return rows


def write_outputs(results, meta):
    OUT_JSON.write_text(json.dumps({"meta": meta, "summary": summarize(results), "cases": results}, indent=1))
    rows = summarize(results)
    lines = [
        "# Historical correctness regressions — results",
        "",
        f"Frozen case list: `benchmarks/regressions.json` ({meta['cases']} cases, "
        f"{len({r['repo'] for r in results})} repos). Model: Nexus Auto (`model=\"auto\"`); "
        f"input scope: the source files the fix changed; wall-clock budget: {meta['budget_seconds']}s per case; "
        f"bounded parallelism: {meta['workers']} cases at a time; attempt cap: {meta['max_minutes']} min.",
        "",
        "A catch counts only if the generated test **fails on the buggy commit** (a real test failure) and "
        "**passes on the fixed commit**. The fix diff and the upstream regression test are kept out of every prompt. "
        "`blitz` is the hybrid fast path: a one-shot regression pass starts first and its test is published as soon as "
        "it is verified (passes on the original, fails on a mutant of the changed lines) while the swarm continues "
        "concurrently; verified tests are deduplicated by body; diff-scoped mutants fall back to the whole changed "
        "files when the changed lines produce none. Time to first verified catch = when the regression-pass test was "
        "verified (the first published test); when a swarm test is the first catch it is an upper bound (run + "
        "evaluation).",
        "",
        "| Method | Cases | Cases with a catch | Verified catches | Generated tests | Failed tests | Median time to first verified catch | End-to-end p50 | End-to-end p90 | Errors |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r['method']} | {r['cases']} | {r['cases_with_catch']}/{r['cases']} | {r['verified_catches']} | "
                     f"{r['generated_tests']} | {r['failures']} | "
                     f"{str(r['median_first_catch_s']) + ' s' if r['median_first_catch_s'] is not None else '—'} | "
                     f"{r['e2e_p50_s']} s | {r['e2e_p90_s']} s | {r['errors']} |")
    by = {r["method"]: r for r in rows}
    o, b = by.get("oneshot"), by.get("blitz")

    def _v(x):
        return "—" if x is None else f"{x} s"
    lines += ["", "## Targets (hybrid fast path)", "",
              "| Target | Measured | Result |", "|---|---|---|"]
    if b:
        lines.append(f"| At least 9/10 regression cases covered | {b['cases_with_catch']}/{b['cases']} | "
                     f"{'met' if b['cases_with_catch'] >= 9 else 'not met'} |")
        lines.append(f"| At least 12 verified catches | {b['verified_catches']} | "
                     f"{'met' if b['verified_catches'] >= 12 else 'not met'} |")
        t = b["median_first_catch_s"]
        lines.append(f"| Median < 30 s to the first verified catch | {_v(t)} | "
                     f"{'met' if t is not None and t < 30 else 'not met'} |")
        t = b["run_p50_s"]
        lines.append(f"| Median < 120 s for the scoped PR check (Blitz run time, without benchmark evaluation) | "
                     f"{_v(t)} | {'met' if t is not None and t < 120 else 'not met'} |")
        lines.append(f"| Zero execution errors | {b['errors']} | {'met' if b['errors'] == 0 else 'not met'} |")
    if o and b:
        d = b["verified_catches"] - o["verified_catches"]
        lines.append(f"| (for reference) verified catches vs one-shot | Blitz {b['verified_catches']} vs one-shot "
                     f"{o['verified_catches']} ({d:+d}); cases with a catch: Blitz {b['cases_with_catch']}/{b['cases']} "
                     f"vs one-shot {o['cases_with_catch']}/{o['cases']} | — |")
    lines += ["", "## Per case", "",
              "| Case | Repo | existing | one-shot | Blitz swarm | Blitz verified / tests | Blitz run | Blitz first catch | Blitz e2e | Blitz status |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        m = r["methods"]
        b = m.get("blitz", {})
        mark = lambda x: "✅ catch" if x.get("catch") else ("—" if x.get("error") == "time cap" else "❌ miss")
        status = b.get("status") or ("error" if b.get("error") else "—")
        lines.append(f"| `{r['id']}` | {r['repo']} | {mark(m.get('existing', {}))} | {mark(m.get('oneshot', {}))} | "
                     f"{mark(b)} | {b.get('catches', 0)} / {b.get('tests', 0)} | "
                     f"{str(b.get('run_s', '—')) + ' s' if b.get('run_s') is not None else '—'} | "
                     f"{str(b.get('first_catch_s')) + ' s' if b.get('first_catch_s') is not None else '—'} | "
                     f"{b.get('e2e_s', '—')} s | {status} |")
    (ROOT / "benchmarks" / "regressions.md").write_text("\n".join(lines) + "\n")
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="comma-separated case ids")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--max-minutes", type=float, default=15)
    ap.add_argument("--budget", type=int, default=None)
    ap.add_argument("--summary-only", action="store_true")
    ap.add_argument("--merge", action="store_true", help="with --only: merge into the saved results")
    args = ap.parse_args()
    spec = json.loads(CASES_FILE.read_text())
    if args.summary_only:
        saved = json.loads(OUT_JSON.read_text())
        for r in write_outputs(saved["cases"], saved["meta"]):
            print(r)
        return
    budget = args.budget or spec.get("budget_seconds", 120)
    cases = spec["cases"]
    if args.only:
        want = set(args.only.split(","))
        cases = [c for c in cases if c["id"] in want]
    t0 = time.perf_counter()
    deadline = t0 + args.max_minutes * 60
    meta = {"measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "budget_seconds": budget,
            "workers": args.workers, "max_minutes": args.max_minutes, "cases": len(cases),
            "model": spec.get("model", "auto"), "frozen": spec.get("frozen")}
    results, lock = [], threading.Lock()
    if args.merge and args.only and OUT_JSON.exists():
        old = json.loads(OUT_JSON.read_text())
        results.extend(r for r in old.get("cases", []) if r["id"] not in {c["id"] for c in cases})

    def save():
        with lock:
            write_outputs(results, meta)

    def one(case):
        t = time.perf_counter()
        if time.perf_counter() >= deadline:
            r = {"id": case["id"], "repo": case["repo"], "url": case["url"], "buggy": case["buggy"],
                 "fixed": case["fixed"], "title": case["title"], "scope": case["scope"],
                 "regression_tests": case["regression_tests"],
                 "methods": {m: {"method": m, "catch": False, "error": "time cap", "e2e_s": 0.0} for m in METHODS}}
        else:
            try:
                r = run_case(case, budget, deadline)
            except Exception as exc:  # noqa: BLE001
                r = {"id": case["id"], "repo": case["repo"], "url": case["url"], "buggy": case["buggy"],
                     "fixed": case["fixed"], "title": case["title"], "scope": case["scope"],
                     "regression_tests": case["regression_tests"],
                     "methods": {m: {"method": m, "catch": False, "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
                                 for m in METHODS}}
        r["wall_s"] = round(time.perf_counter() - t, 1)
        with lock:
            results.append(r)
            results.sort(key=lambda x: [c["id"] for c in spec["cases"]].index(x["id"]))
            write_outputs(results, meta)
        b = r["methods"].get("blitz", {})
        print(f"[{r['wall_s']:5.1f}s] {r['id']}: existing={r['methods'].get('existing', {}).get('catch')} "
              f"oneshot={r['methods'].get('oneshot', {}).get('catch')} blitz={b.get('catch')} "
              f"({b.get('catches', 0)}/{b.get('tests', 0)} verified tests, {b.get('status')})", flush=True)
        return r

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(one, cases))
    rows = write_outputs(results, meta)
    for r in rows:
        print(r)
    print(f"wrote {OUT_JSON.relative_to(ROOT)} and {OUT_MD.relative_to(ROOT)} in {time.perf_counter() - t0:.0f}s")


if __name__ == "__main__":
    main()
