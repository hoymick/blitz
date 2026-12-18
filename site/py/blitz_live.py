"""Blitz in the browser (Pyodide): the same mutation engine, prompts and verification rules as
the local app, with pytest running inside WebAssembly. Called from live-worker.js; every
function takes and returns JSON-able values.

Nothing here touches the network: AI calls are made by live.js (with the user's own key,
straight to api.fireworks.ai) and only their text replies come back in here.
"""

import contextlib
import io
import os
import sys

from blitz import fixer, security, smart_mutants
from blitz.lang import PYTHON
from blitz.mutator import generate_mutants

WORK = "/work"
_seq = [0]


def _purge():
    for name in list(sys.modules):
        if name == "code_under_test" or name.startswith("test_code") or name.startswith("blitz_eval"):
            del sys.modules[name]


def _folder(code, tests):
    _seq[0] += 1
    d = f"{WORK}/r{_seq[0]}"
    os.makedirs(d, exist_ok=True)
    with open(f"{d}/code_under_test.py", "w") as fh:
        fh.write(code)
    files = []
    for i, text in enumerate(tests):
        name = f"test_code_{_seq[0]}_{i}.py"
        with open(f"{d}/{name}", "w") as fh:
            fh.write(text)
        files.append(f"{d}/{name}")
    return d, files


def run_tests(code, tests):
    """pytest on `code` (as code_under_test) + test files. Returns [status, output]."""
    import pytest

    if isinstance(tests, str):
        tests = [tests]
    d, files = _folder(code, tests)
    _purge()
    sys.path.insert(0, d)
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = pytest.main([*files, "-q", "--no-header", "-p", "no:cacheprovider", "-x",
                              "--import-mode=prepend"])
    except BaseException as exc:  # noqa: BLE001 - a crashing test run counts as a failure
        rc = 1
        out.write(f"{type(exc).__name__}: {exc}")
    finally:
        if d in sys.path:
            sys.path.remove(d)
        _purge()
    return ["pass" if rc == 0 else "fail", out.getvalue()[-2000:]]


def run_project(files, tests):
    """Real pytest on a small real project (the Real bug example): `files` maps package paths
    (e.g. "boltons/tableutils.py") to source, `tests` maps test paths to source. Each call gets a
    fresh folder and a fresh import of the package. Returns {status, output, passed, failed, errors, per_file}."""
    import re

    import pytest

    _seq[0] += 1
    d = f"{WORK}/p{_seq[0]}"
    tops = set()
    for rel, text in {**files, **tests}.items():
        os.makedirs(os.path.dirname(f"{d}/{rel}"), exist_ok=True)
        with open(f"{d}/{rel}", "w") as fh:
            fh.write(text)
    for rel in files:
        tops.add(rel.split("/")[0].removesuffix(".py"))
    for rel in tests:   # --import-mode=importlib names a test module after its path ("tests.test_x")
        tops.add(rel.split("/")[0].removesuffix(".py"))
        tops.add(rel.split("/")[-1].removesuffix(".py"))

    def purge():
        for name in list(sys.modules):
            if name.split(".")[0] in tops:
                del sys.modules[name]

    purge()
    sys.path.insert(0, d)
    out = io.StringIO()
    per_file = {}
    try:
        for rel in tests:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                rc = pytest.main([f"{d}/{rel}", "-q", "--no-header", "-p", "no:cacheprovider", "--rootdir", d,
                                  "--import-mode=importlib", "-rN"])
            text = buf.getvalue()
            counts = {k: int(n) for n, k in re.findall(r"(\d+) (passed|failed|error|errors)\b", text)}
            per_file[rel] = {"rc": int(rc), "passed": counts.get("passed", 0), "failed": counts.get("failed", 0),
                             "errors": counts.get("error", 0) + counts.get("errors", 0),
                             # the strict rule: a failure counts only if it is an assertion failure
                             "exc_kinds": sorted(set(re.findall(r"^E\s+(\w+(?:Error|Exception|Exit))\b", text, re.M))),
                             "output": text.replace(d + "/", "")[-1500:]}
            out.write(text)
    finally:
        if d in sys.path:
            sys.path.remove(d)
        purge()
    return {"per_file": per_file, "output": out.getvalue().replace(d + "/", "")[-3000:]}


def syntax_error(code, tests):
    import ast
    for label, text in (("code", code), ("tests", tests)):
        try:
            ast.parse(text)
        except SyntaxError as exc:
            return f"Your {label} {'is' if label == 'code' else 'are'} not valid Python: {exc}"
    return None


def mutants(code, with_security):
    ms, _ = generate_mutants(code)
    if with_security:
        ms = security.add_security_mutants(code, ms, "python")
    return ms


def smart_prompt(code, with_security):
    return smart_mutants.build_prompt(code, None, with_security)


