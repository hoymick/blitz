"""Blitz tools for coding agents: plain synchronous functions.

`server.py` exposes them over MCP; keeping the logic here makes it testable
without a protocol round-trip. Outputs are compact dicts sized for an agent's
context: no lane-by-lane detail, no full pytest logs.

User code always runs through Blitz's project mode, so every subprocess gets
`runner.safe_env()` (no FIREWORKS_API_KEY, GITHUB_TOKEN, ...).
"""

import threading
import time
from pathlib import Path

from blitz import ai
from blitz.project import ProjectError, fix_project, run_project

DEFAULT_BUDGET_SECONDS = 600       # per tool call: agents shouldn't block for half an hour
SESSION_TTL_SECONDS = 3600
MAX_MISSED_LISTED = 30

_sessions = {}                     # resolved path -> {"project", "out", "at"}
_lock = threading.Lock()


class ToolError(RuntimeError):
    """A user-facing error (bad path, failing baseline, ...)."""


def _resolve(path):
    p = Path(path or ".").expanduser().resolve()
    if not p.is_dir():
        raise ToolError(f"Not a directory: {p}")
    return p


def _drop_session(key):
    old = _sessions.pop(key, None)
    if old:
        old["project"].cleanup()


def _expire():
    now = time.time()
    for key in [k for k, s in _sessions.items() if now - s["at"] > SESSION_TTL_SECONDS]:
        _drop_session(key)


def _models(calls):
    return sorted({c.get("model") for c in calls or [] if c.get("model")})


def _mutant_line(m):
    return {"id": m["id"], "file": m.get("file"), "line": m["line"],
            "change": f"{m['before'].strip()}  →  {m['after'].strip()}",
            **({"why": m["why"]} if m.get("why") else {}),
            **({"smart": True} if m.get("smart") else {})}


def _run(path, *, diff_ref, smart, max_files, max_mutants, fix, swarm, budget_seconds, emit, keep):
    root = _resolve(path)
    try:
        return root, run_project(
            root, diff_ref=diff_ref, smart=smart and ai.is_enabled(), max_files=max_files,
            max_mutants_per_file=max_mutants, fix=fix, swarm=swarm,
            budget_seconds=budget_seconds, emit=emit, keep=keep)
    except ProjectError as exc:
        raise ToolError(str(exc)) from exc


def check(path=".", diff_ref=None, smart=True, max_files=5, max_mutants=25,
          budget_seconds=DEFAULT_BUDGET_SECONDS, emit=None):
    """Mutation-test the project; list the bugs its tests miss."""
    root, out = _run(path, diff_ref=diff_ref, smart=smart, max_files=max_files, max_mutants=max_mutants,
                     fix=False, swarm=1, budget_seconds=budget_seconds, emit=emit, keep=True)
    with _lock:
        _expire()
        _drop_session(str(root))
        _sessions[str(root)] = {"project": out.pop("_project"), "out": out, "at": time.time()}
    run = out["run"]
    missed = [m for m in out["mutants"] if m["status"] == "missed"]
    return {
        "score": run["score"],
        "caught": run["caught"], "missed": run["missed"], "timeouts": run["timeouts"],
        "total_mutants": run["total"],
        "files": sorted({m["file"] for m in out["mutants"]}),
        "diff_ref": diff_ref,
        "missed_mutants": [_mutant_line(m) for m in missed[:MAX_MISSED_LISTED]],
        "more_missed": max(0, len(missed) - MAX_MISSED_LISTED),
        "wall_clock_s": round(out["total_ms"] / 1000, 1),
        "models": _models(out["calls"]),
        "next": ("Call blitz_explain(mutant_id) for a breaking input, or blitz_fix to get verified tests."
                 if missed else "No missed mutants: the tests catch every planted bug."),
    }


