"""Three-case smoke benchmark: one historical correctness fix each in Python, TypeScript and Rust.

Frozen manifest: benchmarks/smoke3_cases.json. Results: benchmarks/smoke3_results.json (exact
generated tests from both arms, kept for the no-key replay: benchmarks/replay_case.py --smoke3).

Arms, per case, with the same requested model ("auto"), source scope, existing-test context and
wall-clock cap:
  oneshot  one Nexus Auto call -> one test (pytest / Vitest / Rust #[test])
  blitz    Blitz on the fixed checkout (mutants on the changed lines, swarm writes verified tests)
The fix diff, the commit message and the upstream regression test are kept out of both prompts.
The buggy checkout is used only for scoring.

Catch = the exact generated test fails with an assertion on the buggy commit and passes on the
fixed commit. Build / import / collection errors are errors (not catches). Timeouts and
incomplete runs are reported separately.

Usage:
    .venv/bin/python benchmarks/smoke3.py [--only id,id] [--workers 3] [--budget 180]
    .venv/bin/python benchmarks/smoke3.py --summary
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "benchmarks"))

import regressions as R  # noqa: E402

CASES_FILE = ROOT / "benchmarks" / "smoke3_cases.json"
OUT_JSON = ROOT / "benchmarks" / "smoke3_results.json"
TREES = ROOT / "benchmarks" / ".work" / "smoke3"
_lock = threading.Lock()

# ---------------------------------------------------------------------------------------------
# prompts (no fix diff, no commit message, no upstream regression test)
# ---------------------------------------------------------------------------------------------

PY_PROMPT = """You are reviewing a change to a Python project. One source file changed.

The file after the change:

```python
{source}
```

