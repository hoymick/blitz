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


def cases_file():
    """The manifest in use (--cases sets SMOKE3_CASES so arm worker processes see it too)."""
    return Path(os.environ.get("SMOKE3_CASES") or CASES_FILE)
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
        # same existing-test scope as the other arms: the test files the fix touched (kept when
        # they still have tests after removing the upstream regression test)
        if any("def test_" in (fixed / rel).read_text() for rel in case["test_files"]):
            R.trim_tests(fixed, case["test_files"])
    elif case["language"] == "typescript":
        for rel in case["test_files"]:      # the buggy commit's test file = the existing tests
            (fixed / rel).write_text(R.git(repo, "show", f"{case['buggy']}:{rel}"))
        # same treatment as Python's trim_tests: keep only the case's test files in the trees, so
        # every arm (Blitz's baseline included) runs the same suite scope — the touched test files
        # the baselines are scored on. Without this, Blitz's baseline ran unrelated driver tests
        # (e.g. one that needs a Cloudflare binding) and stopped before making any call.
        from blitz.js_project import _is_test
        keep = set(case["test_files"])
        for tree in (buggy, fixed):
            for p in list(tree.rglob("*")):
                rel = p.relative_to(tree)
                if not p.is_file() or any(x in rel.parts for x in ("node_modules", ".git", "dist", ".nuxt", "coverage")):
                    continue
                if _is_test(rel) and rel.as_posix() not in keep:
                    p.unlink()
    else:
        for node in case["regression_tests"]:
            rel, _, name = node.partition("::")
            remove_rust_test_fn(fixed / rel, name)
    return repo, buggy, fixed


# ---------------------------------------------------------------------------------------------
# scoring: run the exact generated test on the buggy and the fixed checkout
#
# Every run is classified from the runner's own output:
#   pass        tests ran (>= 1) and none failed
#   fail        a test ran and failed; `kind` says how: "assertion" (the output shows an
#               assertion failure) or "panic"/"exception" (any other runtime failure)
#   zero_tests  the run exited cleanly but executed 0 tests (a filter matched nothing, nothing
#               collected) — never a pass
#   error       build / import / collection error
#   timeout     the run hit its (deadline-capped) timeout
# A catch = buggy: fail with kind "assertion"  AND  fixed: pass.
# ---------------------------------------------------------------------------------------------

def _remaining(deadline, cap=180.0):
    """Seconds left before `deadline` (time.monotonic()), at most `cap`; None = no deadline."""
    if deadline is None:
        return cap
    return max(0.0, min(cap, deadline - time.monotonic()))


def _py_run(python, tree, rel, timeout):
    if timeout <= 1:
        return "timeout", "", {"passed": 0, "failed": 0}
    r = R.run_pytest(python, tree, [rel], timeout=timeout)
    out = r["out"]
    if r["rc"] == "timeout":
        return "timeout", out, {"passed": 0, "failed": 0}
    passed = sum(int(x) for x in re.findall(r"\b(\d+) passed\b", out))
    failed = sum(int(x) for x in re.findall(r"\b(\d+) failed\b", out))
    errors = sum(int(x) for x in re.findall(r"\b(\d+) errors?\b", out))
    counts = {"passed": passed, "failed": failed}
    if errors or re.search(r"ERROR collecting|ImportError|ModuleNotFoundError|SyntaxError", out) and not failed:
        return "error", out, counts
    if failed:
        return "fail", out, counts
    if passed and r["rc"] == 0:
        return "pass", out, counts
    if passed + failed == 0:
        return "zero_tests", out, counts
    return "error", out, counts


def _py_kind(out):
    # an explicit test expectation failing counts as an assertion: `assert ...`, AssertionError,
    # pytest.raises/warns that did not fire ("DID NOT RAISE"/"DID NOT WARN"), pytest.fail()
    if re.search(r"AssertionError|^E\s+assert\b|\s- assert\b|DID NOT RAISE|DID NOT WARN|^E\s+Failed:", out, re.M):
        return "assertion"
    return "exception"


BROKEN_TEST_ERRORS = ("NameError", "ImportError", "ModuleNotFoundError", "AttributeError", "SyntaxError",
                      "IndentationError", "fixture", "ReferenceError", "is not a function", "is not defined",
                      "is not a constructor", "Cannot find module", "not exported")


def _crash_origin(language, out, test_rel=None, test_start_line=None):
    """For a non-assertion failure on the buggy run: "bug_crash" when the code under test itself
    raised / panicked, "broken_test" when the failure is a missing symbol / import / attribute, or
    the error was raised in the test's own code. Conservative: unknown origin = broken_test."""
    text = out or ""
    # look only at the error lines themselves (not at source excerpts the runner prints, which can
    # contain e.g. `except AttributeError:` from the library)
    if language == "python":
        err_lines = re.findall(r"^E\s+(.*)$", text, re.M) + [f"{m[2]}" for m in re.findall(r"^([\w./\-]+\.py):(\d+): (\w+)", text, re.M)]
    elif language == "typescript":
        err_lines = re.findall(r"^\s*((?:\w+Error|Error)\b.*)$", text, re.M)
    else:
        err_lines = re.findall(r"panicked at .*\n(.*)", text)
    if any(k in l for l in err_lines for k in BROKEN_TEST_ERRORS):
        return "broken_test"
    if language == "python":
        locs = re.findall(r"^([\w./\-]+\.py):(\d+): (\w+)", text, re.M)
        if not locs:
            return "broken_test"
        path = locs[-1][0]
        in_test = ("test" in Path(path).name) or path.startswith(("tests/", "test/")) or (test_rel and path.endswith(Path(test_rel).name))
        return "broken_test" if in_test else "bug_crash"
    if language == "typescript":
        # vitest frames look like "❯ src/parse.ts:41:10" or "❯ parseFilename src/parse.ts:41:10"
        frames = re.findall(r"❯\s+(?:[\w.$<>]+\s+)?([\w./\-]+\.(?:ts|js|mjs|cjs)):\d+", text)
        if not frames:
            return "broken_test"
        first = frames[0]
        return "broken_test" if (first.startswith("test/") or ".test." in first or (test_rel and first.endswith(test_rel))) \
            else "bug_crash"
    # rust: where did it panic? the generated test is appended after line `test_start_line`
    m = re.search(r"panicked at ([\w./\-]+\.rs):(\d+):\d+", text)
    if not m:
        return "broken_test"
    path, line = m.group(1), int(m.group(2))
    if test_rel and path == test_rel and test_start_line and line > test_start_line:
        return "broken_test"            # panicked in the test's own code (e.g. an unwrap)
    return "bug_crash"


