"""One comparison across Python, TypeScript and Rust, from the saved results and their strict
audits (no model calls): every run, every arm, per-case wins and losses of Blitz against each
plain-AI baseline, and the Rust before -> after the Dec 19 fixes.

  .venv/bin/python benchmarks/comparison.py   -> writes benchmarks/comparison.md (and prints it)

Rules:
- A catch is STRICT and AUDITED: the saved test fails with an assertion on the buggy commit and
  passes (>= 1 test run) on the fixed one, re-run by the audit (bug_crash never counts).
- Denominator = every case the arm ran. A timeout, an API error or "no valid test" is a miss and
  stays in the denominator. Only an arm whose calls were refused by the Fireworks usage cap is
  INVALID; it is left out of that arm's denominator and listed by name.
- Budgets are enforced by the harness: a call ledger (Blitz and the matched baseline: 6 calls per
  case, one-shot: 1) or, in the equal-token run, a token ledger (100k per case for both arms).
"""

import json
from pathlib import Path

B = Path(__file__).resolve().parent
AUDITS = ["audit_after.json", "audit_after_smoke7.json", "audit_after_py10_merged.json",
          "budget_heldout_audit.json", "rust_after_fix_audit.json", "rust_heldout_after_fix_audit.json", "heldout3_audit.json", "heldout3_corrected_audit.json"]
ROWS = []
for f in AUDITS:
    if (B / f).exists():
        ROWS += json.loads((B / f).read_text())["rows"]

# (results file, run label, arms in order) - the runs after the Dec 18 strict-rule change
RUNS = [
    ("heldout_results_v2.json", "Held-out run 1 (Dec 18): call budget",
     ["existing", "oneshot", "oneshot_matched", "oneshot_token_matched", "blitz"]),
    ("budget_heldout_results.json", "Held-out run 2 (Dec 18): enforced equal token budget",
     ["plain_budget", "blitz_budget"]),
    ("after_python10_v2_merged.json", "Python-10 historical regressions (Dec 18)",
     ["existing", "oneshot", "oneshot_matched", "oneshot_token_matched", "blitz"]),
    ("after_smoke7_results.json", "TypeScript 4 + Rust 3 smoke cases (Dec 18)",
     ["existing", "oneshot", "oneshot_matched", "blitz"]),
    ("rust_after_fix.json", "Rust 5, after the Dec 19 Rust fixes",
     ["existing", "oneshot", "oneshot_matched", "blitz"]),
    ("rust_heldout_after_fix.json", "Rust held-out 2, after the Dec 19 fixes (rerun with current code)",
     ["existing", "oneshot", "oneshot_matched", "blitz"]),
    ("heldout3_results.json", "Held-out round 3, original run (Dec 20): same-budget baseline withdrawn (reply-cap harness bug)",
     ["oneshot", "plain_budget", "blitz_budget"]),
    ("heldout3_corrected_results.json", "Held-out round 3, corrected harness (Dec 20): enforced equal token budget",
     ["oneshot", "plain_budget", "blitz_budget"]),
]
NAMES = {"existing": "Existing tests", "oneshot": "Plain AI, 1 call", "oneshot_matched": "Plain AI, 6 calls",
         "oneshot_token_matched": "Plain AI, Blitz's tokens", "blitz": "Blitz (6 calls)",
         "plain_budget": "Plain AI, 100k tokens", "blitz_budget": "Blitz, 100k tokens"}
# a run that has no 6-call arm (round 3): compare against the 1-call baseline instead
WL_ARM = {"heldout3_results.json": "oneshot"}
LANG = {"py": "Python", "ts": "TypeScript", "rs": "Rust"}


def lang_of(case_id):
    if case_id.startswith("ts-"):
        return "TypeScript"
    if case_id.startswith("rs-"):
        return "Rust"
    return "Python"


def invalid(a):
    e = str(a.get("error") or "")
    return "usage cap" in e or "AIQuota" in e


def caught(source, case, arm, a):
    if arm == "existing":
        return bool(a.get("catch"))       # the existing tests: a deterministic run, no generated test
    return any(r["audited"] == "catch" for r in ROWS if r["source"] == source and r["case"] == case and r["arm"] == arm)


def load(source):
    p = B / source
    return json.loads(p.read_text()) if p.exists() else None


def run_table(source, label, arms):
    d = load(source)
    if d is None:
        return None, {}
    by_lang = {}
    for c in d["cases"]:
        by_lang.setdefault(lang_of(c["id"]), []).append(c)
    blitz = "blitz_budget" if "blitz_budget" in arms else "blitz"
    wl_base = WL_ARM.get(source, blitz)
    stats = {}
    out = []
    for lang in ("Python", "TypeScript", "Rust"):
        cases = by_lang.get(lang)
        if not cases:
            continue
        tot = {a: [0, 0] for a in arms}      # caught, denominator
        excluded = {a: [] for a in arms}
        wl = {a: [0, 0, []] for a in arms if a not in (blitz, wl_base)}   # wins, losses, loss case ids
        timeouts = {a: 0 for a in arms}
        rows = []
        for c in cases:
            got = {}
            for a in arms:
                arm = c["arms"].get(a)
                if not arm:
                    got[a] = None
                    continue
                if invalid(arm):
                    excluded[a].append(c["id"])
                    got[a] = None
                    continue
                k = caught(source, c["id"], a, arm)
                got[a] = k
                tot[a][0] += k
                tot[a][1] += 1
                if "imeout" in str(arm.get("error") or "") or arm.get("incomplete"):
                    timeouts[a] += 1
            for a in wl:
                if got.get(a) is None or got.get(blitz) is None:
                    continue
                if got[blitz] and not got[a]:
                    wl[a][0] += 1
                elif got[a] and not got[blitz]:
                    wl[a][1] += 1
                    wl[a][2].append(c["id"])
            rows.append((c["id"], got))
        stats[lang] = {"tot": tot, "wl": wl, "excluded": excluded, "timeouts": timeouts, "rows": rows}
    return d, stats


