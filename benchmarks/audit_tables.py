"""Per-case tables from benchmarks/audit_catches.json (strict audit, no model calls).

Strict = assertion failure on buggy + pass (>= 1 test run) on fixed.
Strict + bug_crash also counts tests where the code under test raised / panicked on buggy and the
same test passes on fixed. broken_test (missing symbol / import / attribute, compile error, or an
error raised in the test's own code) never counts.

Usage: .venv/bin/python benchmarks/audit_tables.py  -> prints markdown, writes benchmarks/audit_tables.md
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
A = json.loads((ROOT / "benchmarks" / "audit_catches.json").read_text())


def cell(arms, arm):
    a = arms.get(arm) or {}
    s, b = a.get("strict", 0), a.get("bug_crash", 0)
    return s, s + b, a.get("broken_test", 0)


def table(source, language, case_ids, arm_list, extra=None):
    per = {c["case"]: c["arms"] for c in A["per_case"] if c["source"] == source and c["language"] == language}
    head = "| Case | " + " | ".join(f"{n}: strict · +bug_crash" for _, n in arm_list) + " |"
    lines = [head, "|" + "---|" * (len(arm_list) + 1)]
    tot = {a: [0, 0, 0, 0] for a, _ in arm_list}   # cases strict, cases strict+crash, tests strict, tests strict+crash
    for cid in case_ids:
        arms = per.get(cid, {})
        cells = []
        for a, _ in arm_list:
            s, sc, br = cell(arms, a)
            tot[a][0] += s > 0
            tot[a][1] += sc > 0
            tot[a][2] += s
            tot[a][3] += sc
            txt = f"{'✅' if s else '—'} {s} · {'✅' if sc else '—'} {sc}" + (f" (broken {br})" if br else "")
            if extra and (cid, a) in extra:
                txt += f" · {extra[(cid, a)]}"
            cells.append(txt)
        lines.append(f"| `{cid}` | " + " | ".join(cells) + " |")
    n = len(case_ids)
    lines.append("| **Unique bugs caught (strict · strict+bug_crash)** | " + " | ".join(
        f"**{tot[a][0]}/{n}** · {tot[a][1]}/{n}" for a, _ in arm_list) + " |")
    lines.append("| Generated tests that catch (strict · strict+bug_crash) | " + " | ".join(
        f"{tot[a][2]} · {tot[a][3]}" for a, _ in arm_list) + " |")
    return "\n".join(lines), tot


def main():
    reg = json.loads((ROOT / "benchmarks" / "regressions_results.json").read_text())
    py_ids = [c["id"] for c in reg["cases"]]
    sm = json.loads((ROOT / "benchmarks" / "smoke3_results.json").read_text())
    ts_ids = [c["id"] for c in sm["cases"] if c["language"] == "typescript"]
    cap = json.loads((ROOT / "benchmarks" / "rust_capped_matched_rerun.json").read_text())
    rs_ids = [c["id"] for c in cap["cases"]]
    extra = {}
    for c in cap["cases"]:
        for arm, a in c["arms"].items():
            extra[(c["id"], arm)] = (f"{a.get('elapsed_s')} s, {a.get('calls', 0)}/{a.get('call_allowance', 0)} calls, "
                                     f"{(a.get('tokens') or {}).get('total', 0):,} tok"
                                     + (", incomplete" if a.get("incomplete") else ""))
    out = ["## Audited results (strict)", ""]
    t, _ = table("regressions_results.json", "python", py_ids, [("oneshot", "One-shot"), ("blitz", "Blitz")])
    out += ["### Python — 10 historical regressions", "", t, ""]
    t, _ = table("smoke3_results.json", "typescript", ts_ids,
                 [("oneshot", "One-shot"), ("oneshot_matched", "Matched"), ("blitz", "Blitz")])
    out += ["### TypeScript — 4 cases (matched = min(6, Blitz calls) one-shot calls, first run)", "", t, ""]
    t, _ = table("rust_capped_matched_rerun.json", "rust", rs_ids,
                 [("oneshot", "One-shot (1 call)"), ("oneshot_matched", "Matched (6 calls)"), ("blitz", "Blitz (6 calls)")],
                 extra)
    out += ["### Rust (beta) — 3 cases, hard 180 s cap per arm, equal 6-call allowance for Blitz and matched", "", t, ""]
    md = "\n".join(out) + "\n"
    (ROOT / "benchmarks" / "audit_tables.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
