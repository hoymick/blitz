"""AI fix flow: swarm test writing, verification, honest scoring.

For each missed mutant, N parallel "lanes" (the swarm) each ask Nexus for one
test, with different temperatures and angle hints. Every candidate is
verified two ways (passes on the original, fails on the mutant); the winner
among verified candidates is the simplest test. Mutants with no verified
test get an equivalence check. Each fixed mutant gets a concrete breaking
input, computed by actually running original vs mutant.

The flow is target-agnostic: `SnippetTarget` (single pasted module) here,
`ProjectTarget` (real repos) in project.py. A target provides:
    prompt_info(mutant) -> dict(source, tests, module, import_hint)
    verify(test_code, mutant) -> (ok: bool, feedback: str)
    combine(test_codes) -> str          # full new test file text
    rescore(mutants, verified_results) -> list[status]   # results carry test_code (+ module)
    compare(setup, call, mutant) -> (original_repr, mutant_repr) | None
    module_names() -> set[str]          # names importable from the module
"""

import ast
import json
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

from blitz import ai
from blitz import stats
from blitz.mutator import generate_mutants
from blitz.runner import eval_call_on_code, run_pytest

MAX_PARALLEL = 8          # mutants judged in parallel (pytest)
MAX_LANES = 8
DEFAULT_SWARM = 5
_STATUS_MAP = {"fail": "caught", "pass": "missed", "timeout": "timeout"}

ANGLES = [
    ("boundary value", "Probe the exact boundary value where the original and the mutated line disagree."),
    ("exact equality", "Assert the exact returned value with ==, not a loose or approximate check."),
    ("error case", "If they differ on an error or edge path (exception, empty input, zero, None), test that path."),
    ("minimal input", "Use the smallest, simplest input that tells the original and the mutant apart."),
    ("property-style", "Check a relationship or invariant the original satisfies and the mutant breaks."),
]

_jobs = {}
_lock = threading.Lock()
# AI calls run wide (they wait on the network), but verification runs pytest twice per candidate
# and is CPU-bound: a 5-agent swarm on 10 bugs would start 50+ pytest processes at once and
# starve them into timeouts. Candidates queue for one of these slots instead.
import os as _os  # noqa: E402
VERIFY_SLOTS = threading.BoundedSemaphore(max(2, (_os.cpu_count() or 4)))


# --- prompts -------------------------------------------------------------------

_PROMPT_TEMPLATE = """You are helping improve a pytest test suite using mutation testing.

The module under test is imported as `{module}`. Here is its original source:

```python
{source}
```

Here are the existing tests:

```python
{tests}
```

A "mutant" is a copy of that module with exactly one small change. In this mutant, line {line} was changed:

- original line: {before}
- mutated line:  {after}

The existing tests have a gap: they still PASS against the mutant, so they cannot tell the original code apart from the mutated code.

Write ONE new pytest test function whose name starts with `test_blitz_{id}` (you may add a short descriptive suffix, e.g. `test_blitz_{id}_boundary`), that:
- {import_hint}
- PASSES when run against the original code above
- FAILS when run against the mutant (the same code, except line {line} reads `{after}` instead of `{before}`)
- must fail on the mutant because of an explicit assertion: `assert ...` (or `pytest.raises(...)` / `pytest.warns(...)` when the correct behaviour is an exception, or `pytest.fail(...)`). A test that fails because the code raised an unexpected exception, or with a NameError / ImportError / AttributeError, is rejected: assert on the returned value, and when the correct behaviour is an exception assert that it is raised
- is deterministic: no randomness, current time, sleeping or network access
- tests observable BEHAVIOUR only: call the code and check results, return values, raised errors or state; never inspect source code, bytecode (`__code__`, `co_consts`), `inspect`/`dis`, stack frames or local variables (`sys.settrace`, `sys._getframe`, `f_locals`), function attributes like `__defaults__`, or read the module's file; never monkeypatch built-ins (`builtins.max`, ...) or the module under test's own functions/constants

Also explain in one plain-English sentence why the existing tests missed this bug (e.g. "Your tests never check the exact boundary age of 18."), and in one more plain-English sentence what would go wrong for a user if this bug shipped (e.g. "18-year-olds would be told they can't vote, and your tests wouldn't notice.").

Reply in exactly this format and nothing else:

REASON: <one plain-English sentence>
MATTERS: <one plain-English sentence: what goes wrong for a user if this bug ships>

```python
<the single test function, with its imports inside or above it>
```"""

_RETRY_TEMPLATE = """

Your previous attempt failed verification:

{error}

Think about why it failed, then try again with a corrected test function."""

_ANGLE_TEMPLATE = "\n\nAngle for this attempt — {name}: {hint}"

_EQUIV_TEMPLATE = """You are reviewing a mutation-testing result for this Python module (imported as `{module}`):

```python
{source}
```

Mutant: line {line} changed from `{before}` to `{after}`. No test could be found that passes on the original and fails on the mutant.

Is this mutant EQUIVALENT (behaves identically to the original for every possible input)?

Reply with STRICT JSON only (no prose, no markdown):
{{"equivalent": true or false, "why": "<one short sentence>", "setup": "<python statements to run first, e.g. imports from {module}; may be empty>", "call": "<one python expression that returns a different value (or raises differently) on the mutant than on the original; empty string if equivalent>"}}"""


def build_prompt(info, mutant):
    return _PROMPT_TEMPLATE.format(
        module=info["module"], source=info["source"].strip(), tests=(info["tests"] or "").strip(),
        import_hint=info["import_hint"], line=mutant["line"],
        before=mutant["before"].strip(), after=mutant["after"].strip(), id=mutant["id"],
    )


