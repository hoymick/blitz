"""The same fix job three ways, to show what Nexus Auto and the swarm actually buy.

  (a) Nexus Auto, swarm 3, parallel          model="auto"
  (b) Nexus Auto, one agent, one at a time   model="auto", swarm=1, sequential (calls + verification)
  (c) another route this key can call: model="firerouter", swarm 3, parallel

This key's Nexus plan only serves the routers (auto / nexus / firerouter); fixed model ids
return 403, and Claude / GPT need your own provider credentials. So (c) is the `firerouter`
route, the only other route available.

Jobs (each mutation run happens ONCE, then the three modes fix the same missed mutants):
  - Password checker (an example written for Blitz), AST + smart mutants
  - the hero run (docs/hero-run.md): jeffmaine/fastapi-book-project@4edf4c3 + the agent's change,
    `--security`, only the changed lines, Docker sandbox (needs Docker)

Usage: .venv/bin/python benchmarks/nexus_compare.py   -> docs/nexus-compare.json, prints a table
"""

import json
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from blitz import ai, fixer, sandbox  # noqa: E402
from blitz.examples import get_examples  # noqa: E402
from blitz.project import fix_project, run_project  # noqa: E402
from blitz.web import run_mutation  # noqa: E402

MODES = [
    ("a", "Nexus Auto · swarm 3 · parallel", {"model": "auto", "swarm": 3, "sequential": False}),
    ("b", "Nexus Auto · 1 agent · one at a time", {"model": "auto", "swarm": 1, "sequential": True}),
    ("c", "firerouter · swarm 3 · parallel", {"model": "firerouter", "swarm": 3, "sequential": False}),
]


def pct(values, p):
    if not values:
        return None
    s = sorted(values)
    k = (len(s) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return int(s[lo] + (s[hi] - s[lo]) * (k - lo))


def measure(fix_fn):
    """Run one fix job; return the metrics. `fix_fn(emit)` returns the fix summary."""
    t0 = time.perf_counter()
    first = {}

    def emit(ev):
        if ev.get("type") == "result" and ev["result"].get("verified") and "t" not in first:
            first["t"] = time.perf_counter() - t0
    summary = fix_fn(emit)
    total = time.perf_counter() - t0
    if summary is None:          # nothing was missed: nothing to fix in this run
        return {"nothing_to_fix": True, "total_s": round(total, 1)}
    calls = [c for c in summary.get("ai_calls", []) if c.get("group") == "swarm"]
    ms = [c["ms"] for c in calls]
    results = summary.get("results", [])
    return {
        "first_verified_s": round(first["t"], 1) if "t" in first else None,
        "total_s": round(total, 1),
        "verified": sum(1 for r in results if r.get("verified")),
        "bugs": len(results),
        "attempts": len(calls),
        "p50_ms": pct(ms, 50), "p95_ms": pct(ms, 95),
        "summed_call_s": round(sum(ms) / 1000, 1),
        "score_before": summary.get("score_before"), "score_after": summary.get("score_after"),
        "models": dict(Counter(c.get("model") for c in calls)),
        "ai_error": summary.get("ai_error"),
    }


def with_route(model, fn):
    old = ai.MODEL
    ai.MODEL = model          # every call in this mode asks for this route
    try:
        return fn()
    finally:
        ai.MODEL = old


def job_password():
    ex = next(e for e in get_examples() if e["id"] == "password")
    sandbox.configure("off")
    run = run_mutation(ex["code"], ex["tests"], smart=True)
    missed = [{"id": m["id"]} for m in run["mutants"] if m["status"] == "missed"]
    out = {"job": "Password checker (example written for Blitz)", "mutants": run["total"],
           "missed": len(missed), "modes": {}}
    for key, label, cfg in MODES:
        def fix(emit, cfg=cfg):
            return fixer.stream_fix(ex["code"], ex["tests"], missed, run["score"], all_mutants=run["mutants"],
                                    emit=emit, swarm=cfg["swarm"], sequential=cfg["sequential"])
        out["modes"][key] = {"label": label, **with_route(cfg["model"], lambda: measure(fix))}
        print(key, out["modes"][key], flush=True)
    return out


def job_hero():
    sandbox.configure("docker")
    work = Path(tempfile.mkdtemp(prefix="blitz-hero-")) / "repo"
    git = lambda *a: subprocess.run(["git", "-C", str(work), *a], check=True, capture_output=True)  # noqa: E731
    subprocess.run(["git", "clone", "-q", "https://github.com/jeffmaine/fastapi-book-project", str(work)], check=True)
    git("checkout", "-q", "4edf4c3d3cbb9701a1c8ceb1560d740a4563df6c")
    git("-c", "user.name=b", "-c", "user.email=b@b", "commit", "-q", "--allow-empty", "-m", "base")
    git("apply", str(ROOT / "docs" / "hero-run" / "agent-change.diff"))
    git("-c", "user.name=b", "-c", "user.email=b@b", "commit", "-qam", "agent change")
    out_run = run_project(work, diff_ref="HEAD~1", smart=True, security=True, keep=True)
    project = out_run.pop("_project")
    try:
        r = out_run["run"]
        out = {"job": "Hero run: fastapi-book-project + Claude Code's change (--security, sandbox)",
               "mutants": r["total"], "missed": r["missed"], "modes": {}}
        for key, label, cfg in MODES:
            def fix(emit, cfg=cfg):
                return fix_project(project, swarm=cfg["swarm"], emit=emit) if not cfg["sequential"] else \
                    _sequential_project_fix(project, emit)
            out["modes"][key] = {"label": label, **with_route(cfg["model"], lambda: measure(fix))}
            print(key, out["modes"][key], flush=True)
        return out
    finally:
        project.cleanup()


def _sequential_project_fix(project, emit):
    missed = [m for m in project.judged if m["status"] == "missed"]
    counted = [m for m in project.judged if m["status"] != "skipped"]
    before = round(sum(1 for m in counted if m["status"] == "caught") / len(counted) * 100)
    return fixer.fix_flow(project.target(), missed, counted, before, swarm=1, emit=emit, sequential=True)


def main():
    if not ai.is_enabled():
        sys.exit("needs FIREWORKS_API_KEY")
    jobs = [job_password()]
    if sandbox.docker_available():
        jobs.append(job_hero())
    else:
        print("Docker not running: skipping the hero job")
    path = ROOT / "docs" / "nexus-compare.json"
    path.write_text(json.dumps({"measured": time.strftime("%Y-%m-%d"), "jobs": jobs}, indent=1))
    print(f"wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
