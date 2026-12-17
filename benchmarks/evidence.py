"""Per-case evidence table for the 10 historical regression cases, built only from saved files.

Reads benchmarks/regressions.json (frozen cases: pinned commits) and
benchmarks/regressions_results.json (raw per-case results) and writes
benchmarks/regressions_evidence.md: for every bug, whether existing tests, one-shot Nexus Auto
and Blitz caught it, the measured timings, the saved tests that can be replayed with
benchmarks/replay_case.py, and any missing, failed or incomplete outcome.

Usage: .venv/bin/python benchmarks/evidence.py
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "benchmarks" / "regressions.json"
RESULTS = ROOT / "benchmarks" / "regressions_results.json"
OUT = ROOT / "benchmarks" / "regressions_evidence.md"


def mark(catch, error=None):
    if error and error != "time cap":
        return f"error ({error.split(':')[0]})"
    return "caught" if catch else "missed"


def main():
    spec = json.loads(CASES.read_text())
    data = json.loads(RESULTS.read_text())
    by_id = {c["id"]: c for c in data["cases"]}
    lines = [
        "# Historical regression evidence — per case",
        "",
        "Generated from the frozen case list (`benchmarks/regressions.json`) and the saved raw results "
        "(`benchmarks/regressions_results.json`) by `benchmarks/evidence.py`. Nothing here is re-run or edited by hand.",
        "",
        "A catch = the generated test fails with an assertion on the buggy commit and passes on the fixed "
        "commit. Unique bugs caught = cases with at least one catching test; distinct tests are counted "
        "separately. Blitz's 26 catching tests across the 10 cases are distinct verified tests (deduplicated "
        "by body within a case); one-shot produces one test per case.",
        "",
        "## Summary",
        "",
        "| Arm | Unique bugs caught | Distinct catching tests | End-to-end p50 | Errors |",
        "|---|---|---|---|---|",
    ]
    for arm, name in (("existing", "Existing tests (no AI)"), ("oneshot", "One-shot Nexus Auto (1 call)"),
                      ("blitz", "Blitz (hybrid fast path)")):
        s = next(r for r in data["summary"] if r["method"] == arm)
        lines.append(f"| {name} | {s['cases_with_catch']}/{s['cases']} | {s['verified_catches']} | "
                     f"{s['e2e_p50_s']} s | {s['errors']} |")
    lines += [
        "",
        "## Per case",
        "",
        "| Case | Repo | Buggy commit | Fixed commit | Existing tests | One-shot | Blitz | Blitz tests caught / verified | Blitz run / first catch / e2e | Outcomes & saved tests to replay |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    missing = []
    for case in spec["cases"]:
        r = by_id.get(case["id"])
        if r is None:
            missing.append(case["id"])
            lines.append(f"| `{case['id']}` | {case['repo']} | `{case['buggy'][:10]}` | `{case['fixed'][:10]}` | "
                         "missing | missing | missing | — | — | no saved result |")
            continue
        m = r["methods"]
        e, o, b = m.get("existing", {}), m.get("oneshot", {}), m.get("blitz", {})
        vt = b.get("verified_tests", [])
        catching = [str(t["id"]) for t in vt if t.get("catch")]
        non = [str(t["id"]) for t in vt if not t.get("catch")]
        replay = ", ".join(f"`{t}`" for t in catching) or "none"
        extra = []
        if o.get("catch") is False:
            extra.append("one-shot missed" + (f" ({o['error']})" if o.get("error") else ""))
        if b.get("status") == "incomplete":
            extra.append("Blitz incomplete (budget)")
        if b.get("error"):
            extra.append(f"Blitz error: {str(b['error'])[:60]}")
        if b.get("regression_pass"):
            rp = b["regression_pass"]
            extra.append(f"regression pass {'verified' if rp.get('verified') else 'not verified'}")
        outcome = "; ".join(extra) or "complete"
        timing = (f"{b.get('run_s', '—')} / {b.get('first_catch_s', '—')} / {b.get('e2e_s', '—')} s"
                  if b.get("run_s") is not None else "—")
        lines.append(
            f"| `{case['id']}` | {case['repo']} | `{case['buggy'][:10]}` | `{case['fixed'][:10]}` | "
            f"{mark(e.get('catch'), e.get('error'))} ({e.get('e2e_s', '—')} s) | "
            f"{mark(o.get('catch'), o.get('error'))} ({o.get('e2e_s', '—')} s) | "
            f"{mark(b.get('catch'), b.get('error'))} | {b.get('catches', 0)} / {b.get('tests', 0)} | {timing} | "
            f"{outcome}. Replay (Blitz catching tests): {replay}"
            + (f"; not catching: {', '.join(non)}" if non else "") + " |")
    lines += [
        "",
        "Notes:",
        "- **Replay ids** are the saved test ids accepted by `benchmarks/replay_case.py --case <id> --test-id <t>`.",
        "- **Blitz run / first catch / e2e**: the Blitz PR check run time, the time until the first catching "
        "test was published, and the end-to-end benchmark time (run + checking every generated test on the "
        "buggy and fixed commits).",
        "- **Not catching** tests are verified tests that pass on both the buggy and fixed commit (recorded "
        "pytest output `1 passed` on both); they are not counted as catches.",
        f"- Cases with no saved result: {', '.join(missing) if missing else 'none'}.",
        "",
    ]
    OUT.write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