def parse_reply(text):
    """Extract (reason, test_code) from a model reply; strip markdown fences."""
    reason = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("reason:"):
            reason = stripped.split(":", 1)[1].strip()
            break
    match = re.search(r"```(?:[\w+-]+)?[ \t]*\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    test_code = match.group(1).strip() if match else None
    return reason, test_code


def assertion_fingerprint(code):
    """What a Python test checks, independent of names and spelling: the set of (expression,
    expected) pairs its asserts compare (`assert f(18) is True`, `assert f(18) == True` and
    `assert f(18)` are the same check; simple local variables are inlined) plus every
    `pytest.raises(E)` block. Two tests with the same non-empty fingerprint test the same
    input/output. None when the test can't be parsed or has no assertions."""
    import ast
    try:
        tree = ast.parse(code or "")
    except SyntaxError:
        return None
    dump = lambda n: ast.dump(n, include_attributes=False)
    checks = set()
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        env = {}

        def sub(node):
            class Inline(ast.NodeTransformer):
                def visit_Name(self, n):
                    return env.get(n.id, n) if isinstance(n.ctx, ast.Load) else n
            return Inline().visit(ast.parse(ast.unparse(node), mode="eval").body)
        for st in ast.walk(fn):
            if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                env[st.targets[0].id] = sub(st.value)
            elif isinstance(st, ast.Assert):
                t = sub(st.test)
                if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.Not):
                    checks.add((dump(t.operand), "eq", dump(ast.Constant(False))))
                elif isinstance(t, ast.Compare) and len(t.ops) == 1:
                    op = "eq" if isinstance(t.ops[0], (ast.Eq, ast.Is)) else type(t.ops[0]).__name__
                    right = t.comparators[0]
                    left = t.left
                    if isinstance(left, ast.Constant) and not isinstance(right, ast.Constant):
                        left, right = right, left            # `True == f(x)` is `f(x) == True`
                    checks.add((dump(left), op, dump(right)))
                else:
                    checks.add((dump(t), "eq", dump(ast.Constant(True))))
            elif isinstance(st, ast.With):
                for item in st.items:
                    c = item.context_expr
                    if isinstance(c, ast.Call) and getattr(c.func, "attr", None) == "raises":
                        body = [dump(sub(b.value)) for b in st.body if isinstance(b, ast.Expr)]
                        checks.add(("raises", dump(c.args[0]) if c.args else "", tuple(body)))
    return frozenset(checks) or None


def _normalize_test(code):
    """Canonical form of a test's code: AST dump without docstrings, any test name (same as
    hybrid.normalize_test; kept here so the in-browser engine needs no extra module)."""
    import ast
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return " ".join((code or "").split())
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            node.name = "f"
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                node.body = node.body[1:] or [ast.Pass()]
    return ast.dump(tree, include_attributes=False)


def mark_duplicate_tests(results):
    """Mark verified results whose test repeats an earlier one: identical code (any test name) or
    the same assertions on the same inputs. Keeps the first; returns how many were marked."""
    seen_code, seen_checks, dup = {}, {}, 0
    for r in results:
        if not r.get("verified"):
            continue
        code = r.get("test_code") or ""
        k1 = _normalize_test(code)
        k2 = assertion_fingerprint(code)
        first = seen_code.get(k1) or (seen_checks.get(k2) if k2 else None)
        if first is not None:
            r["duplicate"] = True          # verified, but the same test as an earlier one: counted once
            r["duplicate_of"] = first
            dup += 1
            continue
        seen_code[k1] = r.get("id")
        if k2:
            seen_checks[k2] = r.get("id")
    return dup


def parse_matters(text):
    """The "MATTERS:" line of a reply: one plain-English sentence on what goes wrong for a user if
    the bug ships (asked for in the same call that writes the test). None if absent."""
    for line in (text or "").splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("matters:"):
            return stripped.split(":", 1)[1].strip() or None
    return None


def has_test_named(test_code, mid):
    return bool(test_code and re.search(rf"^\s*def test_blitz_{mid}(?:_\w+)?\s*\(", test_code, re.M))


# --- candidate quality (winner selection) ----------------------------------------

_BAD_PATTERNS = re.compile(
    r"\bimport random\b|\bfrom random\b|\brandom\.|\btime\.(time|sleep)\(|\bdatetime\.(now|today)\("
    r"|\bsocket\b|\brequests\b|\burllib\b|\bhttp\.client\b|\bos\.environ\b"
)


_INTROSPECTION = re.compile(
    r"__code__|\bco_consts\b|\bco_code\b|\bco_names\b|__defaults__|__kwdefaults__|__closure__|__globals__"
    r"|\binspect\.|\bimport inspect\b|\bfrom inspect\b|\bgetsource|\bimport dis\b|\bdis\.|\bfrom dis\b"
    r"|\bast\.parse\b|__file__|code_under_test\.py|\.py[\"']\s*\)"
    r"|\bsettrace\b|\bsetprofile\b|_getframe|currentframe|\bf_locals\b|\bf_globals\b|\bf_back\b|\bget_referrers\b"
    r"|\bbuiltins\b|__builtins__"
)


def inspects_implementation(test_code, module=None):
    """True if a test looks at source/bytecode/function internals instead of behaviour,
    patches built-ins, or monkeypatches the module under test itself."""
    code = test_code or ""
    if _INTROSPECTION.search(code):
        return True
    if module:
        last = re.escape(module.rsplit(".", 1)[-1])
        full = re.escape(module)
        if re.search(rf"(setattr|patch|patch\.object)\(\s*['\"]{full}[.'\"]", code) or \
                re.search(rf"(setattr|patch\.object)\(\s*{last}\s*,", code):
            return True
    return False


def candidate_metrics(test_code, mid):
    lines = [l for l in test_code.splitlines() if l.strip() and not l.strip().startswith("#")]
    asserts = len(re.findall(r"^\s*assert\b|pytest\.raises|pytest\.approx", test_code, re.M))
    name = re.search(rf"def (test_blitz_{mid}\w*)", test_code)
    clear_name = bool(name and len(name.group(1)) > len(f"test_blitz_{mid}") + 2)
    return {
        "lines": len(lines),
        "asserts": asserts,
        "nondeterministic": bool(_BAD_PATTERNS.search(test_code)),
        "clear_name": clear_name,
    }