def _failure_line(out):
    """The first line that says why the test failed (for the audit / replay output)."""
    for l in (out or "").splitlines():
        l = l.strip()
        if re.search(r"^E\s+\w|AssertionError|DID NOT RAISE|panicked at|assertion `|Error:|Exception", l):
            return l[:160]
    return ""


def _ts_runner(fixed_tree):
    from blitz.js_project import JsProject, ensure_node_modules
    from blitz.js_runtime import run_cmd
    p = JsProject(fixed_tree)
    nm, _key, _cached = ensure_node_modules(fixed_tree, lambda ev: None)
    return p, nm, run_cmd


def _ts_run(p, run_cmd, tree, nm, rel, timeout=180):
    if not (tree / "node_modules").exists():
        os.symlink(nm, tree / "node_modules")
    files = list(rel) if isinstance(rel, (list, tuple)) else [rel]
    if timeout <= 1:
        return "timeout", ""
    status, out = run_cmd(p.runner_cmd(tree, files), tree, timeout, p.env(tree))
    return status, out


def _ts_counts(out):
    failed = re.search(r"Tests\s+(\d+) failed", out)
    passed = re.search(r"Tests\s+(?:\d+ failed \| )?(\d+) passed", out)
    return {"passed": int(passed.group(1)) if passed else 0, "failed": int(failed.group(1)) if failed else 0}


def _ts_classify(status, out):
    if status == "timeout":
        return "timeout", out
    counts = _ts_counts(out)
    no_tests = re.search(r"Tests\s+no tests", out) is not None
    load_error = re.search(r"(Failed to load|Cannot find module|SyntaxError|Transform failed)", out) is not None
    if load_error and not counts["failed"]:
        return "error", out
    if counts["failed"]:
        return "fail", out
    if status == "pass" and counts["passed"]:
        return "pass", out
    if no_tests or counts["passed"] + counts["failed"] == 0:
        return "zero_tests", out
    return "error", out


def _ts_kind(out):
    # expect(...) failures surface as AssertionError (including toThrow that did not throw)
    return "assertion" if re.search(r"AssertionError", out) else "exception"


def _rs_env(tree):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin:/usr/local/bin"), "HOME": os.environ.get("HOME", "/tmp"),
           "CARGO_NET_OFFLINE": "true", "CARGO_TERM_COLOR": "never", "RUST_BACKTRACE": "0"}
    if os.environ.get("BLITZ_CARGO_JOBS"):
        env["CARGO_BUILD_JOBS"] = os.environ["BLITZ_CARGO_JOBS"]
    return env


def _kill_group(proc):
    import signal
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def _run_capped(cmd, cwd, timeout, env):
    """subprocess with a hard timeout that kills the whole process group (cargo + rustc + test binaries)."""
    if timeout <= 1:
        return None, ""
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
                            start_new_session=True)
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out or ""
    except subprocess.TimeoutExpired:
        _kill_group(proc)
        out, _ = proc.communicate()
        return None, out or ""


def _rs_counts(out):
    passed = sum(int(x) for x in re.findall(r"test result: \w+\. (\d+) passed", out))
    failed = sum(int(x) for x in re.findall(r"test result: \w+\. \d+ passed; (\d+) failed", out))
    return {"passed": passed, "failed": failed}


def _rs_run(tree, test_name, timeout=180, lib_only=True):
    """Run one generated test. It is placed in a library source file, so `--lib` (the lib unit-test
    target) is the only target it can be in; the substring filter matches `<module>::blitz_smoke_eval::<name>`."""
    cmd = ["cargo", "test", "--quiet", *(["--lib"] if lib_only else []), test_name]
    rc, out = _run_capped(cmd, tree, timeout, _rs_env(tree))
    if rc is None:
        return "timeout", out
    if re.search(r"error\[E\d+\]|could not compile|error: expected|error: mismatched", out):
        return "error", out
    counts = _rs_counts(out)
    if counts["failed"]:
        return "fail", out
    if rc == 0 and counts["passed"] >= 1:
        return "pass", out
    if rc == 0 and counts["passed"] == 0:
        return "zero_tests", out
    return "error", out


def _rs_kind(out):
    # assert!/assert_eq!/assert_ne! failures, and #[should_panic] tests that did not panic
    return "assertion" if re.search(r"assertion `left (==|!=) right` failed|assertion failed|did not panic as expected",
                                    out) else "panic"


def _rs_eval(case, buggy, fixed, rel, code, ctx=None, deadline=None):
    m = re.search(r"fn\s+(blitz_\w+)\s*\(", code)
    if not m:
        return {"catch": False, "verdict": "error", "error": "no blitz_* test function in the generated code",
                "buggy": {"status": "error", "tail": ""}, "fixed": {"status": "error", "tail": ""}}
    name = m.group(1)
    block = ("\n\n#[cfg(test)]\nmod blitz_smoke_eval {\n    use super::*;\n\n"
             + "\n".join("    " + l if l.strip() else l for l in code.strip().splitlines()) + "\n}\n")
    res = {}
    for arm, tree in (("buggy", buggy), ("fixed", fixed)):
        path = tree / rel
        original = path.read_text()
        try:
            path.write_text(original.rstrip("\n") + block)
            status, out = _rs_run(tree, f"blitz_smoke_eval::{name}", timeout=_remaining(deadline),
                                  lib_only=rel.startswith("src/"))
        finally:
            path.write_text(original)
        kind = _rs_kind(out) if status == "fail" else None
        if kind == "panic":
            kind = _crash_origin("rust", out, rel, len(original.rstrip("\n").splitlines()))
        res[arm] = (status, out, _rs_counts(out), kind)
    return _verdict(res)


