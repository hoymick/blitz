"""Precomputed, deterministic mutation results for the live demo's bundled Python examples.

live.html runs the mutation check in the visitor's browser (Pyodide + pytest, ~15 MB download
before anything can run). For a bundled example the result is deterministic — the same code +
tests always produce the same mutants and the same caught/missed verdicts — so the page ships
the verdicts with it and shows them instantly, while the AI test-writing swarm starts at once and
every AI-written test is still verified live in the browser.

This script generates site/live-data/<example>.json with Blitz's own engine (the same
blitz_live.mutants / run_tests the browser worker uses), replicating the live mode's rules
(security mutants per the example's toggle, capped at 40 like MAX_MUTANTS in live.js).

  .venv/bin/python scripts/build_live_data.py     (run by scripts/build_site.py)
"""

import json
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_MUTANTS = 40   # must match live.js

sys.path.insert(0, str(ROOT / "site_src" / "py"))
sys.path.insert(0, str(ROOT))

import blitz_live  # noqa: E402
from blitz.examples import get_examples  # noqa: E402

blitz_live.WORK = tempfile.mkdtemp(prefix="blitz-live-data-")   # /work is Pyodide's virtual FS


def build_example(ex):
    security = bool(ex.get("security"))
    mutants = blitz_live.mutants(ex["code"], security)
    if len(mutants) > MAX_MUTANTS:   # same cap and priority as live.js runFlow
        keep = [m for m in mutants if m.get("security")]
        mutants = sorted(keep + [m for m in mutants if not m.get("security")][:MAX_MUTANTS - len(keep)],
                         key=lambda m: m["id"])
    t0 = time.monotonic()
    judged = []
    for m in mutants:
        status, _ = blitz_live.run_tests(m["code"], ex["tests"])
        judged.append({**m, "status": {"fail": "caught", "pass": "missed"}.get(status, "timeout")})
    run_ms = round((time.monotonic() - t0) * 1000)
    caught = sum(1 for m in judged if m["status"] == "caught")
    data = {
        "example": ex["id"], "language": "python", "security": security,
        "built_at": datetime.now(timezone.utc).isoformat(),
        "mutants": judged, "total": len(judged), "caught": caught,
        "missed": sum(1 for m in judged if m["status"] == "missed"),
        "timeouts": sum(1 for m in judged if m["status"] == "timeout"),
        "score": round(caught / len(judged) * 100) if judged else 0,
        "run_ms": run_ms,
    }
    return data


def build_typescript_example(ex):
    """The TypeScript example: Blitz's rule-based mutants (the committed js helper), each judged by
    REAL Vitest here at build time. live.html shows these verdicts at once and then re-judges every
    mutant in the visitor's browser (the TypeScript compiler + a Vitest shim, like realbug-ts), and
    says whether the two agree."""
    from blitz import js_runtime
    filename = js_runtime.snippet_filename("typescript")
    mutants = js_runtime.generate_mutants(ex["code"], filename)[:MAX_MUTANTS]
    status0, _ = js_runtime.run_snippet_tests(ex["code"], ex["tests"], "typescript")
    if status0 != "pass":
        raise SystemExit(f"live-data: {ex['id']}: the example's tests don't pass on the original ({status0})")
    t0 = time.monotonic()
    judged = []
    for m in mutants:
        status, _ = js_runtime.run_snippet_tests(m["code"], ex["tests"], "typescript")
        judged.append({**m, "status": {"fail": "caught", "pass": "missed"}.get(status, "timeout")})
    caught = sum(1 for m in judged if m["status"] == "caught")
    return {
        "example": ex["id"], "language": "typescript", "security": False, "judged_by": "vitest (build time)",
        "module_file": filename, "built_at": datetime.now(timezone.utc).isoformat(),
        "mutants": judged, "total": len(judged), "caught": caught,
        "missed": sum(1 for m in judged if m["status"] == "missed"),
        "timeouts": sum(1 for m in judged if m["status"] == "timeout"),
        "score": round(caught / len(judged) * 100) if judged else 0,
        "run_ms": round((time.monotonic() - t0) * 1000),
    }


def main():
    out_dir = ROOT / "site" / "live-data"
    out_dir.mkdir(parents=True, exist_ok=True)
    for ex in get_examples():
        if ex.get("language") == "typescript":
            data = build_typescript_example(ex)
            (out_dir / f"{ex['id']}.json").write_text(json.dumps(data, indent=1))
            print(f"live-data: {ex['id']} (TypeScript, real Vitest): {data['total']} mutants, {data['caught']} caught "
                  f"({data['score']}%)")
            continue
        if ex.get("language") not in (None, "python"):
            continue   # Rust: the recorded cargo run (replays/<id>.json) is shown, labelled recorded
        data = build_example(ex)
        (out_dir / f"{ex['id']}.json").write_text(json.dumps(data, indent=1))
        print(f"live-data: {ex['id']}: {data['total']} mutants, {data['caught']} caught "
              f"({data['score']}%), judged in {data['run_ms'] / 1000:.1f}s")


if __name__ == "__main__":
    main()