def pick_winner(candidates):
    """Simplest verified candidate: deterministic, fewest lines, fewest asserts, clear name."""
    verified = [c for c in candidates if c["verified"]]
    if not verified:
        return None
    return min(verified, key=lambda c: (
        c["metrics"]["nondeterministic"], c["metrics"]["lines"], c["metrics"]["asserts"],
        not c["metrics"]["clear_name"], c["ms"] or 0,
    ))


# --- breaking input (Part D) ---------------------------------------------------------

_SKIP_CALLS = {"len", "round", "abs", "sum", "min", "max", "sorted", "list", "dict", "set",
               "tuple", "str", "int", "float", "bool", "isinstance", "type", "repr", "print"}


class _InlineLiterals(ast.NodeTransformer):
    def __init__(self, literals):
        self.literals = literals

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Load) and node.id in self.literals:
            return ast.copy_location(self.literals[node.id], node)
        return node


def extract_breaking_call(test_code, module_names):
    """Find the first call into the module inside an assert / pytest.raises.

    Returns (setup_code, call_expr, display_expr) or None.
    """
    try:
        tree = ast.parse(test_code)
    except SyntaxError:
        return None
    func = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                 and n.name.startswith("test_blitz_")), None)
    if func is None:
        return None
    top_imports = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]

    def interesting(call):
        f = call.func
        if isinstance(f, ast.Name):
            return f.id in module_names and f.id not in _SKIP_CALLS
        if isinstance(f, ast.Attribute):  # obj.method(...) or module.func(...)
            root = f.value
            while isinstance(root, ast.Attribute):
                root = root.value
            return isinstance(root, ast.Name) and root.id not in ("pytest", "math", "self")
        return False

    for idx, stmt in enumerate(func.body):
        targets = []
        if isinstance(stmt, ast.Assert):
            targets = [stmt.test]
        elif isinstance(stmt, ast.With) and any(
                "raises" in ast.unparse(item.context_expr) for item in stmt.items):
            targets = stmt.body
        for target in targets:
            calls = [n for n in ast.walk(target) if isinstance(n, ast.Call) and interesting(n)]
            if not calls:
                continue
            call = calls[0]
            setup_stmts = top_imports + func.body[:idx]
            if isinstance(stmt, ast.With):  # statements inside the raises-block before the call
                setup_stmts = setup_stmts + stmt.body[: stmt.body.index(target)]
            literals = {}
            for s in setup_stmts:
                if isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name):
                    try:
                        ast.literal_eval(s.value)
                        literals[s.targets[0].id] = s.value
                    except (ValueError, SyntaxError, TypeError):
                        pass
            display = ast.unparse(_InlineLiterals(literals).visit(ast.parse(ast.unparse(call), mode="eval")))
            setup = "\n".join(ast.unparse(s) for s in setup_stmts)
            return setup, ast.unparse(call), display
    return None


def _python_lang():
    from blitz.lang import PYTHON
    return PYTHON


def lang_of(target, mutant):
    """The language helper for one mutant (JS projects can mix .ts and .js files)."""
    if hasattr(target, "lang_for"):
        return target.lang_for(mutant)
    return getattr(target, "lang", None) or _python_lang()


# --- the snippet target (pasted module + tests) -----------------------------------------

class SnippetTarget:
    kind = "snippet"

    def __init__(self, code, tests):
        self.code = code
        self.tests = tests

    def prompt_info(self, mutant):
        return {
            "source": self.code, "tests": self.tests, "module": "code_under_test",
            "import_hint": "imports what it needs from `code_under_test`",
        }

    def verify(self, test_code, mutant):
        combined = self.tests.rstrip("\n") + "\n\n\n" + test_code + "\n"
        status, output = run_pytest(self.code, combined)
        if status != "pass":
            return False, ("The new test does not pass on the ORIGINAL code "
                           f"(pytest status: {status}). pytest output:\n{(output or '')[-1200:].strip()}")
        from blitz import assertions
        if assertions.passed_count("python", output) < 1:
            return False, "No test ran on the ORIGINAL code (0 tests passed)."
        status_mut, out_mut = run_pytest(mutant["code"], combined)
        if status_mut != "fail":
            return False, ("The new test still passes on the MUTANT code, so it does not catch the bug. "
                           "Make sure it checks a value where the original and the mutated line behave differently.")
        kind = assertions.classify_failure("python", out_mut)
        if kind != "assertion":
            return False, assertions.rejection("python", kind)
        return True, ""

    def combine(self, test_codes):
        if not test_codes:
            return self.tests
        return self.tests.rstrip("\n") + "\n\n\n" + "\n\n\n".join(test_codes) + "\n"

    def rescore(self, mutants, verified_results):
        text = self.combine([r["test_code"] for r in verified_results])
        with ThreadPoolExecutor(max_workers=getattr(self, "max_workers", MAX_PARALLEL)) as pool:
            return list(pool.map(lambda m: _STATUS_MAP[run_pytest(m["code"], text)[0]], mutants))

    def compare(self, setup, call, mutant):
        original = eval_call_on_code(self.code, setup, call)
        mutated = eval_call_on_code(mutant["code"], setup, call)
        if original is None or mutated is None:
            return None
        return original, mutated

    def module_names(self):
        try:
            tree = ast.parse(self.code)
        except SyntaxError:
            return set()
        return {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))}


# --- one lane: one AI attempt (+1 retry when the swarm has a single lane) -------------

def _past(deadline):
    return deadline is not None and time.perf_counter() >= deadline