def mark(v):
    return "—" if v is None else ("✅" if v else "·")


def main():
    md = ["# Blitz vs plain AI: one comparison across Python, TypeScript and Rust", "",
          "Generated by `benchmarks/comparison.py` from the saved results and their strict audits (no model calls).",
          "✅ = caught (strict, audited), · = missed (incl. timeouts and errors), — = not run / usage-cap INVALID.",
          "Wins / losses are per case, Blitz against that baseline in the same run.", ""]
    summary = []
    for source, label, arms in RUNS:
        d, stats = run_table(source, label, arms)
        if d is None:
            continue
        blitz = "blitz_budget" if "blitz_budget" in arms else "blitz"
        wl_base = WL_ARM.get(source, blitz)
        md += [f"## {label}", f"`benchmarks/{source}`", ""]
        for lang, st in stats.items():
            md += [f"### {lang} ({len(st['rows'])} cases)", "",
                   "| Case | " + " | ".join(NAMES[a] for a in arms) + " |", "|---" * (len(arms) + 1) + "|"]
            for cid, got in st["rows"]:
                md.append(f"| `{cid}` | " + " | ".join(mark(got.get(a)) for a in arms) + " |")
            md.append("| **Caught / cases** | " + " | ".join(
                f"**{st['tot'][a][0]}/{st['tot'][a][1]}**" if st["tot"][a][1] else "not run" for a in arms) + " |")
            md.append("| Blitz wins – losses vs this arm | " + " | ".join(
                (f"{st['wl'][a][0]}–{st['wl'][a][1]}" if a in st["wl"] and st["tot"][a][1] else "") for a in arms) + " |")
            md.append("| Timed out / incomplete (counted as misses) | " + " | ".join(
                str(st["timeouts"][a]) for a in arms) + " |")
            ex = [f"{NAMES[a]}: {', '.join(v)}" for a, v in st["excluded"].items() if v]
            if ex:
                md.append("")
                md.append("Usage-cap INVALID (left out of that arm's denominator): " + "; ".join(ex) + ".")
            losses = [f"vs {NAMES[a]}: {', '.join(f'`{x}`' for x in st['wl'][a][2])}" for a in st["wl"] if st["wl"][a][2]]
            if losses:
                md.append("")
                md.append("Blitz's losses (baseline caught, Blitz missed): " + "; ".join(losses) + ".")
            md.append("")
            summary.append((label, lang, arms, st, blitz))
    # Rust before -> after: the same 5 cases
    after = load("rust_after_fix.json")
    if after:
        before_src = {"rs-semver-d92a4d8": "after_smoke7_results.json", "rs-useg-afe6c8e6": "after_smoke7_results.json",
                      "rs-useg-68c127e5": "after_smoke7_results.json", "rs-unicode-048d51fe": "heldout_results_v2.json",
                      "rs-unicode-2ff73ccf": "heldout_results_v2.json"}
        md += ["## Rust: the same 5 cases before → after the Dec 19 fixes", "",
               "| Case | Arm | Before | After |", "|---|---|---|---|"]
        tb = {a: [0, 0] for a in ("oneshot", "oneshot_matched", "blitz")}
        for c in after["cases"]:
            src = before_src.get(c["id"])
            bd = load(src) if src else None
            bc = next((x for x in (bd or {}).get("cases", []) if x["id"] == c["id"]), None)
            for a in ("oneshot", "oneshot_matched", "blitz"):
                b_arm, a_arm = (bc or {}).get("arms", {}).get(a), c["arms"].get(a)
                bv = caught(src, c["id"], a, b_arm) if b_arm and not invalid(b_arm) else None
                av = caught("rust_after_fix.json", c["id"], a, a_arm) if a_arm and not invalid(a_arm) else None
                tb[a][0] += bool(bv)
                tb[a][1] += bool(av)
                md.append(f"| `{c['id']}` | {NAMES[a]} | {mark(bv)} | {mark(av)} |")
        md.append("")
        md.append("Totals (of 5): " + "; ".join(f"{NAMES[a]} {v[0]} → {v[1]}" for a, v in tb.items()) + ".")
        md.append("")
        md.append("Caveat: the Rust fixes were made after diagnosing these 5 misses (docs/rust.md), so the after column "
                  "is not an unseen-data result; the plain-AI arms rerun too, so run-to-run noise is visible in them.")
        md.append("")
    (B / "comparison.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return summary


if __name__ == "__main__":
    main()