def _verdict(res):
    b, f = res["buggy"], res["fixed"]
    b_status, f_status = b[0], f[0]
    kind = b[3] if len(b) > 3 else None
    if b_status == "fail" and f_status == "pass":
        verdict = {"assertion": "catch", "bug_crash": "bug_crash"}.get(kind, "broken_test")
    elif "timeout" in (b_status, f_status):
        verdict = "timeout"
    elif "error" in (b_status, f_status):
        verdict = "error"
    elif "zero_tests" in (b_status, f_status):
        verdict = "zero_tests"
    else:
        verdict = "miss"
    error = {"timeout": "timeout", "error": "build/import/collection error",
             "zero_tests": "zero tests run"}.get(verdict)
    return {"catch": verdict == "catch", "bug_crash": verdict == "bug_crash", "verdict": verdict, "error": error,
            "miss": verdict == "miss",
            "buggy": {"status": b_status, "kind": kind, "counts": b[2] if len(b) > 2 else None,
                      "why": _failure_line(b[1]) if b_status == "fail" else "", "tail": b[1][-600:]},
            "fixed": {"status": f_status, "counts": f[2] if len(f) > 2 else None, "tail": f[1][-600:]}}


def eval_test(case, buggy, fixed, rel, code, ctx=None, deadline=None):
    if case["language"] == "python":
        python = R.project_python(fixed)
        res = {}
        for arm, tree in (("buggy", buggy), ("fixed", fixed)):
            p = tree / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(code)
            try:
                status, out, counts = _py_run(python, tree, rel, _remaining(deadline))
            finally:
                p.unlink(missing_ok=True)
            kind = _py_kind(out) if status == "fail" else None
            if kind == "exception":
                kind = _crash_origin("python", out, rel)
            res[arm] = (status, out, counts, kind)
        return _verdict(res)
    if case["language"] == "typescript":
        p, nm, run_cmd = ctx
        res = {}
        for arm, tree in (("buggy", buggy), ("fixed", fixed)):
            path = tree / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(code)
            try:
                status, out = _ts_run(p, run_cmd, tree, nm, rel, timeout=_remaining(deadline))
            finally:
                path.unlink(missing_ok=True)
            st, _ = _ts_classify(status, out)
            kind = _ts_kind(out) if st == "fail" else None
            if kind == "exception":
                kind = _crash_origin("typescript", out, rel)
            res[arm] = (st, out, _ts_counts(out), kind)
        return _verdict(res)
    return _rs_eval(case, buggy, fixed, rel, code, ctx, deadline)


# ---------------------------------------------------------------------------------------------
# the arms. Every arm runs with one monotonic deadline (arm start + cap) that covers its model
# calls, its cargo / pytest / vitest runs and the scoring of its tests on both commits, and a
# frozen model-call allowance enforced at dispatch time (retries count).
# ---------------------------------------------------------------------------------------------

# Per-reply max_tokens cap for the enforced token-budget arms (both arms, same rule). Round 2 froze
# 4,096; the round-3 fairness check showed that the reasoning model needs ~13–18k completion tokens
# on the big plain-AI prompts before it emits the test, so with 4,096 (and even 8,192) every such
# reply was cut off mid-reasoning and came back with no code at all (77 of 99 plain tests were
# blank). 16,384 leaves room for the test while the 100k budget ledger still bounds every call.
DEFAULT_MAX_REPLY_TOKENS = 16384


def max_reply_tokens():
    return int(os.environ.get("SMOKE3_MAX_REPLY_TOKENS") or DEFAULT_MAX_REPLY_TOKENS)


def has_test_code(language, code):
    """Does an extracted reply actually contain a test? (a blank / reasoning-only reply is not a test)"""
    if language == "python":
        return "def test_" in (code or "")
    if language == "typescript":
        return bool(re.search(r"\b(?:it|test|describe)\s*(?:\.\w+)?\s*\(", code or ""))
    return bool(re.search(r"#\[test\]|fn\s+blitz_", code or ""))


CALL_ALLOWANCE = {"existing": 0, "oneshot": 1, "oneshot_matched": 6, "blitz": 6,
                  "oneshot_token_matched": 40,   # safety net; its real limit is the token budget
                  # enforced equal TOKEN budget (benchmarks/token_budget.py): the budget is the limit,
                  # the call count is only a safety net
                  "blitz_budget": 40, "plain_budget": 40}


class CallLedger:
    """Atomic model-call allowance for one arm: every dispatched request (including retries)
    reserves a slot under a lock; a request that would exceed the cap is refused."""

    def __init__(self, cap):
        self.cap, self.dispatched, self.refused = cap, 0, 0
        self.lock = threading.Lock()

    def reserve(self):
        with self.lock:
            if self.dispatched >= self.cap:
                self.refused += 1
                raise CallBudgetExhausted(f"model-call allowance of {self.cap} used up")
            self.dispatched += 1


class CallBudgetExhausted(RuntimeError):
    pass


def _tokens(recs):
    return {"prompt": sum((r.get("tokens") or {}).get("prompt") or 0 for r in recs),
            "completion": sum((r.get("tokens") or {}).get("completion") or 0 for r in recs),
            "total": sum((r.get("tokens") or {}).get("total") or 0 for r in recs)}