def run_lane(target, mutant, lane, n_lanes, chat, emit=None, model=None, deadline=None):
    mid = mutant["id"]
    lang = lang_of(target, mutant)
    info = target.prompt_info(mutant)
    angle_name, angle_hint = ANGLES[lane % len(ANGLES)]
    temperature = round(0.2 + 0.7 * (lane / (n_lanes - 1)), 2) if n_lanes > 1 else None
    prompt = lang.build_prompt(info, mutant)
    if mutant.get("impact"):
        prompt += (f"\n\nThis is a SECURITY bug. If it shipped: {mutant['impact']}. Write the test a security "
                   "reviewer would want: prove the protection works (e.g. the call is refused / raises).")
    if n_lanes > 1:
        prompt += _ANGLE_TEMPLATE.format(name=angle_name, hint=angle_hint)
    max_attempts = 2 if n_lanes == 1 else 1
    # a language can ask for one extra attempt when the candidate didn't compile (Rust: the
    # compiler's errors go back to the model once; anything else still ends the lane)
    compile_retry = bool(getattr(lang, "retry_on_compile_error", False))
    started = time.perf_counter()
    cand = {"lane": lane, "angle": angle_name if n_lanes > 1 else None, "temperature": temperature,
            "model": None, "note": None, "ms": None, "verified": False, "test_code": None,
            "reason": None, "detail": None, "metrics": None, "calls": 0}

    def state(s):
        if emit:
            emit({"type": "lane", "id": mid, "lane": lane, "state": s, "model": cand["model"],
                  "ms": cand["ms"], "angle": cand["angle"]})

    feedback = ""
    attempt = 0
    while attempt < max_attempts:
        attempt += 1
        if _past(deadline):
            cand["deferred"], cand["detail"] = True, "budget expired before the AI call"
            break
        state("writing")
        full = prompt + ("" if not feedback else _RETRY_TEMPLATE.format(error=feedback))
        step = (f"swarm #{mid} lane {lane + 1}" if n_lanes > 1
                else f"write test for mutant #{mid} (attempt {attempt})")
        try:
            reply, call = chat(full, step=step, temperature=temperature, model=model)
        except Exception as exc:  # noqa: BLE001 - network/API failure → lane fails
            cand["detail"] = f"AI call failed: {exc}"
            if "budget expired" in str(exc):
                cand["deferred"] = True
            break
        cand["calls"] += 1
        cand["model"], cand["note"] = call.get("model"), call.get("note")
        reason, test_code = parse_reply(reply)
        cand["why_matters"] = parse_matters(reply) or cand.get("why_matters")
        cand["test_code"], cand["reason"] = test_code, reason
        if not lang.has_test_named(test_code, mid):
            feedback = lang.missing_test_feedback(mid)
            cand["detail"] = "no valid test function in reply"
            cand.setdefault("rejections", []).append(cand["detail"])
            continue
        if lang.inspects(test_code, info.get("module")):
            feedback = ("The test inspects or patches the implementation (source, bytecode, stack frames, "
                        "built-ins, or the module under test itself) instead of testing behaviour. Call the "
                        "code and check what it returns, raises or changes.")
            cand["detail"] = "rejected: inspects implementation, not behaviour"
            cand.setdefault("rejections", []).append(cand["detail"])
            continue
        if _past(deadline):
            cand["deferred"], cand["detail"] = True, "budget expired before verification"
            break
        state("verifying")
        v0 = time.perf_counter()
        with VERIFY_SLOTS:
            ok, feedback = target.verify(test_code, mutant)
        if emit:   # the Nexus stats bar sums verification time (both test runs of this candidate)
            emit({"type": "verify_time", "id": mid, "lane": lane, "ms": int((time.perf_counter() - v0) * 1000),
                  "runtime": "pytest"})
        if ok:
            cand["verified"], cand["detail"] = True, None
            cand["metrics"] = lang.metrics(test_code, mid)
            break
        cand["detail"] = feedback.splitlines()[0] if feedback else "failed verification"
        cand.setdefault("rejections", []).append(cand["detail"])
        if (compile_retry and attempt == max_attempts and not cand.get("compile_retried")
                and (feedback or "").startswith("The new test does not compile")):
            cand["compile_retried"] = True
            max_attempts += 1          # one more attempt, with the compiler's errors as feedback
    cand["ms"] = int((time.perf_counter() - started) * 1000)
    if cand.get("deferred"):
        cand["verified"] = False
    state("deferred" if cand.get("deferred") else ("verified" if cand["verified"] else "failed"))
    return cand


def fix_mutant(code, tests, mutant, chat_fn, on_state=None):
    """Level-2 compatible single-lane fix (one attempt + one retry)."""
    target = SnippetTarget(code, tests)

    def chat(prompt, step, temperature=None, model=None):
        return chat_fn(prompt, step=step)

    def emit(ev):
        if on_state and ev.get("state") in ("writing", "verifying"):
            on_state(ev["state"])

    cand = run_lane(target, mutant, 0, 1, chat, emit=emit)
    return _result(mutant, [cand], cand if cand["verified"] else None, cand["ms"])


def _result(mutant, lanes, winner, ms):
    return {
        "id": mutant["id"], "line": mutant["line"], "before": mutant["before"],
        "after": mutant["after"], "file": mutant.get("file"), "module": mutant.get("module"),
        "smart": mutant.get("smart", False),
        "security": mutant.get("security", False), "kind": mutant.get("kind"), "impact": mutant.get("impact"),
        "verified": winner is not None,
        "test_code": winner["test_code"] if winner else (lanes[-1]["test_code"] if lanes else None),
        "reason": winner["reason"] if winner else next((l["reason"] for l in lanes if l["reason"]), None),
        "why_matters": (winner or {}).get("why_matters") or next((l.get("why_matters") for l in lanes if l.get("why_matters")), None),
        "attempts": sum(l["calls"] for l in lanes),
        "model_used": winner["model"] if winner else (lanes[-1]["model"] if lanes else None),
        "ms": ms,
        "detail": None if winner else next((l["detail"] for l in lanes if l["detail"]), None),
        "lanes": [{**{k: l[k] for k in ("lane", "angle", "temperature", "model", "note", "ms",
                                        "verified", "detail", "metrics", "test_code")},
                   "calls": l.get("calls"), "rejections": l.get("rejections", []),
                   "compile_retried": bool(l.get("compile_retried"))} for l in lanes],
        "winner": winner["lane"] if winner else None,
        "breaking": None,
        "equivalence": None,
    }


