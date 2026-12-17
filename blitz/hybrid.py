"""Hybrid fast path: a one-shot regression pass first, then the swarm concurrently.

The regression pass is one Nexus Auto call with the same inputs as the scoped PR check: the
changed source files (after the change), the existing tests for them (the PR's own new tests are
not in the existing tests of the base commit; nothing from a fix diff is shown) and the PR/commit
title. Its test is published only if it is verified the same way as a swarm test: it passes on
the original code and fails on at least one mutant of the changed lines.
"""

REGRESSION_PROMPT = """You are reviewing a change to a Python project. One commit changed this source file.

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


def regression_prompt(title, source, tests, module):
    return REGRESSION_PROMPT.format(title=title, source=source, tests=tests, module=module)


def extract_code(reply):
    """The code from the first fenced block (or the whole reply when there is no fence)."""
    import re
    m = re.search(r"```(?:python)?\s*\n([\s\S]*?)```", reply or "")
    return ((m.group(1) if m else (reply or "")).strip() + "\n")


def normalize_test(code):
    """Canonical form of a test's code for dedupe: AST dump without docstrings/comments/blank lines."""
    import ast
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return " ".join((code or "").split())
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            node.name = "f"          # same assertions under a different test name are the same test
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                node.body = node.body[1:] or [ast.Pass()]
    return ast.dump(tree, include_attributes=False)


def dedupe_by_code(items, key=lambda x: x, code=lambda x: x):
    """Keep the first item per distinct normalized test code."""
    seen, out = set(), []
    for it in items:
        k = normalize_test(code(key(it)))
        if k in seen:
            continue
        seen.add(k)
        out.append(it)
    return out


def run_regression_pass(project, emit, deadline, emit_call=None, chat=None):
    """One-shot regression pass on a project (runs first, in the background, while the swarm works).

    Inputs: the changed source file (after the change), the existing tests for it (no fix diff, no
    upstream regression test) and the PR/commit title. The test is published only when it is
    verified: it passes on the original code and fails on at least one mutant of the changed lines.
    Returns the result dict (or None when nothing usable came back)."""
    import os
    import subprocess
    import time

    from blitz import ai
    from blitz.runner import safe_env
    from blitz import fixer as _fixer

    targets = list(project.mutants)
    if not targets:
        return None
    first = targets[0]
    rel = first["file"]
    tests_text = "\n\n".join(
        f"# {t}\n" + (project.root / t).read_text(encoding="utf-8", errors="replace")
        for t in project.file_tests.get(rel, []) if str(t).endswith(".py") and (project.root / t).exists())[:6000]
    try:
        title = subprocess.run(["git", "-C", str(project.root), "log", "-1", "--format=%s"], capture_output=True,
                               text=True, timeout=10, env=safe_env()).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        title = ""
    title = os.environ.get("BLITZ_PR_TITLE") or title or "(no title)"
    prompt = regression_prompt(title, project.sources_text[rel], tests_text, rel.removesuffix(".py").replace("/", "."))
    started = time.perf_counter()
    res = {"id": "regression", "line": first["line"], "before": "", "after": "", "file": rel,
           "module": first.get("module"), "smart": False, "security": False, "kind": "regression", "impact": None,
           "verified": False, "test_code": None, "reason": None, "attempts": 0, "model_used": None, "ms": None,
           "detail": None, "lanes": [], "winner": None, "breaking": None, "equivalence": None}
    code = None
    for attempt in range(2):
        if deadline is not None and time.perf_counter() >= deadline - 2:
            res["detail"] = res["detail"] or "budget expired before the regression pass"
            res["deferred"] = True
            break
        try:
            extra = {}
            if deadline is not None:
                extra["timeout"] = max(5.0, min(60.0, deadline - time.perf_counter()))
            if chat is not None:
                reply, record = chat(prompt, step="regression pass", group="regression")
            else:
                reply, record = ai.chat(prompt, step="regression pass", group="regression", **extra)
            if emit_call:
                emit_call({"group": "regression", "note": None, **record})
            emit({"type": "ai_call", "call": {"group": "regression", "note": None, **record}})
        except Exception as exc:  # noqa: BLE001
            res["detail"] = f"AI call failed: {exc}"
            if attempt == 0 and (deadline is None or deadline - time.perf_counter() > 20):
                continue          # one retry while there is time
            break
        res["attempts"] += 1
        res["model_used"] = record.get("model")
        _reason, _ = _fixer.parse_reply(reply)
        code = extract_code(reply)
        res["test_code"] = code
        res["reason"] = _reason or "one-shot regression test for the changed behaviour"
        emit({"type": "lane", "id": "regression", "lane": "regression", "state": "verifying",
              "model": record.get("model"), "ms": None, "angle": "regression pass"})
        if "def test_" not in code:
            res["detail"] = "no test function in the regression reply"
        elif deadline is not None and time.perf_counter() >= deadline:
            res["detail"] = "budget expired before verification"
            res["deferred"] = True
        else:
            target = project.target()
            target.deadline = deadline
            try:
                ok, detail = target.verify_regression(code, targets)
            except Exception as exc:  # noqa: BLE001
                ok, detail = False, f"verification failed: {exc}"
            res["verified"] = bool(ok)
            res["detail"] = None if ok else (detail or "failed verification")
            res["winner"] = "regression" if ok else None
        if res["verified"] or attempt == 1 or (deadline is not None and deadline - time.perf_counter() <= 20):
            break                 # verified, or no time for a second attempt
        emit({"type": "lane", "id": "regression", "lane": "regression", "state": "failed",
              "model": record.get("model"), "ms": None, "angle": "regression pass (retrying)"})
    res["ms"] = int((time.perf_counter() - started) * 1000)
    res["lanes"] = [{"lane": "regression", "angle": "regression pass", "temperature": None, "model": res["model_used"],
                     "note": None, "ms": res["ms"], "verified": res["verified"], "detail": res["detail"],
                     "metrics": None, "test_code": code}]
    emit({"type": "lane", "id": "regression", "lane": "regression", "state": "verified" if res["verified"] else "failed",
          "model": res["model_used"], "ms": res["ms"], "angle": "regression pass"})
    if res["verified"]:
        emit({"type": "result", "result": res})
    return res