def _test_file(case, arm_tag):
    if case["language"] == "python":
        return f"tests/test_blitz_smoke_{arm_tag}.py"
    if case["language"] == "typescript":
        return f"test/blitz_smoke_{arm_tag}.test.ts"
    return case["scope"][0]


def _score(case, buggy, fixed, ctx, deadline, tests_in):
    """Score generated tests on both commits until the deadline; unscored tests are reported."""
    tests, unscored = [], 0
    for tid, rel, text in tests_in:
        if _remaining(deadline) <= 2:
            unscored += 1
            tests.append({"id": tid, "file": rel, "catch": False, "verdict": "timeout",
                          "error": "not scored: arm deadline reached", "test_code": text,
                          "buggy": {"status": "timeout", "tail": ""}, "fixed": {"status": "timeout", "tail": ""}})
            continue
        ev = eval_test(case, buggy, fixed, rel, text, ctx, deadline)
        tests.append({"id": tid, "file": rel, "catch": ev["catch"], "verdict": ev["verdict"], "error": ev.get("error"),
                      "test_code": text, "buggy": ev["buggy"], "fixed": ev["fixed"]})
    return tests, unscored


def _arm_summary(arm, tests, recs, ledger, t0, extra=None):
    catches = [t for t in tests if t["catch"]]
    out = {"arm": arm, "catch": bool(catches), "catches": len(catches), "tests": tests,
           "calls": ledger.dispatched if ledger else 0, "calls_refused": ledger.refused if ledger else 0,
           "call_allowance": ledger.cap if ledger else 0,
           "models": sorted({(r.get("model") or "?").rsplit("/", 1)[-1] for r in recs}), "tokens": _tokens(recs),
           "elapsed_s": round(time.monotonic() - t0, 1), "error": None}
    out.update(extra or {})
    return out


def run_existing(case, buggy, fixed, ctx, deadline, ledger=None):
    """The repo's existing tests (the touched test files, upstream regression test removed)."""
    t0 = time.monotonic()
    sts = []
    for tree in (buggy, fixed):
        left = _remaining(deadline, cap=10_000)
        if case["language"] == "python":
            python = R.project_python(fixed)
            r = R.run_pytest(python, tree, case["test_files"], timeout=max(1, left))
            sts.append("timeout" if r["rc"] == "timeout" else ("pass" if R.passed(r) else "fail"))
        elif case["language"] == "typescript":
            p, nm, run_cmd = ctx
            st, out = _ts_run(p, run_cmd, tree, nm, case["test_files"], timeout=left)
            sts.append(_ts_classify(st, out)[0])
        else:
            rc, out = _run_capped(["cargo", "test", "--quiet", "--lib", "--tests"], tree, left, _rs_env(tree))
            if rc is None:
                sts.append("timeout")
            else:
                c = _rs_counts(out)
                sts.append("pass" if rc == 0 and c["passed"] else ("fail" if c["failed"] else
                                                                   ("zero_tests" if rc == 0 else "error")))
    catch = tuple(sts) == ("fail", "pass")
    return {"arm": "existing", "catch": catch, "catches": int(catch), "error": None, "calls": 0, "call_allowance": 0,
            "tokens": {"prompt": 0, "completion": 0, "total": 0}, "elapsed_s": round(time.monotonic() - t0, 1),
            "tests": [], "incomplete": "timeout" in sts,
            "detail": f"existing tests on buggy: {sts[0]}, on fixed: {sts[1]}"}


def _one_call(case, prompt, step, deadline, temperature=None):
    from blitz import ai
    left = _remaining(deadline, cap=120)
    if left <= 3:
        raise TimeoutError("arm deadline reached before the call")
    return ai.chat(prompt, step=step, group="oneshot", temperature=temperature, timeout=left)


def run_oneshot(case, buggy, fixed, ctx, deadline, ledger):
    t0 = time.monotonic()
    prompt = build_prompt(case, fixed)
    recs, tests_in, err = [], [], None
    try:
        reply, rec = _one_call(case, prompt, f"oneshot {case['id']}", deadline)
        recs.append(rec)
        tests_in.append(("oneshot", _test_file(case, "oneshot"), fenced_code(reply)))
    except Exception as exc:  # noqa: BLE001
        err = f"AI call failed: {type(exc).__name__}: {str(exc)[:160]}"
    tests, unscored = _score(case, buggy, fixed, ctx, deadline, tests_in)
    return _arm_summary("oneshot", tests, recs, ledger, t0,
                        {"error": err, "incomplete": bool(unscored) or (err is not None and "deadline" in err)})


def run_oneshot_matched(case, buggy, fixed, ctx, deadline, ledger):
    """Matched-call baseline: up to `ledger.cap` independent one-shot calls, in parallel."""
    t0 = time.monotonic()
    prompt = build_prompt(case, fixed)
    k = ledger.cap

    def one(i):
        try:
            reply, rec = _one_call(case, prompt, f"matched{i + 1}", deadline, temperature=0.5)
            return rec, (f"matched{i + 1}", _test_file(case, f"matched{i + 1}"), fenced_code(reply)), None
        except Exception as exc:  # noqa: BLE001
            return None, None, f"{type(exc).__name__}: {str(exc)[:120]}"
    with ThreadPoolExecutor(max_workers=k) as pool:
        outs = list(pool.map(one, range(k)))
    recs = [o[0] for o in outs if o[0]]
    tests_in = [o[1] for o in outs if o[1]]
    errs = [o[2] for o in outs if o[2]]
    tests, unscored = _score(case, buggy, fixed, ctx, deadline, tests_in)
    return _arm_summary("oneshot_matched", tests, recs, ledger, t0,
                        {"error": None if recs else ("all calls failed: " + "; ".join(errs[:2])),
                         "call_errors": errs, "incomplete": bool(unscored)})


BLITZ_SCORING_RESERVE_S = 35   # of the arm's 180 s: kept for scoring Blitz's tests on both commits


