"""Tables for the after-change reruns (held-out 9 + Python 10), from the saved results and the
strict audit (benchmarks/audit_after.json). No model calls.

  .venv/bin/python benchmarks/after_tables.py   -> prints markdown, writes benchmarks/after_tables.md

Strict catch = assertion failure on buggy + pass (>= 1 test run) on fixed (audited, replayed).
An arm whose AI calls were refused by the Fireworks usage cap is INVALID (not a miss) and is
excluded from that arm's denominator; it is listed so the gap is visible.

Cost is an ESTIMATE from published per-token rates: GLM 5.3 $1.40 / $4.40 per M input / output;
DeepSeek V4.1 Flash Ultra-fast $0.30 / $1.20. The model that answered most calls,
`deepseek-v4p1-flash-1214-ultrafast`, has no listed rate, so it is priced at the V4.1 Flash
Ultra-fast rate (stated assumption). Where an arm's split by model is unknown and it used more
than one model, its cost is shown as a range (all-DeepSeek ... all-GLM rate).
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
B = ROOT / "benchmarks"
AUDIT = json.loads((B / "audit_after.json").read_text())
AUDIT["rows"] += json.loads((B / "audit_after_smoke7.json").read_text())["rows"]
AUDIT["rows"] += json.loads((B / "audit_after_py10_merged.json").read_text())["rows"]   # boltons rerun merged in
BEFORE = json.loads((B / "audit_catches.json").read_text())          # the Dec 18 strict audit of the earlier runs
RATES = {"glm": (1.40, 4.40), "deepseek": (0.30, 1.20)}
ARMS = [("existing", "Existing"), ("oneshot", "One-shot (1 call)"), ("oneshot_matched", "Equal-call (6)"),
        ("oneshot_token_matched", "Token-matched"), ("blitz", "Blitz (6)")]


def _rate(model):
    return RATES["glm"] if "glm" in (model or "") else RATES["deepseek"]


def cost(a):
    """(low, high) USD estimate for one arm."""
    by = a.get("tokens_by_model")
    if by:
        c = sum(v["prompt"] / 1e6 * _rate(m)[0] + v["completion"] / 1e6 * _rate(m)[1] for m, v in by.items())
        return c, c
    t = a.get("tokens") or {}
    p, q = t.get("prompt") or 0, t.get("completion") or 0
    models = a.get("models") or []
    if not models:
        return 0.0, 0.0
    lo = min(p / 1e6 * _rate(m)[0] + q / 1e6 * _rate(m)[1] for m in models)
    hi = max(p / 1e6 * _rate(m)[0] + q / 1e6 * _rate(m)[1] for m in models)
    return lo, hi


def invalid(a):
    e = str(a.get("error") or "")
    return "usage cap" in e or "AIQuota" in e


def strict(source, case, arm, audit=None):
    rows = [r for r in (audit or AUDIT)["rows"] if r["source"] == source and r["case"] == case and r["arm"] == arm]
    return sum(r["audited"] == "catch" for r in rows), sum(r["audited"] == "bug_crash" for r in rows)


def table(results_file, title, invalid_cases=()):
    d = json.loads((B / results_file).read_text())
    out = [f"### {title}", "",
           "| Case | " + " | ".join(n for _, n in ARMS) + " |", "|" + "---|" * (len(ARMS) + 1)]
    tot = {a: {"cases": 0, "valid": 0, "tests": 0, "crash_cases": 0, "calls": 0, "tok": 0, "lo": 0.0, "hi": 0.0,
               "time": 0.0} for a, _ in ARMS}
    for c in d["cases"]:
        cells = []
        for arm, _ in ARMS:
            a = c["arms"].get(arm, {})
            if not a:
                cells.append("not run")
                continue
            bad = invalid(a) or (c["id"] in invalid_cases and arm != "existing")
            if arm == "existing":
                s, bc = 0, 0
            else:
                s, bc = strict(results_file, c["id"], arm)
            lo, hi = cost(a)
            t = (a.get("tokens") or {}).get("total") or 0
            if bad:
                cells.append("INVALID (AI cap)")
                continue
            T = tot[arm]
            T["valid"] += 1
            T["cases"] += s > 0
            T["crash_cases"] += (s + bc) > 0
            T["tests"] += s
            T["calls"] += a.get("calls") or 0
            T["tok"] += t
            T["lo"] += lo
            T["hi"] += hi
            T["time"] += a.get("elapsed_s") or 0
            mark = "✅" if s else ("💥" if bc else "—")
            extra = f" +{bc} crash" if bc else ""
            budget = f", budget {a['token_budget']:,.0f}" if arm == "oneshot_token_matched" else ""
            err = " · error: API timeout" if "Timeout" in str(a.get("error") or "") else ""
            if arm == "existing":
                cells.append(f"{mark} · {a.get('elapsed_s')} s")
            else:
                cells.append(f"{mark} {s}{extra} · {a.get('calls') or 0} calls · {t:,} tok{budget} · "
                             f"{a.get('elapsed_s')} s{err}")
        out.append(f"| `{c['id']}` | " + " | ".join(cells) + " |")
    out.append("| **Bugs caught (strict) / valid cases** | " + " | ".join(
        (f"**{tot[a]['cases']}/{tot[a]['valid']}**" if tot[a]["valid"] else "not run") for a, _ in ARMS) + " |")
    out.append("| Strict + bug_crash | " + " | ".join(
        (f"{tot[a]['crash_cases']}/{tot[a]['valid']}" if tot[a]["valid"] else "—") for a, _ in ARMS) + " |")
    out.append("| Generated tests that catch (strict) | " + " | ".join(str(tot[a]["tests"]) for a, _ in ARMS) + " |")
    out.append("| Calls · tokens | " + " | ".join(f"{tot[a]['calls']} · {tot[a]['tok']:,}" for a, _ in ARMS) + " |")

    def money(a):
        lo, hi = tot[a]["lo"], tot[a]["hi"]
        return f"${lo:.3f}" if abs(hi - lo) < 0.0005 else f"${lo:.3f}–{hi:.3f}"
    out.append("| Est. cost (all valid cases) | " + " | ".join(money(a) for a, _ in ARMS) + " |")
    out.append("| Wall time, summed | " + " | ".join(f"{tot[a]['time']:.0f} s" for a, _ in ARMS) + " |")
    return "\n".join(out), tot


def miss_reasons(results_file, title, invalid_cases=()):
    d = json.loads((B / results_file).read_text())
    out = [f"### Why Blitz missed — {title}", "",
           "| Case | Mutants on the changed lines (missed) | Verified tests | Calls | Reason |", "|---|---|---|---|---|"]
    for c in d["cases"]:
        a = c["arms"]["blitz"]
        s, _ = strict(results_file, c["id"], "blitz")
        if s:
            continue
        m = a.get("mutants") or {}
        if invalid(a) or c["id"] in invalid_cases:
            reason = "invalid: AI calls refused by the Fireworks usage cap (rerun pending)"
        elif a.get("error"):
            reason = "error: " + str(a["error"])[:80]
        elif a.get("incomplete"):
            reason = "incomplete at the 180 s cap"
        elif not m.get("missed"):
            reason = ("no surviving mutant: the existing tests already caught every mutant Blitz planted, so it "
                      "had nothing to write a test for (the real bug is a change no mutant reproduced)")
        elif not a.get("verified"):
            reason = ("surviving mutant(s), but no candidate passed verification (rejected: failed on the original, "
                      "did not fail on the mutant, or failed without an assertion)")
        else:
            reason = ("wrote verified test(s) that kill the surviving mutant(s), but those tests pass on the buggy "
                      "commit: the mutants did not reproduce the real bug's behaviour")
        out.append(f"| `{c['id']}` | {m.get('total')} ({m.get('missed')}) | {a.get('verified')} | "
                   f"{a.get('calls')} | {reason} |")
    return "\n".join(out)


def before_after(py10_invalid):
    """Strict cases caught per arm, earlier runs (audited) vs these reruns, case by case."""
    py = json.loads((B / "after_python10_v2_merged.json").read_text())
    s7 = json.loads((B / "after_smoke7_results.json").read_text())
    out = ["### Before → after, same frozen cases (strict catches; ✅ = caught)", "",
           "Before = the earlier runs, audited with the strict rule (Python: `regressions_results.json`, "
           "earlier protocol — Blitz had a 180 s budget with no call cap and the hybrid regression pass, "
           "one-shot 1 call; TypeScript: `smoke3_results.json`, matched = min(6, Blitz calls); Rust: "
           "`rust_capped_matched_rerun.json`, same 180 s cap and 6-call allowance). After = this change "
           "(assertion-only verification, Rust fast plan, Python existing tests trimmed to the touched "
           "test files, Blitz and equal-call capped at 6 calls).", "",
           "| Case | One-shot before → after | Equal-call before → after | Blitz before → after |",
           "|---|---|---|---|"]
    tick = lambda n: "✅" if n else "—"
    agg = {k: [0, 0, 0] for k in ("oneshot", "oneshot_matched", "blitz")}   # before, after, cases
    def row(cid, before_src, after_src, matched_before=True):
        cells = []
        for arm in ("oneshot", "oneshot_matched", "blitz"):
            if arm == "oneshot_matched" and not matched_before:
                b = None
            else:
                b, _ = strict(before_src, cid, arm, BEFORE)
            a, _ = strict(after_src, cid, arm)
            if b is not None:
                agg[arm][0] += b > 0
                agg[arm][1] += a > 0
                agg[arm][2] += 1
            cells.append(f"{tick(b) if b is not None else 'n/a'} → {tick(a)}")
        out.append(f"| `{cid}` | " + " | ".join(cells) + " |")
    for c in py["cases"]:
        if c["id"] in py10_invalid:
            out.append(f"| `{c['id']}` | invalid (AI cap) — rerun pending | | |")
            continue
        row(c["id"], "regressions_results.json", "after_python10_v2_merged.json", matched_before=False)
    for c in s7["cases"]:
        src = "smoke3_results.json" if c["language"] == "typescript" else "rust_capped_matched_rerun.json"
        row(c["id"], src, "after_smoke7_results.json")
    out.append("| **Cases caught, before → after** | " + " | ".join(
        f"**{agg[a][0]} → {agg[a][1]}** (of {agg[a][2]})" for a in ("oneshot", "oneshot_matched", "blitz")) + " |")
    return "\n".join(out)


def main():
    # the 4 boltons cases were rerun after the Fireworks usage cap cleared (17:42 UTC, all 5 arms,
    # same rules) and merged into after_python10_v2_merged.json; the toolz-5a7e078c94 token-matched
    # arm stays INVALID (cap hit during the earlier run; not rerun)
    md = ["## After: assertion-only verification, Rust call budget, token-matched baseline (Dec 18)", ""]
    t, _ = table("heldout_results_v2.json", "Held-out set — 9 unseen real bug fixes (frozen before any run)")
    md += [t, "", miss_reasons("heldout_results_v2.json", "held-out"), ""]
    t, _ = table("after_python10_v2_merged.json", "Python 10 historical regressions — after (boltons cases rerun after the cap cleared)")
    md += [t, "", miss_reasons("after_python10_v2_merged.json", "Python 10"), ""]
    t, _ = table("after_smoke7_results.json", "TypeScript 4 + Rust 3 smoke cases — after (no token-matched arm in this run)")
    md += [t, "", miss_reasons("after_smoke7_results.json", "TypeScript + Rust"), ""]
    md += [before_after(()), ""]
    text = "\n".join(md) + "\n"
    (B / "after_tables.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