The existing tests for it (the change's own new tests are not shown):

```python
{tests}
```

Write ONE new pytest test file (with its imports) that pins the behaviour this change provides, so
that it would fail on the code from before the change (which you do not see) and pass on the code
above. It must be deterministic.

Reply with the test file in a single ```python code block and nothing else."""

TS_PROMPT = """You are reviewing a change to a TypeScript project. One source file changed.

The file after the change:

```ts
{source}
```

The existing tests for it (the change's own new tests are not shown):

```ts
{tests}
```

Write ONE new Vitest test file at `test/blitz_smoke.test.ts` (import what you need from
`../src/utils`) that pins the behaviour this change provides, so that it would fail on the code
from before the change (which you do not see) and pass on the code above. It must be deterministic.

Reply with the test file in a single ```ts code block and nothing else."""

RS_PROMPT = """You are reviewing a change to a Rust crate (cargo test). The changed source is below.

{source}

The existing tests (the change's own new tests are not shown):

```rust
{tests}
```

Write ONE new `#[test]` function named `blitz_smoke_oneshot` that pins the behaviour this change
provides, so that it would fail on the code from before the change (which you do not see) and pass
on the code above. It will be appended to `{target}` inside:

```rust
#[cfg(test)]
mod blitz_smoke {{
    use super::*;
    // your test function here
}}
```

so call items directly (e.g. `crate::VersionReq::parse("...")`). It must be deterministic.

Reply with the test function in a single ```rust code block and nothing else."""


def build_prompt(case, fixed_tree):
    if case["language"] == "python":
        src = (fixed_tree / case["scope"][0]).read_text()
        tests = existing_tests_text(case, fixed_tree)
        return PY_PROMPT.format(source=src, tests=tests)
    if case["language"] == "typescript":
        src = (fixed_tree / case["scope"][0]).read_text()
        tests = existing_tests_text(case, fixed_tree)
        return TS_PROMPT.format(source=src, tests=tests)
    src = "\n\n".join(f"```rust\n// {rel}\n" + (fixed_tree / rel).read_text() + "\n```" for rel in case["scope"])
    tests = existing_tests_text(case, fixed_tree)
    return RS_PROMPT.format(source=src, tests=tests, target=case["scope"][0])


def existing_tests_text(case, tree, limit=8000):
    parts = []
    for rel in case["test_files"]:
        p = tree / rel
        if p.exists():
            parts.append(f"// or # {rel}\n" + p.read_text())
    return "\n\n".join(parts)[:limit]


def fenced_code(reply):
    m = re.search(r"```(?:python|ts|typescript|rust|rs)?\s*\n([\s\S]*?)```", reply or "")
    return ((m.group(1) if m else (reply or "")).strip() + "\n")


# ---------------------------------------------------------------------------------------------
# checkouts: buggy (scoring only) and fixed (generation + scoring), regression test removed
# ---------------------------------------------------------------------------------------------

def remove_rust_test_fn(path, name):
    src = path.read_text()
    m = re.search(rf"(?m)^([ \t]*)(?:#\[[^\]]*\]\s*)*(?:pub(?:\([^)]*\))?\s+)?fn\s+{re.escape(name)}\s*\(", src)
    if not m:
        raise RuntimeError(f"test fn {name} not found in {path}")
    start = src.rfind("\n", 0, m.start()) + 1
    # include attributes directly above the fn
    while True:
        prev = src.rfind("\n", 0, start - 1) + 1 if start > 0 else 0
        line = src[prev:start].strip()
        if line.startswith("#[") or line.startswith("///") or line.startswith("//!"):
            start = prev
        else:
            break
    i = src.index("{", m.end())
    depth = 0
    while i < len(src):
        if src[i] == "{":
            depth += 1
        elif src[i] == "}":
            depth -= 1
            if depth == 0:
                break
        i += 1
    end = src.find("\n", i)
    end = len(src) if end == -1 else end + 1
    path.write_text(src[:start] + src[end:])


def prepare_trees(case):
    repo = R.ensure_repo(case["url"], R.WORK / case["repo"])
    base = TREES / case["id"]
    buggy = R.materialize(repo, case["buggy"], base / "buggy")
    fixed = R.materialize(repo, case["fixed"], base / "fixed")
    if case["language"] == "python":
        R.strip_tests(fixed, case["test_files"], case["regression_tests"])
    elif case["language"] == "typescript":
        for rel in case["test_files"]:      # the buggy commit's test file = the existing tests
            (fixed / rel).write_text(R.git(repo, "show", f"{case['buggy']}:{rel}"))
    else:
        for node in case["regression_tests"]:
            rel, _, name = node.partition("::")
            remove_rust_test_fn(fixed / rel, name)
    return repo, buggy, fixed


# ---------------------------------------------------------------------------------------------
# scoring: run the exact generated test on the buggy and the fixed checkout
# ---------------------------------------------------------------------------------------------

def _py_eval(case, buggy, fixed, rel, code):
    python = R.project_python(fixed)
    return R.evaluate_test(python, buggy, fixed, rel, code, timeout=120)


def _ts_runner(fixed_tree):
    from blitz.js_project import JsProject, ensure_node_modules
    from blitz.js_runtime import run_cmd
    p = JsProject(fixed_tree)
    nm, _key, _cached = ensure_node_modules(fixed_tree, lambda ev: None)
    return p, nm, run_cmd


def _ts_run(p, run_cmd, tree, nm, rel):
    if not (tree / "node_modules").exists():
        os.symlink(nm, tree / "node_modules")
    files = list(rel) if isinstance(rel, (list, tuple)) else [rel]
    status, out = run_cmd(p.runner_cmd(tree, files), tree, 180, p.env(tree))
    return status, out


def _ts_classify(status, out):
    failed = re.search(r"Tests\s+(\d+) failed", out)
    passed = re.search(r"Tests\s+(\d+) passed", out)
    no_tests = re.search(r"Tests\s+no tests", out) is not None
    load_error = re.search(r"(Failed to load|Cannot find module|SyntaxError|Transform failed|Test Files\s+1 failed[\s\S]*Tests\s+no tests)", out) is not None
    if load_error or (status != "pass" and no_tests):
        return "error", out
    if status == "pass" and passed and not failed:
        return "pass", out
    if failed and int(failed.group(1)) > 0 and not no_tests:
        return "fail", out
    return "error", out


def _ts_eval(case, buggy, fixed, rel, code, ctx):
    p, nm, run_cmd = ctx
    res = {}
    for name, tree in (("buggy", buggy), ("fixed", fixed)):
        path = tree / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(code)
        status, out = _ts_run(p, run_cmd, tree, nm, rel)
        path.unlink(missing_ok=True)
        kind, _ = _ts_classify(status, out)
        res[name] = (kind, out)
    return _verdict(res)


def _rs_env(tree):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin:/usr/local/bin"), "HOME": os.environ.get("HOME", "/tmp"),
           "CARGO_NET_OFFLINE": "true", "CARGO_TERM_COLOR": "never", "RUST_BACKTRACE": "0"}
    if os.environ.get("BLITZ_CARGO_JOBS"):
        env["CARGO_BUILD_JOBS"] = os.environ["BLITZ_CARGO_JOBS"]
    return env


def _rs_run(tree, test_name, timeout=180):
    # substring filter (no --exact): the lib test's full path is `<file module>::blitz_smoke_eval::<name>`
    try:
        r = subprocess.run(["cargo", "test", "--quiet", test_name], cwd=tree, capture_output=True,
                           text=True, timeout=timeout, env=_rs_env(tree))
    except subprocess.TimeoutExpired:
        return "timeout", ""
    out = (r.stdout or "") + (r.stderr or "")
    if re.search(r"error\[E\d+\]|could not compile|error: expected|error: mismatched", out):
        return "error", out
    passed = sum(int(x) for x in re.findall(r"test result: ok\. (\d+) passed", out))
    if r.returncode == 0 and passed >= 1:
        return "pass", out
    if re.search(r"test result: FAILED", out) or re.search(r"\b\d+ failed\b", out):
        return "fail", out
    return "error", out          # the test did not run (0 passed) or did not compile


def _rs_eval(case, buggy, fixed, rel, code, ctx=None):
    m = re.search(r"fn\s+(blitz_\w+)\s*\(", code)
    if not m:
        return {"catch": False, "error": "no blitz_* test function in the generated code", "buggy": None, "fixed": None}
    name = m.group(1)
    block = ("\n\n#[cfg(test)]\nmod blitz_smoke_eval {\n    use super::*;\n\n"
             + "\n".join("    " + l if l.strip() else l for l in code.strip().splitlines()) + "\n}\n")
    res = {}
    for arm, tree in (("buggy", buggy), ("fixed", fixed)):
        path = tree / rel
        original = path.read_text()
        try:
            path.write_text(original.rstrip("\n") + block)
            status, out = _rs_run(tree, f"blitz_smoke_eval::{name}")
        finally:
            path.write_text(original)
        res[arm] = (status, out)
    return _verdict(res)


def _verdict(res):
    b, f = res["buggy"], res["fixed"]
    catch = b[0] == "fail" and f[0] == "pass"
    error = None
    if not catch:
        if b[0] == "error" or f[0] == "error":
            error = "build/import/collection error"
        elif b[0] == "timeout" or f[0] == "timeout":
            error = "timeout"
    return {"catch": catch, "error": error, "miss": (not catch and error is None),
            "buggy": {"status": b[0], "tail": b[1][-400:]}, "fixed": {"status": f[0], "tail": f[1][-400:]}}


def eval_test(case, buggy, fixed, rel, code, ctx=None):
    if case["language"] == "python":
        ev = _py_eval(case, buggy, fixed, rel, code)
        b_status = "fail" if ev["buggy"]["failed"] else ("pass" if ev["buggy"]["rc"] == 0 else "error")
        f_status = "pass" if ev["fixed"]["passed"] else ("fail" if ev["fixed"]["rc"] not in (0, "timeout") else "error")
        catch = b_status == "fail" and f_status == "pass"
        error = None if catch else ("build/import/collection error" if "error" in (b_status, f_status) else
                                    ("timeout" if ev["buggy"]["rc"] == "timeout" or ev["fixed"]["rc"] == "timeout" else None))
        return {"catch": catch, "error": error, "miss": (not catch and error is None),
                "buggy": {"status": b_status, "tail": ev["buggy"]["tail"]},
                "fixed": {"status": f_status, "tail": ev["fixed"]["tail"]}}
    if case["language"] == "typescript":
        return _ts_eval(case, buggy, fixed, rel, code, ctx)
    return _rs_eval(case, buggy, fixed, rel, code, ctx)


# ---------------------------------------------------------------------------------------------
# the two arms
# ---------------------------------------------------------------------------------------------

def run_oneshot(case, buggy, fixed, ctx, budget):
    from blitz import ai
    t0 = time.perf_counter()
    prompt = build_prompt(case, fixed)
    try:
        reply, rec = ai.chat(prompt, step=f"oneshot {case['id']}", group="oneshot", timeout=budget)
    except Exception as exc:  # noqa: BLE001
        return {"arm": "oneshot", "catch": False, "error": f"AI call failed: {exc}", "calls": 1, "elapsed_s": round(time.perf_counter() - t0, 1)}
    code = fenced_code(reply)
    call_s = round((rec.get("ms") or 0) / 1000, 2)
    if case["language"] == "python":
        from blitz.project import merge_test_sources
        rel, text = "tests/test_blitz_smoke_oneshot.py", code
    elif case["language"] == "typescript":
        rel, text = "test/blitz_smoke_oneshot.test.ts", code
    else:
        rel, text = case["scope"][0], code
    ev = eval_test(case, buggy, fixed, rel, text, ctx)
    elapsed = round(time.perf_counter() - t0, 1)
    tokens = rec.get("tokens") or {}
    return {"arm": "oneshot", "catch": ev["catch"], "error": ev.get("error"), "calls": 1,
            "models": [rec.get("model")], "tokens": {"prompt": tokens.get("prompt"), "completion": tokens.get("completion"),
                                                       "total": tokens.get("total")},
            "call_s": call_s, "elapsed_s": elapsed, "verdict": ev,
            "tests": [{"id": "oneshot", "file": rel, "catch": ev["catch"], "error": ev.get("error"),
                       "test_code": text, "buggy": ev["buggy"], "fixed": ev["fixed"]}]}


def run_existing(case, buggy, fixed, ctx):
    """The repo's existing tests (the touched test files, upstream regression test removed)."""
    t0 = time.perf_counter()
    if case["language"] == "python":
        python = R.project_python(fixed)
        b = R.run_pytest(python, buggy, case["test_files"], timeout=180)
        f = R.run_pytest(python, fixed, case["test_files"], timeout=180)
        b_ok, f_ok = R.passed(b), R.passed(f)
        catch = R.real_failure(b) and f_ok
        status = ("pass" if b_ok else "fail", "pass" if f_ok else "fail")
    elif case["language"] == "typescript":
        p, nm, run_cmd = ctx
        sts = []
        for tree in (buggy, fixed):
            st, out = _ts_run(p, run_cmd, tree, nm, case["test_files"])
            sts.append(_ts_classify(st, out)[0])
        status = tuple(sts)
        catch = status == ("fail", "pass")
    else:
        sts = []
        for tree in (buggy, fixed):
            try:
                r = subprocess.run(["cargo", "test", "--quiet"], cwd=tree, capture_output=True, text=True, timeout=300,
                                   env=_rs_env(tree))
                out = (r.stdout or "") + (r.stderr or "")
                ok = r.returncode == 0 and re.search(r"test result: ok", out) is not None
                sts.append("pass" if ok else "fail")
            except subprocess.TimeoutExpired:
                sts.append("timeout")
        status = tuple(sts)
        catch = status == ("fail", "pass")
    return {"arm": "existing", "catch": catch, "error": None, "calls": 0, "tokens": {"prompt": 0, "completion": 0, "total": 0},
            "elapsed_s": round(time.perf_counter() - t0, 1), "tests": [],
            "detail": f"existing tests on buggy: {status[0]}, on fixed: {status[1]}"}


def _oneshot_once(case, buggy, fixed, ctx, prompt, budget, step, temperature=None):
    from blitz import ai
    try:
        reply, rec = ai.chat(prompt, step=step, group="oneshot_matched", temperature=temperature, timeout=budget)
    except Exception as exc:  # noqa: BLE001
        return {"catch": False, "error": f"AI call failed: {exc}", "rec": None, "test": None}
    code = fenced_code(reply)
    if case["language"] == "python":
        rel, text = f"tests/test_blitz_smoke_{step.replace(' ', '_')}.py", code
    elif case["language"] == "typescript":
        rel, text = f"test/blitz_smoke_{step.replace(' ', '_')}.test.ts", code
    else:
        rel, text = case["scope"][0], code
    ev = eval_test(case, buggy, fixed, rel, text, ctx)
    return {"catch": ev["catch"], "error": ev.get("error"), "rec": rec,
            "test": {"id": step, "file": rel, "catch": ev["catch"], "error": ev.get("error"), "test_code": text,
                     "buggy": ev["buggy"], "fixed": ev["fixed"]}}


def run_oneshot_matched(case, buggy, fixed, ctx, budget, k):
    """Matched-call-budget baseline: k independent one-shot calls (k = the calls Blitz used on this case)."""
    from concurrent.futures import ThreadPoolExecutor
    t0 = time.perf_counter()
    prompt = build_prompt(case, fixed)
    with ThreadPoolExecutor(max_workers=max(1, k)) as pool:
        outs = list(pool.map(lambda i: _oneshot_once(case, buggy, fixed, ctx, prompt, budget, f"matched{i + 1}", temperature=0.5), range(k)))
    recs = [o["rec"] for o in outs if o["rec"]]
    tests = [o["test"] for o in outs if o["test"]]
    tokens = {"prompt": sum((r.get("tokens") or {}).get("prompt") or 0 for r in recs),
              "completion": sum((r.get("tokens") or {}).get("completion") or 0 for r in recs),
              "total": sum((r.get("tokens") or {}).get("total") or 0 for r in recs)}
    catches = [t for t in tests if t["catch"]]
    return {"arm": "oneshot_matched", "catch": bool(catches), "catches": len(catches), "calls": k,
            "models": sorted({(r.get("model") or "?") for r in recs}), "tokens": tokens,
            "elapsed_s": round(time.perf_counter() - t0, 1), "tests": tests,
            "error": None if recs else "all calls failed", "matched_calls": k}


def run_blitz(case, buggy, fixed, ctx, budget):
    from blitz.project import run_project
    t0 = time.perf_counter()
    os.environ["BLITZ_PR_TITLE"] = "(title hidden for this benchmark)"   # never leak the commit message
    try:
        out = run_project(fixed, include=case["scope"], diff_ref=case["buggy"], max_mutants_per_file=25, smart=True,
                          fix=True, swarm=3, end_to_end_budget=budget, fast=True, regression_pass=False,
                          emit=lambda ev: None)
    except Exception as exc:  # noqa: BLE001
        return {"arm": "blitz", "catch": False, "error": f"{type(exc).__name__}: {str(exc)[:200]}",
                "elapsed_s": round(time.perf_counter() - t0, 1), "tests": []}
    finally:
        os.environ.pop("BLITZ_PR_TITLE", None)
    run, fix = out.get("run") or {}, out.get("fix") or {}
    verified = [r for r in fix.get("results", []) if r.get("verified") and r.get("test_code") and not r.get("duplicate")]
    calls = out.get("calls", [])
    tokens = {"prompt": sum((c.get("tokens") or {}).get("prompt") or 0 for c in calls),
              "completion": sum((c.get("tokens") or {}).get("completion") or 0 for c in calls),
              "total": sum((c.get("tokens") or {}).get("total") or 0 for c in calls)}
    tests = []
    for i, r in enumerate(verified):
        if case["language"] == "python":
            from blitz.project import merge_test_sources
            rel, text = f"tests/test_blitz_smoke_{i}.py", merge_test_sources([r["test_code"]], "Blitz verified test")
        elif case["language"] == "typescript":
            rel, text = f"test/blitz_smoke_{i}.test.ts", r["test_code"]
        else:
            rel, text = r.get("file") or case["scope"][0], r["test_code"]
        ev = eval_test(case, buggy, fixed, rel, text, ctx)
        tests.append({"id": r["id"], "file": rel, "catch": ev["catch"], "error": ev.get("error"),
                      "test_code": text, "buggy": ev["buggy"], "fixed": ev["fixed"]})
    catches = [t for t in tests if t["catch"]]
    errors = [t for t in tests if t["error"] and not t["catch"] and t["error"] not in ("not a catch: buggy=pass, fixed=pass",)]
    return {"arm": "blitz", "catch": bool(catches), "catches": len(catches), "verified": len(verified),
            "tests": tests, "error": None, "status": out.get("status"), "incomplete": out.get("status") == "incomplete",
            "calls": len(calls), "models": sorted({(c.get("model") or "?").rsplit("/", 1)[-1] for c in calls}),
            "tokens": tokens, "run_s": round(out.get("total_ms", 0) / 1000, 1),
            "elapsed_s": round(time.perf_counter() - t0, 1),
            "mutants": {k: run.get(k) for k in ("total", "caught", "missed", "smart", "score")},
            "first_verified_ms": out.get("first_verified_ms")}


# ---------------------------------------------------------------------------------------------

def run_case(case, budget):
    t0 = time.perf_counter()
    repo, buggy, fixed = prepare_trees(case)
    ctx = _ts_runner(fixed) if case["language"] == "typescript" else None
    res = {"id": case["id"], "language": case["language"], "repo": case["repo"], "url": case["url"],
           "buggy": case["buggy"], "fixed": case["fixed"], "scope": case["scope"],
           "runner": case["runner"], "arms": {}}
    def safe(name, fn):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - one arm failing must not lose the others
            return {"arm": name, "catch": False, "error": f"{type(exc).__name__}: {str(exc)[:200]}", "tests": []}
    res["arms"]["existing"] = safe("existing", lambda: run_existing(case, buggy, fixed, ctx))
    res["arms"]["oneshot"] = safe("oneshot", lambda: run_oneshot(case, buggy, fixed, ctx, budget))
    res["arms"]["blitz"] = safe("blitz", lambda: run_blitz(case, buggy, fixed, ctx, budget))
    k = min(6, max(1, res["arms"]["blitz"].get("calls") or 1))
    res["arms"]["oneshot_matched"] = safe("oneshot_matched", lambda: run_oneshot_matched(case, buggy, fixed, ctx, budget, k))
    res["wall_s"] = round(time.perf_counter() - t0, 1)
    return res


def summary_rows(results):
    rows = []
    for arm in ("existing", "oneshot", "oneshot_matched", "blitz"):
        arms = [r.get("arms", {}).get(arm, {}) for r in results]
        rows.append({
            "arm": arm, "cases": len(arms),
            "cases_caught": sum(1 for a in arms if a.get("catch")),
            "catches": sum(a.get("catches", 1 if a.get("catch") else 0) for a in arms),
            "calls": sum(a.get("calls", 0) for a in arms),
            "tokens_total": sum((a.get("tokens") or {}).get("total") or 0 for a in arms),
            "incomplete": sum(1 for a in arms if a.get("incomplete")),
            "errors": sum(1 for a in arms if a.get("error")),
            "elapsed_s": [a.get("elapsed_s") for a in arms],
        })
    return rows


def _tail_line(text):
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    for l in reversed(lines):
        if re.search(r"\d+ (passed|failed|error)|test result:|AssertionError|error\[E\d+\]", l):
            return l[:120]
    return lines[-1][:120] if lines else ""


def write_outputs(results, meta, out_path=None):
    out_path = Path(out_path) if out_path else OUT_JSON
    out_path.write_text(json.dumps({"meta": meta, "summary": summary_rows(results), "cases": results}, indent=1))
    for r in results:
        e, o, m, b = (r["arms"].get(k, {}) for k in ("existing", "oneshot", "oneshot_matched", "blitz"))
        f = lambda a: "CATCH" if a.get("catch") else ("ERR" if a.get("error") else "miss")
        print(f"{r['id']:28s} existing={f(e)} | oneshot={f(o)} ({o.get('elapsed_s')}s, {o.get('calls')} call) | "
              f"matched={f(m)} ({m.get('calls')} calls, {m.get('elapsed_s')}s) | blitz={f(b)} {b.get('catches', 0)}/{b.get('verified', 0)} "
              f"({b.get('elapsed_s')}s, {b.get('calls', 0)} calls, {b.get('status')})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--budget", type=int, default=None)
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--out", default=None, help="results JSON to write (default benchmarks/smoke3_results.json); "
                                                "use a new file to keep the published results unchanged")
    args = ap.parse_args()
    out_path = Path(args.out) if args.out else OUT_JSON
    spec = json.loads(CASES_FILE.read_text())
    if args.summary:
        saved = json.loads(out_path.read_text())
        write_outputs(saved["cases"], saved["meta"])
        for row in saved["summary"]:
            print(row)
        return
    budget = args.budget or spec.get("budget_seconds", 180)
    cases = spec["cases"]
    if args.only:
        want = set(args.only.split(","))
        cases = [c for c in cases if c["id"] in want]
    meta = {"measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "model": spec.get("model", "auto"),
            "budget_seconds": budget, "workers": args.workers, "cases": len(cases), "frozen": spec.get("frozen")}
    results = []
    if args.workers <= 1:
        for c in cases:
            try:
                results.append(run_case(c, budget))
            except Exception as exc:  # noqa: BLE001
                results.append({"id": c["id"], "language": c["language"], "arms": {"oneshot": {"error": str(exc)[:200]},
                                                                                   "blitz": {"error": str(exc)[:200]}}})
            write_outputs(results, meta, out_path)
    else:
        def one(c):
            try:
                r = run_case(c, budget)
            except Exception as exc:  # noqa: BLE001
                r = {"id": c["id"], "language": c["language"], "repo": c["repo"], "url": c["url"],
                     "buggy": c["buggy"], "fixed": c["fixed"], "scope": c["scope"], "runner": c["runner"],
                     "arms": {a: {"arm": a, "error": f"{type(exc).__name__}: {str(exc)[:200]}"} for a in ("existing", "oneshot", "oneshot_matched", "blitz")}}
            with _lock:
                results.append(r)
                order = [x["id"] for x in spec["cases"]]
                results.sort(key=lambda x: order.index(x["id"]))
                write_outputs(results, meta, out_path)
            return r
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(one, cases))
    write_outputs(results, meta, out_path)
    for row in summary_rows(results):
        print(row)
    print(f"wrote {out_path.relative_to(ROOT) if out_path.is_absolute() else out_path}")


if __name__ == "__main__":
    main()