def run_token_matched(case, buggy, fixed, ctx, deadline, ledger, token_budget):
    """Token-matched baseline: plain one-shot calls until the total tokens spent reach Blitz's
    actual token total on this case (cut off when it reaches that budget)."""
    t0 = time.monotonic()
    prompt = build_prompt(case, fixed)
    recs, tests_in, errs = [], [], []
    budget = max(0, int(token_budget or 0))
    used = 0
    i = 0
    while used < budget and i < 40 and _remaining(deadline) > 5:
        i += 1
        try:
            reply, rec = _one_call(case, prompt, f"tokmatched{i}", deadline, temperature=0.5)
        except Exception as exc:  # noqa: BLE001
            errs.append(f"{type(exc).__name__}: {str(exc)[:100]}")
            break
        recs.append(rec)
        t = rec.get("tokens") or {}
        used += int(t.get("total") or ((t.get("prompt") or 0) + (t.get("completion") or 0)))
        tests_in.append((f"tokmatched{i}", _test_file(case, f"tokmatched{i}"), fenced_code(reply)))
    tests, unscored = _score(case, buggy, fixed, ctx, deadline, tests_in)
    out = _arm_summary("oneshot_token_matched", tests, recs, None, t0,
                       {"error": None if recs else ("no calls: " + "; ".join(errs[:2]) if errs else None),
                        "incomplete": bool(unscored),
                        "token_budget": budget, "tokens_used": used,
                        "tokens_by_model": _tokens_by_model(recs),
                        "calls": len(recs), "call_allowance": None})
    return out


def _tokens_by_model(recs):
    by = {}
    for r in recs:
        m = (r.get("model") or "?").rsplit("/", 1)[-1]
        t = r.get("tokens") or {}
        d = by.setdefault(m, {"prompt": 0, "completion": 0, "total": 0, "calls": 0})
        d["prompt"] += int(t.get("prompt") or 0); d["completion"] += int(t.get("completion") or 0)
        d["total"] += int(t.get("total") or ((t.get("prompt") or 0) + (t.get("completion") or 0)))
        d["calls"] += 1
    return by


def run_blitz(case, buggy, fixed, ctx, deadline, ledger, emit=None):
    from blitz.project import run_project
    t0 = time.monotonic()
    budget = max(5.0, _remaining(deadline, cap=10_000) - BLITZ_SCORING_RESERVE_S)
    os.environ["BLITZ_PR_TITLE"] = "(title hidden for this benchmark)"   # never leak the commit message
    try:
        # max_calls: Blitz is told its (unchanged, frozen) call allowance so it can spread it over
        # every missed bug; the ledger still enforces the same cap as for the matched baseline
        out = run_project(fixed, include=case["scope"], diff_ref=case["buggy"], max_mutants_per_file=25, smart=True,
                          fix=True, swarm=3, end_to_end_budget=budget, fast=True, regression_pass=False,
                          max_calls=CALL_ALLOWANCE["blitz"], emit=emit or (lambda ev: None))
    except Exception as exc:  # noqa: BLE001
        return _arm_summary("blitz", [], [], ledger, t0, {"error": f"{type(exc).__name__}: {str(exc)[:200]}",
                                                          "incomplete": True})
    finally:
        os.environ.pop("BLITZ_PR_TITLE", None)
    run, fix = out.get("run") or {}, out.get("fix") or {}
    verified = [r for r in fix.get("results", []) if r.get("verified") and r.get("test_code") and not r.get("duplicate")]
    recs = [c for c in out.get("calls", []) if c.get("tokens")]
    tests_in = []
    for i, r in enumerate(verified):
        if case["language"] == "python":
            from blitz.project import merge_test_sources
            tests_in.append((r["id"], f"tests/test_blitz_smoke_{i}.py", merge_test_sources([r["test_code"]], "Blitz verified test")))
        elif case["language"] == "typescript":
            tests_in.append((r["id"], f"test/blitz_smoke_{i}.test.ts", r["test_code"]))
        else:
            tests_in.append((r["id"], r.get("file") or case["scope"][0], r["test_code"]))
    tests, unscored = _score(case, buggy, fixed, ctx, deadline, tests_in)
    detail = [{"id": m.get("id"), "line": m.get("line"), "status": m.get("status"), "smart": bool(m.get("smart")),
               "before": (m.get("before") or "").strip()[:160], "after": (m.get("after") or "").strip()[:160]}
              for m in out.get("mutants", [])]
    # why each attempted bug did or didn't get a verified test (diagnosis; not used for scoring)
    attempts = [{"id": r.get("id"), "line": r.get("line"), "verified": bool(r.get("verified")),
                 "deferred": bool(r.get("deferred")), "detail": r.get("detail"),
                 "lanes": [{"calls": l.get("calls"), "verified": l.get("verified"), "detail": l.get("detail"),
                            "rejections": l.get("rejections", []), "compile_retried": l.get("compile_retried", False)}
                           for l in r.get("lanes") or []]}
                for r in (fix or {}).get("results", [])]
    return _arm_summary("blitz", tests, recs, ledger, t0, {
        "verified": len(verified), "status": out.get("status"),
        "incomplete": out.get("status") == "incomplete" or bool(unscored),
        "run_s": round(out.get("total_ms", 0) / 1000, 1),
        "mutants": {k: run.get(k) for k in ("total", "caught", "missed", "timeouts", "skipped", "deferred", "smart", "score")},
        "mutants_detail": detail, "fix_attempts": attempts,
        "fix_status": (fix or {}).get("status"), "fix_deferred": (fix or {}).get("deferred"),
        "rescore_skipped": (fix or {}).get("rescore_skipped"),
        "budget_stage": (out.get("budget") or {}).get("stage"),
        "first_verified_ms": out.get("first_verified_ms"),
        "tokens_by_model": _tokens_by_model(recs)})