# --- equivalence (Part C) -------------------------------------------------------------

def _parse_json_object(text):
    text = (text or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end < start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def check_equivalence(target, mutant, chat):
    info = target.prompt_info(mutant)
    prompt = lang_of(target, mutant).equiv_prompt(info, mutant)
    verdict = {"verdict": "unresolved", "why": None, "call": None, "original": None, "mutant": None}
    try:
        reply, _ = chat(prompt, step=f"equivalence #{mutant['id']}", temperature=0.2, model=None)
    except Exception as exc:  # noqa: BLE001
        verdict["why"] = f"AI call failed: {exc}"
        return verdict
    data = _parse_json_object(reply) or {}
    ai_equivalent = bool(data.get("equivalent"))
    verdict["why"] = (data.get("why") or "").strip() or None
    call = (data.get("call") or "").strip()
    setup = data.get("setup") or ""
    if call:
        verdict["call"] = call
        outcome = target.compare(setup, call, mutant)
        if outcome:
            verdict["original"], verdict["mutant"] = outcome
            if outcome[0] != outcome[1]:
                verdict["verdict"] = "uncovered"  # proven different → needs a test
                return verdict
    if ai_equivalent:
        verdict["verdict"] = "likely_equivalent"
    return verdict


# --- the whole flow ----------------------------------------------------------------------

def _percentile(values, pct):
    if not values:
        return None
    values = sorted(values)
    k = (len(values) - 1) * pct / 100
    lo, hi = int(k), min(int(k) + 1, len(values) - 1)
    return int(values[lo] + (values[hi] - values[lo]) * (k - lo))


def fix_flow(target, targets, pool_mutants, score_before=None, swarm=1, ultrafast=False,
             emit=None, equivalence=True, sequential=False, deadline=None, fast=False, rescore_estimate_s=None,
             regression_pass=False, regression_prompt=None, max_calls=None):
    """Swarm-fix `targets` (missed mutants); re-score over `pool_mutants`.

    `max_calls`: the AI calls this fix may make (a fixed call budget). The lanes are spread so every
    missed mutant gets at least one call (in the given order, nearest the change first); with more
    bugs than calls, the first `max_calls` bugs are attempted and the rest are deferred.

    `sequential=True` is the race baseline: one AI call at a time, one verification at a time.
    `deadline` (perf_counter time) is the end-to-end budget: no new AI call or verification starts
    after it; bugs not fixed by then are `deferred` and the summary is `status: incomplete`.
    `fast` (PR fast path): the first verified candidate for a bug wins immediately (the result is
    emitted as soon as it is ready) and equivalence checks are skipped.
    `regression_pass` (hybrid fast path): one one-shot call (`regression_prompt`) runs first, in
    the same pool as the swarm; its test is published as soon as it is verified the same way
    (passes on the original, fails on a mutant of the changed lines) while the swarm continues.

    Returns the summary dict (also emitted as the final "done" event by callers).
    """
    emit = emit or (lambda ev: None)
    n_lanes = max(1, min(MAX_LANES, int(swarm or 1)))
    budget_deferred = []
    if max_calls is not None and targets:
        room = max(0, int(max_calls))
        if len(targets) > room:
            budget_deferred = targets[room:]
            targets = targets[:room]
        if targets:
            n_lanes = max(1, min(n_lanes, room // len(targets)))
    model = ai.ULTRAFAST_MODEL if ultrafast else None
    calls = []
    calls_lock = threading.Lock()
    t_start = time.perf_counter()

    def chat(prompt, step, temperature=None, model=None, group="swarm"):
        extra = {}
        if deadline is not None:      # bound each AI call by what is left of the budget
            remaining = deadline - time.perf_counter()
            if remaining <= 2:
                raise TimeoutError("budget expired before the AI call")
            extra["timeout"] = max(5.0, min(60.0, remaining))
        reply, record = ai.chat(prompt, step, temperature=temperature, model=model, group=group, **extra)
        record = {"group": group, "note": None, **record}
        with calls_lock:
            calls.append(record)
        emit({"type": "ai_call", "call": record})
        return reply, record

    # ---- phase 1: swarm (all lanes of all mutants in one pool) ----
    per_mutant = {m["id"]: [] for m in targets}
    started_at = {}
    results = {}
    verifying_sent = set()
    verifying_lock = threading.Lock()

    def lane_emit(ev):
        emit(ev)
        if ev.get("state") == "verifying":  # mutant-level state (Level 2 UI compatible)
            with verifying_lock:
                if ev["id"] in verifying_sent:
                    return
                verifying_sent.add(ev["id"])
            emit({"type": "state", "id": ev["id"], "state": "verifying"})

    t_swarm = time.perf_counter()
    first_verified_ms = None
    deferred = set()
    target.deadline = deadline   # targets cap their pytest timeouts so in-flight checks stop at the budget
    target.fast = fast           # fast mode: verify a candidate on its own test file (pass original, fail mutant)
    regression_result = None
    use_regression = bool(regression_pass and regression_prompt and hasattr(target, "verify_regression"))

    def regression_lane():
        from blitz import hybrid
        started = time.perf_counter()
        first = targets[0]
        cand = {"lane": "regression", "angle": "regression pass", "temperature": None, "model": None, "note": None,
                "ms": None, "verified": False, "test_code": None, "reason": None, "detail": None, "metrics": None,
                "calls": 0, "deferred": False}
        if _past(deadline):
            cand["deferred"], cand["detail"] = True, "budget expired before the regression pass"
            return cand
        try:
            reply, call = chat(regression_prompt, step="regression pass", temperature=None, model=model,
                               group="regression")
        except Exception as exc:  # noqa: BLE001
            cand["detail"] = f"AI call failed: {exc}"
            if "budget expired" in str(exc):
                cand["deferred"] = True
            return cand
        cand["calls"] += 1
        cand["model"], cand["note"] = call.get("model"), call.get("note")
        reason, _ = parse_reply(reply)
        code = hybrid.extract_code(reply)
        cand["reason"] = reason or "one-shot regression test for the changed behaviour"
        cand["test_code"] = code
        if "def test_" not in code:
            cand["detail"] = "no test function in the regression reply"
            return cand
        if lang_of(target, first).inspects(code, first.get("module")):
            cand["detail"] = "rejected: inspects implementation, not behaviour"
            return cand
        if _past(deadline):
            cand["deferred"], cand["detail"] = True, "budget expired before verification"
            return cand
        with VERIFY_SLOTS:
            ok, detail = target.verify_regression(code, targets)
        if ok:
            cand["verified"], cand["detail"] = True, None
            cand["metrics"] = lang_of(target, first).metrics(code, "regression")
        else:
            cand["detail"] = (detail or "failed verification").splitlines()[0]
        cand["ms"] = int((time.perf_counter() - started) * 1000)
        emit({"type": "lane", "id": "regression", "lane": "regression", "state": "verified" if cand["verified"] else "failed",
              "model": cand["model"], "ms": cand["ms"], "angle": "regression pass"})
        return cand

    def regression_result_of(cand):
        first = targets[0]
        res = {"id": "regression", "line": first["line"], "before": "", "after": "", "file": first.get("file"),
               "module": first.get("module"), "smart": False, "security": False, "kind": "regression", "impact": None,
               "verified": bool(cand["verified"]), "test_code": cand["test_code"], "reason": cand["reason"],
               "attempts": cand["calls"], "model_used": cand["model"], "ms": cand["ms"], "detail": cand["detail"],
               "lanes": [{k: cand[k] for k in ("lane", "angle", "temperature", "model", "note", "ms",
                                               "verified", "detail", "metrics", "test_code")}],
               "winner": "regression" if cand["verified"] else None, "breaking": None, "equivalence": None}
        if cand.get("deferred"):
            res["deferred"] = True
        return res

    if sequential:
        target.max_workers = 1
    with ThreadPoolExecutor(max_workers=1 if sequential else max(1, min(64, n_lanes * len(targets) + 1))) as pool:
        futures = {}
        if use_regression:      # the one-shot regression pass starts first, in the same pool as the swarm
            futures[pool.submit(regression_lane)] = None
        for m in targets:
            started_at[m["id"]] = time.perf_counter()
            emit({"type": "state", "id": m["id"], "state": "writing"})
            for lane in range(n_lanes):
                fut = pool.submit(
                    run_lane, target, m, lane, n_lanes,
                    lambda p, step, temperature=None, model=None: chat(p, step, temperature, model, "swarm"),
                    lane_emit, model, deadline,
                )
                futures[fut] = m
        for fut in as_completed(futures):
            m = futures[fut]
            if m is None:       # the regression pass: publish the moment it is verified
                cand = fut.result()
                regression_result = regression_result_of(cand)
                if regression_result["verified"]:
                    if first_verified_ms is None:
                        first_verified_ms = int((time.perf_counter() - t_start) * 1000)
                    emit({"type": "result", "result": regression_result})
                continue
            mid = m["id"]
            cand = fut.result()
            per_mutant[mid].append(cand)
            if mid in results:
                continue
            if fast and cand["verified"]:   # first verified candidate wins, right now
                res = _result(m, [cand], cand, int((time.perf_counter() - started_at[mid]) * 1000))
                results[mid] = res
                if first_verified_ms is None:
                    first_verified_ms = int((time.perf_counter() - t_start) * 1000)
                emit({"type": "result", "result": res})
            elif len(per_mutant[mid]) == n_lanes:
                lanes = sorted(per_mutant[mid], key=lambda c: c["lane"])
                winner = pick_winner(lanes)
                res = _result(m, lanes, winner, int((time.perf_counter() - started_at[mid]) * 1000))
                results[mid] = res
                if not equivalence or winner or fast:
                    if winner and first_verified_ms is None:
                        first_verified_ms = int((time.perf_counter() - t_start) * 1000)
                    emit({"type": "result", "result": res})
    # bugs with no verified candidate: deferred when the budget ran out (or lanes never started)
    for m in targets:
        mid = m["id"]
        if mid not in results:
            lanes = sorted(per_mutant[mid], key=lambda c: c["lane"])
            res = _result(m, lanes, None, int((time.perf_counter() - started_at.get(mid, t_swarm)) * 1000))
            results[mid] = res
            emit({"type": "result", "result": res})
        res = results[mid]
        if not res["verified"]:
            lanes = per_mutant[mid]
            if _past(deadline) or not lanes or all(l.get("deferred") for l in lanes):
                res["deferred"] = True
                res["detail"] = res.get("detail") or "budget expired: no verified test yet"
                deferred.add(mid)
    for m in budget_deferred:   # more bugs than the call budget: never attempted, said so
        res = _result(m, [], None, 0)
        res["deferred"], res["detail"] = True, "call budget used by the bugs nearest the change"
        results[m["id"]] = res
        deferred.add(m["id"])
        emit({"type": "result", "result": res})
    swarm_ms = int((time.perf_counter() - t_swarm) * 1000)
    swarm_calls = [c for c in calls if c["group"] == "swarm"]

    # ---- phase 2: breaking inputs for winners + equivalence for the rest ----
    t_explain = time.perf_counter()
    names = target.module_names()
    by_id = {m["id"]: m for m in targets + budget_deferred}

    def explain(res):
        m = by_id[res["id"]]
        if res["verified"]:
            lang = lang_of(target, m)
            if hasattr(lang, "breaking_candidates"):
                candidates = lang.breaking_candidates(res["test_code"], names)
            else:
                extracted = lang.breaking(res["test_code"], names)
                candidates = [extracted] if extracted else []
            for setup, call, display in candidates:   # first call that actually differs wins
                if _past(deadline):
                    break
                outcome = target.compare(setup, call, m)
                if outcome and outcome[0] != outcome[1]:
                    res["breaking"] = {"call": display, "original": outcome[0], "mutant": outcome[1]}
                    emit({"type": "breaking", "id": res["id"], "breaking": res["breaking"]})
                    break
        elif equivalence and not fast and not _past(deadline):
            res["equivalence"] = check_equivalence(
                target, m,
                lambda p, step, temperature=None, model=None: chat(p, step, temperature, None, "equivalence"))
            emit({"type": "equiv", "id": res["id"], **res["equivalence"]})
            emit({"type": "result", "result": res})
        return res

    if _past(deadline):
        explain_ms = 0
    else:
        with ThreadPoolExecutor(max_workers=1 if sequential else MAX_PARALLEL) as pool:
            list(pool.map(explain, list(results.values())))
        explain_ms = int((time.perf_counter() - t_explain) * 1000)

    ordered = [results[m["id"]] for m in targets + budget_deferred]
    extra_results = [regression_result] if regression_result is not None else []
    # dedupe: the regression pass and the swarm often write the same assertion, and two bugs on
    # one line often get the same test; count each test once (same code, or same inputs/outputs)
    dup = mark_duplicate_tests(ordered + extra_results)
    verified = [r for r in ordered + extra_results if r["verified"] and not r.get("duplicate")]
    try:
        stats.record_fix(len(verified))
    except OSError:
        pass

    # ---- phase 3: re-score every mutant with the new tests ----
    t_rescore = time.perf_counter()
    winners = [r["test_code"] for r in verified]
    rescore_skipped = bool(verified) and (
        _past(deadline) or (deadline is not None and rescore_estimate_s is not None
                            and (deadline - time.perf_counter()) < 0.8 * rescore_estimate_s))
    statuses = target.rescore(pool_mutants, verified) if verified and not rescore_skipped else None
    rescore_ms = int((time.perf_counter() - t_rescore) * 1000)
    total = len(pool_mutants)
    if statuses is not None:
        caught_after = statuses.count("caught")
        score_after = round(caught_after / total * 100) if total else 0
    else:
        caught_after, score_after = None, (None if rescore_skipped else score_before)
    likely_eq = sum(1 for r in ordered if (r["equivalence"] or {}).get("verdict") == "likely_equivalent")
    denominator = total - likely_eq
    if caught_after is None and score_before is not None:
        caught_after = round(score_before * total / 100)
    adjusted_after = round(caught_after / denominator * 100) if denominator > 0 and caught_after is not None else None
    caught_before = round(score_before * total / 100) if score_before is not None else None
    adjusted_before = round(caught_before / denominator * 100) if denominator > 0 and caught_before is not None else None

    sec_idx = [i for i, m in enumerate(pool_mutants) if m.get("security")]
    security = None
    if sec_idx:
        before_caught = sum(1 for i in sec_idx if pool_mutants[i].get("status") == "caught")
        after_caught = (sum(1 for i in sec_idx if statuses[i] == "caught") if statuses is not None
                        else before_caught + sum(1 for r in verified if r.get("security")))
        security = {"total": len(sec_idx), "caught_before": before_caught, "caught_after": after_caught,
                    "score_before": round(before_caught / len(sec_idx) * 100),
                    "score_after": round(after_caught / len(sec_idx) * 100)}
    sum_swarm_ms = sum(c["ms"] for c in swarm_calls)
    total_ms = int((time.perf_counter() - t_start) * 1000)
    return {
        "results": ordered + extra_results,
        "duplicates_removed": dup,
        "regression_pass": ({"verified": regression_result["verified"], "detail": regression_result["detail"],
                             "ms": regression_result["ms"]} if regression_result is not None else None),
        "new_tests_text": target.combine(winners),
        "score_before": score_before,
        "score_after": score_after,
        # unique verified tests (deduplicated) counted apart from the planted bugs they catch
        "unique_tests": len(set(winners)),
        "caught_before": caught_before,
        "caught_after": caught_after,
        "adjusted_score_before": adjusted_before,
        "adjusted_score_after": adjusted_after,
        "likely_equivalent": likely_eq,
        "total_mutants": total,
        "total_ms": total_ms,
        "swarm": {
            "agents": n_lanes,
            "bugs": len(targets),
            "attempts": len(swarm_calls),
            "verified_candidates": sum(1 for r in ordered for l in r["lanes"] if l["verified"]),
            "wall_ms": swarm_ms,
            "sum_call_ms": sum_swarm_ms,
            "speedup": round(sum_swarm_ms / swarm_ms, 1) if swarm_ms else None,
            "p50_ms": _percentile([c["ms"] for c in swarm_calls], 50),
            "p95_ms": _percentile([c["ms"] for c in swarm_calls], 95),
            "ultrafast_requested": ultrafast,
            "fallback_note": next((c["note"] for c in swarm_calls if c.get("note")), None),
        },
        "phases": {"swarm_ms": swarm_ms, "explain_ms": explain_ms, "rescore_ms": rescore_ms},
        "deferred": len(deferred),
        "rescore_skipped": rescore_skipped,
        "status": "incomplete" if (deferred or rescore_skipped) else "completed",
        "first_verified_ms": first_verified_ms,
        "ai_calls": calls,
        "security": security,
        # when no AI call succeeded, surface why (e.g. usage cap) instead of a silent 0
        "ai_error": None if swarm_calls else next(
            (l["detail"].removeprefix("AI call failed: ") for r in ordered for l in r["lanes"]
             if (l.get("detail") or "").startswith("AI call failed")), None),
    }


# --- snippet-mode entry points (used by app.py) ---------------------------------------------

def _snippet_target(code, tests, language="python"):
    if language in (None, "python"):
        return SnippetTarget(code, tests)
    if language == "rust":
        from blitz.rust_lang import RustSnippetTarget
        return RustSnippetTarget(code, tests)
    from blitz.js_targets import JsSnippetTarget
    return JsSnippetTarget(code, tests, language)


def _snippet_targets(code, mutant_dicts, all_mutants, language="python", security=False):
    if language in (None, "python"):
        ast_mutants, _ = generate_mutants(code)
    elif language == "rust":
        from blitz import rust_lang
        ast_mutants = rust_lang.generate_mutants(code)
    else:
        from blitz import js_runtime
        ast_mutants = js_runtime.generate_mutants(code, js_runtime.snippet_filename(language))
    if security:  # deterministic: same ids as the run that produced `mutant_dicts`
        from blitz.security import add_security_mutants
        ast_mutants = add_security_mutants(code, ast_mutants, language or "python")
    by_id = {m["id"]: m for m in ast_mutants}

    def resolve(d):
        mid = d.get("id")
        if isinstance(mid, int) and mid in by_id and not d.get("smart"):
            return {**by_id[mid], **{k: d[k] for k in ("smart", "why", "status") if k in d}}
        return d if d.get("code") else None

    targets = [t for t in (resolve(d) for d in mutant_dicts) if t]
    pool = [t for t in (resolve(d) for d in (all_mutants or [])) if t] or (
        ast_mutants + [t for t in targets if t.get("smart")])
    return targets, pool


def stream_race(code, tests, mutant_dicts, score_before=None, all_mutants=None, emit=None,
                swarm=DEFAULT_SWARM, language="python", security=False):
    """Race: the same fix job twice, at the same time.

    lane "blitz":    the swarm, all calls in parallel through Nexus Auto (the normal path)
    lane "baseline": one agent, one AI call at a time, sequential verification and re-score
    Every event is tagged with `race_lane`; the final "race_done" event has the measured times.
    """
    emit = emit or (lambda ev: None)
    lock = threading.Lock()
    out = {}

    def lane(name, kwargs):
        def lane_emit(ev):
            with lock:
                emit({**ev, "race_lane": name})   # `lane` is taken: the swarm agent index
        t0 = time.perf_counter()
        summary = stream_fix(code, tests, mutant_dicts, score_before, all_mutants, emit=lane_emit,
                             language=language, security=security, **kwargs)
        out[name] = {"ms": int((time.perf_counter() - t0) * 1000), "summary": summary}

    emit({"type": "race_start", "missed": len(mutant_dicts), "swarm": swarm})
    threads = [threading.Thread(target=lane, args=("blitz", {"swarm": swarm})),
               threading.Thread(target=lane, args=("baseline", {"swarm": 1, "sequential": True}))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    def brief(name):
        s = (out.get(name) or {}).get("summary") or {}
        res = s.get("results") or []
        return {"ms": (out.get(name) or {}).get("ms"), "verified": sum(1 for r in res if r.get("verified")),
                "total": len(res), "score_after": s.get("score_after"), "attempts": (s.get("swarm") or {}).get("attempts"),
                "ai_calls": len(s.get("ai_calls") or [])}
    fast, slow = brief("blitz"), brief("baseline")
    speedup = round(slow["ms"] / fast["ms"], 1) if fast["ms"] and slow["ms"] else None
    done = {"type": "race_done", "blitz": fast, "baseline": slow, "speedup": speedup}
    emit(done)
    return done


def stream_fix(code, tests, mutant_dicts, score_before=None, all_mutants=None, emit=None,
               swarm=1, ultrafast=False, equivalence=True, language="python", sequential=False,
               security=False):
    emit = emit or (lambda ev: None)
    emit({"type": "start", "missed": len(mutant_dicts), "score_before": score_before,
          "swarm": max(1, min(MAX_LANES, int(swarm or 1)))})
    try:
        targets, pool = _snippet_targets(code, mutant_dicts, all_mutants, language, security)
        if not targets:
            raise ValueError("None of the missed mutants match the current code.")
        target = _snippet_target(code, tests, language)
        if score_before is None:
            statuses = target.rescore(pool, [])
            score_before = round(statuses.count("caught") / len(statuses) * 100)
        summary = fix_flow(target, targets, pool, score_before,
                           swarm=swarm, ultrafast=ultrafast, emit=emit, equivalence=equivalence,
                           sequential=sequential)
    except Exception as exc:  # noqa: BLE001
        emit({"type": "error", "error": f"{type(exc).__name__}: {exc}"})
        return None
    emit({"type": "done", **summary})
    return summary


# --- job-based API (old JSON endpoints) -----------------------------------------------------

def start_fix_job(code, tests, mutants, score_before=None, all_mutants=None, swarm=1):
    mutant_dicts = [m if isinstance(m, dict) else {"id": m} for m in mutants]
    job_id = uuid.uuid4().hex[:12]
    job = {"id": job_id, "done": False, "error": None,
           "states": {str(m["id"]): "queued" for m in mutant_dicts if isinstance(m.get("id"), int)},
           "results": [], "ai_calls": [], "score_before": score_before, "score_after": None,
           "new_tests_text": None, "total_ms": None}
    with _lock:
        _jobs[job_id] = job

    def emit(ev):
        with _lock:
            if ev["type"] == "state":
                job["states"][str(ev["id"])] = ev["state"]
            elif ev["type"] == "result":
                r = ev["result"]
                job["states"][str(r["id"])] = "verified" if r["verified"] else "failed"
                job["results"] = [x for x in job["results"] if x["id"] != r["id"]] + [r]
            elif ev["type"] == "ai_call":
                job["ai_calls"].append(ev["call"])

    def run():
        try:
            summary = stream_fix(code, tests, mutant_dicts, score_before, all_mutants,
                                 emit=lambda ev: (emit(ev), ev["type"] == "error" and job.update(error=ev["error"])),
                                 swarm=swarm)
            if summary:
                with _lock:
                    job.update({k: v for k, v in summary.items() if k != "ai_calls"})
        finally:
            job["done"] = True

    threading.Thread(target=run, daemon=True).start()
    return job_id


def get_job(job_id):
    with _lock:
        return _jobs.get(job_id)