def smart_parse(code, reply, start_id, existing_codes, with_security):
    ms, _, err = smart_mutants.generate_smart_mutants(
        code, lambda prompt, step=None: (reply, {}), start_id, set(existing_codes), security=with_security)
    return [ms, err]


def lane_prompt(code, tests, mutant, lane, n_lanes):
    """The exact prompt the local app's swarm lane would send (angle + temperature)."""
    target = fixer.SnippetTarget(code, tests)
    info = target.prompt_info(mutant)
    prompt = PYTHON.build_prompt(info, mutant)
    if mutant.get("impact"):
        prompt += (f"\n\nThis is a SECURITY bug. If it shipped: {mutant['impact']}. Write the test a security "
                   "reviewer would want: prove the protection works (e.g. the call is refused / raises).")
    angle, hint = fixer.ANGLES[lane % len(fixer.ANGLES)]
    if n_lanes > 1:
        prompt += fixer._ANGLE_TEMPLATE.format(name=angle, hint=hint)
    temperature = round(0.2 + 0.7 * (lane / (n_lanes - 1)), 2) if n_lanes > 1 else None
    return {"prompt": prompt, "angle": angle if n_lanes > 1 else None, "temperature": temperature,
            "retry": fixer._RETRY_TEMPLATE}


def check_reply(reply, mid):
    """Parse a model reply; apply the same name + anti-gaming rules as the local app."""
    reason, test_code = fixer.parse_reply(reply or "")
    if not PYTHON.has_test_named(test_code, mid):
        return {"ok": False, "reason": reason, "test_code": test_code,
                "detail": "no valid test function in reply", "feedback": PYTHON.missing_test_feedback(mid)}
    if PYTHON.inspects(test_code, "code_under_test"):
        return {"ok": False, "reason": reason, "test_code": test_code,
                "detail": "rejected: inspects implementation, not behaviour",
                "feedback": ("The test inspects or patches the implementation instead of testing behaviour. "
                             "Call the code and check what it returns, raises or changes.")}
    return {"ok": True, "reason": reason, "test_code": test_code, "metrics": PYTHON.metrics(test_code, mid)}


def verify(code, tests, test_code, mutant_code):
    """Passes on the original (with the existing tests) and fails on the mutant."""
    combined = tests.rstrip("\n") + "\n\n\n" + test_code + "\n"
    status, output = run_tests(code, combined)
    if status != "pass":
        return [False, f"The new test does not pass on the ORIGINAL code. pytest output:\n{output[-1200:].strip()}"]
    status_mut, _ = run_tests(mutant_code, combined)
    if status_mut != "fail":
        return [False, "The new test still passes on the MUTANT code, so it does not catch the bug. Make sure it "
                       "checks a value where the original and the mutated line behave differently."]
    return [True, ""]


def verify_detail(code, tests, test_code, mutant_code):
    """verify() plus both real pytest outputs, for the live demo's proof card
    (the test fails on the mutant and passes on the real code — shown as it ran)."""
    combined = tests.rstrip("\n") + "\n\n\n" + test_code + "\n"
    status, output = run_tests(code, combined)
    detail = {"fixed": {"status": status, "output": output[-1500:]}}
    if status != "pass":
        return [False, f"The new test does not pass on the ORIGINAL code. pytest output:\n{output[-1200:].strip()}", detail]
    status_mut, output_mut = run_tests(mutant_code, combined)
    detail["buggy"] = {"status": status_mut, "output": output_mut[-1500:]}
    if status_mut != "fail":
        return [False, "The new test still passes on the MUTANT code, so it does not catch the bug. Make sure it "
                       "checks a value where the original and the mutated line behave differently.", detail]
    return [True, "", detail]


def _eval(code, setup, call):
    d, _ = _folder(code, [])
    _purge()
    sys.path.insert(0, d)
    try:
        ns = {}
        exec(compile(setup, "<setup>", "exec"), ns)
        out = repr(eval(compile(call, "<call>", "eval"), ns))
    except BaseException as exc:  # noqa: BLE001
        out = "raises " + type(exc).__name__
    finally:
        sys.path.remove(d)
        _purge()
    return out[:400]


def breaking(code, test_code, mutant_code):
    target = fixer.SnippetTarget(code, "")
    found = fixer.extract_breaking_call(test_code, target.module_names())
    if not found:
        return None
    setup, call, display = found
    original, mutated = _eval(code, setup, call), _eval(mutant_code, setup, call)
    if original == mutated:
        return None
    return {"call": display, "original": original, "mutant": mutated}


def combine(tests, test_codes):
    return fixer.SnippetTarget("", tests).combine(test_codes)


def duplicates(results):
    """[{id, verified, test_code}] -> {id: duplicate_of} for verified tests that repeat an earlier
    one (same code under any name, or the same assertions on the same inputs)."""
    rs = [dict(r) for r in results]
    fixer.mark_duplicate_tests(rs)
    return {str(r["id"]): r["duplicate_of"] for r in rs if r.get("duplicate")}