def _first_valid_s(tests, produced_at):
    """Seconds from arm start until the first test that turned out valid (passes on the fixed
    commit with >= 1 test run) / strictly catching was produced. None if there is none."""
    def ok_fixed(t):
        f = t.get("fixed") or {}
        c = f.get("counts") or {}
        return f.get("status") == "pass" and (c.get("passed", 1) or 0) >= 1
    valid = [produced_at.get(t["id"]) for t in tests if ok_fixed(t) and produced_at.get(t["id"]) is not None]
    catch = [produced_at.get(t["id"]) for t in tests if t.get("catch") and produced_at.get(t["id"]) is not None]
    return (round(min(valid), 1) if valid else None), (round(min(catch), 1) if catch else None), \
        sum(1 for t in tests if ok_fixed(t))


def run_plain_budget(case, buggy, fixed, ctx, deadline, ledger, tokens):
    """Plain AI under the enforced token budget: independent one-shot calls (temperature 0.5),
    sequential, until the budget can't fit another call (the ledger refuses it) or the deadline."""
    t0 = time.monotonic()
    prompt = build_prompt(case, fixed)
    recs, tests_in, errs, produced_at, empty = [], [], [], {}, 0
    i = 0
    while _remaining(deadline) > 5 + BLITZ_SCORING_RESERVE_S / 2:
        i += 1
        try:
            reply, rec = _one_call(case, prompt, f"plain{i}", deadline, temperature=0.5)
        except Exception as exc:  # noqa: BLE001  (TokenBudgetExhausted ends the arm normally)
            if type(exc).__name__ != "TokenBudgetExhausted":
                errs.append(f"{type(exc).__name__}: {str(exc)[:100]}")
            break
        recs.append(rec)
        code = fenced_code(reply)
        if not has_test_code(case["language"], code):
            empty += 1          # a reply with no test in it: nothing to place or score (still charged)
            continue
        tid = f"plain{i}"
        produced_at[tid] = time.monotonic() - t0
        tests_in.append((tid, _test_file(case, tid), code))
    tests, unscored = _score(case, buggy, fixed, ctx, deadline, tests_in)
    first_valid, first_catch, n_valid = _first_valid_s(tests, produced_at)
    return _arm_summary("plain_budget", tests, recs, ledger, t0, {
        "error": None if recs else ("no calls: " + "; ".join(errs[:2]) if errs else "budget could not fit one call"),
        "call_errors": errs, "incomplete": bool(unscored), "budget": tokens.summary(),
        "valid_tests": n_valid, "first_valid_s": first_valid, "first_catch_s": first_catch,
        "empty_replies": empty, "tokens_by_model": _tokens_by_model(recs)})


def run_blitz_budget(case, buggy, fixed, ctx, deadline, ledger, tokens):
    """Blitz under the same enforced token budget (no call cap of its own beyond the safety net).
    The time each verified test was produced is captured from Blitz's own result events."""
    produced_at = {}
    t0 = time.monotonic()

    def capture(ev):
        if ev.get("type") == "result":
            r = ev.get("result") or {}
            if r.get("verified") and r.get("id") is not None and r["id"] not in produced_at:
                produced_at[r["id"]] = time.monotonic() - t0
    res = run_blitz(case, buggy, fixed, ctx, deadline, ledger, emit=capture)
    res["arm"] = "blitz_budget"
    first_valid, first_catch, n_valid = _first_valid_s(res.get("tests") or [], produced_at)
    res.update({"budget": tokens.summary(), "valid_tests": n_valid, "first_valid_s": first_valid,
                "first_catch_s": first_catch})
    return res


ARMS = {"existing": run_existing, "oneshot": run_oneshot, "oneshot_matched": run_oneshot_matched, "blitz": run_blitz,
        "oneshot_token_matched": None,   # token-matched runs with a per-case token budget (see arm_worker)
        "blitz_budget": run_blitz_budget, "plain_budget": run_plain_budget}   # enforced equal token budget
BUDGET_ARMS = ("blitz_budget", "plain_budget")


def open_trees(case):
    """The trees prepared by prepare_trees() (shared preparation), without re-materializing them."""
    base = TREES / case["id"]
    return R.WORK / case["repo"], base / "buggy", base / "fixed"


def arm_worker(case_id, arm, deadline, out_file, token_budget=None):
    """Run one arm in this (separate) process with a hard deadline (an absolute time.monotonic()
    value set by the parent at arm start, so process start-up counts) and a frozen call allowance."""
    from blitz import ai
    spec = json.loads(cases_file().read_text())
    case = next(c for c in spec["cases"] if c["id"] == case_id)
    ledger = CallLedger(CALL_ALLOWANCE[arm])
    ai.CALL_GUARD = ledger.reserve        # every dispatched request (incl. retries) reserves a slot
    _repo, buggy, fixed = open_trees(case)
    ctx = _ts_runner(fixed) if case["language"] == "typescript" else None
    try:
        if arm in BUDGET_ARMS:
            # an enforced token budget: every request reserves prompt + max_tokens under a lock
            from token_budget import TokenLedger
            tokens = TokenLedger(token_budget or 0, max_output=max_reply_tokens())
            ai.TOKEN_GUARD = tokens
            res = ARMS[arm](case, buggy, fixed, ctx, deadline, ledger, tokens)
            res["budget"] = tokens.summary()
            if ai.QUOTA_REFUSALS:
                res["quota_refusals"] = ai.QUOTA_REFUSALS
                res["error"] = res.get("error") or f"Fireworks usage cap refused {ai.QUOTA_REFUSALS} call(s): INVALID"
            res["calls"] = ledger.dispatched
            res["calls_refused"] = ledger.refused
            res["call_allowance"] = ledger.cap
            Path(out_file).write_text(json.dumps(res))
            return
        if arm == "oneshot_token_matched":
            ledger = CallLedger(40)          # safety net only; the token budget is the real limit
            ai.CALL_GUARD = ledger.reserve
            res = run_token_matched(case, buggy, fixed, ctx, deadline, ledger, token_budget or 0)
            res["calls_refused"] = ledger.refused
            Path(out_file).write_text(json.dumps(res))
            return
        res = ARMS[arm](case, buggy, fixed, ctx, deadline, ledger)
        if ai.QUOTA_REFUSALS:
            res["quota_refusals"] = ai.QUOTA_REFUSALS
            res["error"] = res.get("error") or f"Fireworks usage cap refused {ai.QUOTA_REFUSALS} call(s): INVALID"
    except Exception as exc:  # noqa: BLE001
        res = {"arm": arm, "catch": False, "catches": 0, "error": f"{type(exc).__name__}: {str(exc)[:200]}",
               "tests": [], "calls": ledger.dispatched, "incomplete": True}
    res["calls"] = ledger.dispatched
    res["calls_refused"] = ledger.refused
    res["call_allowance"] = ledger.cap
    Path(out_file).write_text(json.dumps(res))