def _fix_results(fix):
    results = []
    for r in fix["results"]:
        item = {"id": r["id"], "file": r.get("file"), "line": r["line"],
                "change": f"{r['before'].strip()}  →  {r['after'].strip()}", "verified": r["verified"]}
        if r.get("breaking"):
            b = r["breaking"]
            item["breaking_input"] = f"{b['call']} → original {b['original']}, bug {b['mutant']}"
        eq = r.get("equivalence")
        if eq and not r["verified"]:
            item["equivalence"] = eq.get("verdict")
        results.append(item)
    return results


def fix(path=".", diff_ref=None, swarm=3, write=False, smart=True, max_files=5, max_mutants=25,
        budget_seconds=DEFAULT_BUDGET_SECONDS, emit=None):
    """Write verified tests for every missed mutant; optionally write them into the project."""
    if not ai.is_enabled():
        raise ToolError(ai.MISSING_KEY_MESSAGE)
    root, out = _run(path, diff_ref=diff_ref, smart=smart, max_files=max_files, max_mutants=max_mutants,
                     fix=True, swarm=max(1, min(8, int(swarm))), budget_seconds=budget_seconds,
                     emit=emit, keep=True)
    project = out.pop("_project")
    try:
        run, fx = out["run"], out["fix"]
        base = {"score_before": run["score"], "total_mutants": run["total"],
                "wall_clock_s": round(out["total_ms"] / 1000, 1), "models": _models(out["calls"])}
        if not fx:
            return {**base, "score_after": run["score"], "tests": [], "written": [],
                    "message": "No missed mutants: nothing to fix."}
        files = fx.get("new_test_files") or {}
        written = project.write_tests(fx["results"]) if write and files else []
        return {
            **base,
            "score_after": fx["score_after"],
            "adjusted_score_after": fx.get("adjusted_score_after"),
            "likely_equivalent": fx.get("likely_equivalent", 0),
            "verified_tests": sum(1 for r in fx["results"] if r["verified"]),
            "results": _fix_results(fx),
            "test_files": [{"path": rel, "code": text} for rel, text in files.items()],
            "written": written,
            **({"ai_error": fx["ai_error"]} if fx.get("ai_error") else {}),
            "message": (f"Wrote {len(written)} file(s); run your test suite to confirm." if written else
                        "Tests not written (write=false). Add them to the paths shown, or call again with write=true."),
        }
    finally:
        project.cleanup()


def explain(mutant_id, path=None, emit=None):
    """Breaking input + why the tests miss one mutant from the last blitz_check."""
    with _lock:
        _expire()
        if path is not None:
            session = _sessions.get(str(_resolve(path)))
        else:
            session = max(_sessions.values(), key=lambda s: s["at"], default=None)
    if not session:
        raise ToolError("No recent blitz_check for this project: call blitz_check first.")
    project = session["project"]
    m = next((m for m in project.judged if m["id"] == mutant_id), None)
    if m is None:
        raise ToolError(f"Unknown mutant id {mutant_id}. Ids come from blitz_check's missed_mutants.")
    base = {**_mutant_line(m), "status": m["status"]}
    if m["status"] != "missed":
        return {**base, "explanation": f"This mutant is {m['status']}: nothing to explain."}
    if not ai.is_enabled():
        raise ToolError(ai.MISSING_KEY_MESSAGE)
    fx = fix_project(project, swarm=2, emit=emit, mutant_ids={mutant_id})
    r = fx["results"][0]
    out = {**base, "why_tests_miss_it": r.get("reason")}
    if r.get("breaking"):
        b = r["breaking"]
        out["breaking_input"] = {"call": b["call"], "original": b["original"], "bug": b["mutant"]}
    if r["verified"]:
        out["verified_test"] = r["test_code"]
    eq = r.get("equivalence")
    if eq:
        out["equivalence"] = {k: eq.get(k) for k in ("verdict", "why", "call", "original", "mutant")}
    if fx.get("ai_error"):
        out["ai_error"] = fx["ai_error"]
    return out