def _warm_rust(tree, timeout=600):
    rc, out = _run_capped(["cargo", "test", "--quiet", "--lib", "--tests", "--no-run"], tree, timeout, _rs_env(tree))
    return rc == 0


def run_case(case, budget, arms=None, token_budget=None):
    """Shared preparation (checkouts, dependency install / warm build), then each arm in its own
    process with one hard `budget`-second deadline from arm start through scoring. `arms` picks
    the arms (default: the five-arm comparison); budget arms get the same enforced `token_budget`."""
    t0 = time.monotonic()
    repo, buggy, fixed = prepare_trees(case)
    prep = {"checkout_s": round(time.monotonic() - t0, 1)}
    t1 = time.monotonic()
    if case["language"] == "rust":
        prep["warm_build_ok"] = {"buggy": _warm_rust(buggy), "fixed": _warm_rust(fixed)}
    elif case["language"] == "typescript":
        _ts_runner(fixed)
    elif case["language"] == "python":
        R.project_python(fixed)
    prep["dependency_and_build_s"] = round(time.monotonic() - t1, 1)
    res = {"id": case["id"], "language": case["language"], "repo": case["repo"], "url": case["url"],
           "buggy": case["buggy"], "fixed": case["fixed"], "scope": case["scope"],
           "runner": case["runner"], "shared_preparation": prep, "arms": {}}
    import tempfile
    for arm in (arms or ("existing", "oneshot", "oneshot_matched", "blitz", "oneshot_token_matched")):
        tmp = Path(tempfile.mkstemp(prefix=f"smoke3-{arm}-", suffix=".json")[1])
        start = time.monotonic()
        argv = [sys.executable, str(Path(__file__).resolve()), "--arm-worker", case["id"], arm,
                repr(start + budget), str(tmp)]
        if arm in BUDGET_ARMS:
            argv.append(repr(float(token_budget or 0)))
        elif arm == "oneshot_token_matched":
            # the plain-AI baseline gets the token budget Blitz actually used on this case
            bl = res["arms"].get("blitz", {})
            argv.append(repr(float((bl.get("tokens") or {}).get("total") or 0)))
        proc = subprocess.Popen(argv, cwd=ROOT, start_new_session=True)
        try:
            proc.wait(timeout=budget + 5)        # the worker enforces the deadline itself; this is the backstop
            arm_res = json.loads(tmp.read_text()) if tmp.stat().st_size else None
        except subprocess.TimeoutExpired:
            _kill_group(proc)
            proc.wait()
            arm_res = None
        elapsed = round(time.monotonic() - start, 1)
        if arm_res is None:
            arm_res = {"arm": arm, "catch": False, "catches": 0, "tests": [], "incomplete": True,
                       "error": f"harness overrun: arm killed after {elapsed} s (cap {budget} s)"}
        arm_res["elapsed_s"] = elapsed                       # wall time of the whole arm process
        if elapsed > budget:
            arm_res["incomplete"] = True
            arm_res["overrun_s"] = round(elapsed - budget, 1)
            # results produced after the cap do not count
            if arm_res.get("catch"):
                arm_res["catch_after_cap"] = True
                arm_res["catch"] = False
        res["arms"][arm] = arm_res
        tmp.unlink(missing_ok=True)
        if STOP_ON_QUOTA and _hit_quota(arm_res):
            # the Fireworks usage cap refused this arm: stop the whole run here (report, don't
            # burn through); later arms / cases are recorded as not run
            QUOTA_STOP.set()
            break
    res["wall_s"] = round(time.monotonic() - t0, 1)
    return res


STOP_ON_QUOTA = os.environ.get("SMOKE3_STOP_ON_QUOTA") == "1"
QUOTA_STOP = threading.Event()


def _hit_quota(arm_res):
    text = json.dumps({k: arm_res.get(k) for k in ("error", "call_errors")})
    return bool(arm_res.get("quota_refusals")) or "usage cap" in text or "AIQuota" in text


ARMS_ORDER = ("existing", "oneshot", "oneshot_matched", "blitz", "oneshot_token_matched")


def summary_rows(results):
    rows = []
    present = {a for r in results for a in r.get("arms", {})}
    for arm in [a for a in ARMS_ORDER + BUDGET_ARMS if a in present] or ARMS_ORDER:
        arms = [r.get("arms", {}).get(arm, {}) for r in results]
        rows.append({
            "arm": arm, "cases": len(arms),
            "cases_caught": sum(1 for a in arms if a.get("catch")),
            "catches": sum(a.get("catches", 1 if a.get("catch") else 0) for a in arms),
            "calls": sum(a.get("calls", 0) or 0 for a in arms),
            "call_allowance": sum(a.get("call_allowance", 0) or 0 for a in arms),
            "token_budget": sum(a.get("token_budget", 0) or 0 for a in arms),
            "tokens_total": sum((a.get("tokens") or {}).get("total") or 0 for a in arms),
            "incomplete": sum(1 for a in arms if a.get("incomplete")),
            "errors": sum(1 for a in arms if a.get("error")),
            "elapsed_s": [a.get("elapsed_s") for a in arms],
            **({"valid_tests": sum(a.get("valid_tests") or 0 for a in arms),
                "first_valid_s": [a.get("first_valid_s") for a in arms],
                "overshoot": sum((a.get("budget") or {}).get("overshoot") or 0 for a in arms)}
               if arm in BUDGET_ARMS else {}),
        })
    return rows


def _tail_line(text, counts=None, kind=None):
    """One line for humans: the aggregated test counts (all targets) and the failure kind."""
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    detail = ""
    for l in lines:
        if re.search(r"assertion `left|assertion failed|AssertionError|panicked at|error\[E\d+\]", l):
            detail = l[:110]
            break
    if counts is not None:
        return f"{counts.get('passed', 0)} passed, {counts.get('failed', 0)} failed" + (f" ({kind})" if kind else "") \
            + (f" — {detail}" if detail else "")
    for l in reversed(lines):
        if re.search(r"\d+ (passed|failed|error)|test result:|AssertionError|error\[E\d+\]", l):
            return l[:120]
    return lines[-1][:120] if lines else ""


def write_outputs(results, meta, out_path=None):
    out_path = Path(out_path) if out_path else OUT_JSON
    out_path.write_text(json.dumps({"meta": meta, "summary": summary_rows(results), "cases": results}, indent=1))
    for r in results:
        if any(k in r["arms"] for k in BUDGET_ARMS):
            f = lambda a: "CATCH" if a.get("catch") else ("ERR" if a.get("error") else "miss")
            print(f"{r['id']:28s} " + " | ".join(
                f"{k}={f(a)} {a.get('catches', 0)} catch / {a.get('valid_tests', 0)} valid, "
                f"{(a.get('tokens') or {}).get('total', 0)} tok of {(a.get('budget') or {}).get('token_budget')}, "
                f"{a.get('calls', 0)} calls, first valid {a.get('first_valid_s')} s, {a.get('elapsed_s')} s"
                for k, a in r["arms"].items()))
            continue
        e, o, m, b = (r["arms"].get(k, {}) for k in ("existing", "oneshot", "oneshot_matched", "blitz"))
        f = lambda a: "CATCH" if a.get("catch") else ("ERR" if a.get("error") else "miss")
        print(f"{r['id']:28s} existing={f(e)} | oneshot={f(o)} ({o.get('elapsed_s')}s, {o.get('calls')} call) | "
              f"matched={f(m)} ({m.get('calls')} calls, {m.get('elapsed_s')}s) | blitz={f(b)} {b.get('catches', 0)}/{b.get('verified', 0)} "
              f"({b.get('elapsed_s')}s, {b.get('calls', 0)} calls, {b.get('status')})")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--arm-worker":
        _, _, case_id, arm, deadline, out_file, *rest = sys.argv[:7]
        arm_worker(case_id, arm, float(deadline), out_file, float(rest[0]) if rest else None)
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--budget", type=int, default=None)
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--out", default=None, help="results JSON to write (default benchmarks/smoke3_results.json); "
                                                "use a new file to keep the published results unchanged")
    ap.add_argument("--cases", default=None, help="case manifest (default benchmarks/smoke3_cases.json)")
    ap.add_argument("--arms", default=None, help="comma-separated arms to run (default: the five-arm comparison), "
                                                 "e.g. blitz_budget,plain_budget")
    ap.add_argument("--token-budget", type=int, default=None,
                    help="the enforced per-case token budget for blitz_budget / plain_budget (same for every arm)")
    ap.add_argument("--max-reply-tokens", type=int, default=None,
                    help="per-reply max_tokens cap for both budget arms (default 16384; round 2 froze 4096)")
    args = ap.parse_args()
    arms = tuple(a for a in (args.arms or "").split(",") if a) or None
    if arms and any(a in BUDGET_ARMS for a in arms) and not args.token_budget:
        ap.error("--token-budget is required for the budget arms")
    if args.cases:
        os.environ["SMOKE3_CASES"] = str(Path(args.cases).resolve())
    if args.max_reply_tokens:
        os.environ["SMOKE3_MAX_REPLY_TOKENS"] = str(args.max_reply_tokens)
    out_path = Path(args.out) if args.out else OUT_JSON
    spec = json.loads(cases_file().read_text())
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
    if arms:
        meta["arms"] = list(arms)
    if args.token_budget:
        from token_budget import MAX_OUTPUT, MIN_OUTPUT
        meta["token_budget_per_case"] = args.token_budget
        meta["max_reply_tokens"] = max_reply_tokens()
        meta["token_budget_rule"] = (f"enforced per arm and case: each request reserves its prompt estimate + "
                                     f"max_tokens (<= {max_reply_tokens()}) under a lock; refused below {MIN_OUTPUT} reply tokens; "
                                     f"a reply with no test in it is counted (empty_replies) and not saved as a blank test")
    results = []
    if args.workers <= 1:
        for c in cases:
            if QUOTA_STOP.is_set():
                results.append({"id": c["id"], "language": c["language"], "arms": {},
                                "not_run": "stopped: Fireworks usage cap reached"})
                continue
            try:
                results.append(run_case(c, budget, arms, args.token_budget))
            except Exception as exc:  # noqa: BLE001
                results.append({"id": c["id"], "language": c["language"], "arms": {"oneshot": {"error": str(exc)[:200]},
                                                                                   "blitz": {"error": str(exc)[:200]}}})
            write_outputs(results, meta, out_path)
    else:
        def one(c):
            if QUOTA_STOP.is_set():
                r = {"id": c["id"], "language": c["language"], "arms": {}, "not_run": "stopped: Fireworks usage cap reached"}
                with _lock:
                    results.append(r)
                return r
            try:
                r = run_case(c, budget, arms, args.token_budget)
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
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
