"""Fill the landing page's product-window data from a real recorded replay.

The landing page embeds one real run: the score going up and three real mutant rows. The data
comes from site/replays/<id>.json (a recording made by scripts/record_replays.py), written
between the <!-- pw-data:start --> / <!-- pw-data:end --> markers in blitz/static/landing.html.
Called by scripts/build_site.py; run it directly after re-recording replays.

Usage: .venv/bin/python scripts/embed_window.py [--example wallet]
"""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANDING = ROOT / "blitz" / "static" / "landing.html"
START, END = "<!-- pw-data:start -->", "<!-- pw-data:end -->"


def _short_change(m):
    before, after = m["before"].strip(), m["after"].strip()
    if after.startswith("# 🛡 check removed") or "check removed" in after:
        after = "removed"
    return before, after


def build(example="wallet"):
    replay = json.loads((ROOT / "site" / "replays" / f"{example}.json").read_text())
    run_done = [e["event"] for e in replay["run"] if e["event"]["type"] == "done"][-1]
    fix_done = [e["event"] for e in replay["fix"] if e["event"]["type"] == "done"][-1]
    mutants = {}
    for e in replay["run"]:
        if e["event"]["type"] == "start":
            mutants.update({m["id"]: m for m in e["event"]["mutants"]})
        elif e["event"]["type"] == "add":
            mutants.update({m["id"]: m for m in e["event"]["mutants"]})
        elif e["event"]["type"] == "mutant":
            m = e["event"]["mutant"]
            mutants[m["id"]] = {**mutants.get(m["id"], {}), **m}
    results = {r["id"]: r for r in fix_done["results"]}

    def row(mid, status, why=None):
        m, r = mutants[mid], results.get(mid) or {}
        before, after = _short_change(m)
        return {"where": f"line {m['line']}", "before": before, "after": after,
                "why": why or (m.get("impact") if m.get("security") else None) or r.get("reason") or "",
                "status": status, "security": bool(m.get("security")), "kind": m.get("kind")}

    rows = []
    fixed = [r for r in fix_done["results"] if r.get("verified")]
    order = {"auth": 0, "idempotency": 1, "lockout": 2, "validation": 3, "money": 4, "secret_leak": 5}
    sec = sorted([r for r in fixed if r.get("security")], key=lambda r: order.get(r.get("kind"), 9))
    plain = [r for r in fixed if not r.get("security")]
    if sec:
        rows.append(row(sec[0]["id"], "fixed"))
    if plain:
        rows.append(row(plain[0]["id"], "fixed"))
    caught = [m for m in mutants.values() if m.get("status") == "caught"]
    if caught:
        rows.append(row(caught[0]["id"], "caught", why="Your existing tests already catch this one."))

    total = run_done["total"]
    fixed_n = len(fixed)
    caught_before = run_done["caught"]
    sec_info = fix_done.get("security") or {}
    return {
        "title": f"Blitz · {replay['name'].split(' (')[0]} (example written for Blitz)",
        "score_before": run_done["score"], "score_after": fix_done["score_after"],
        "total": total, "fixed": fixed_n, "caught_before": caught_before,
        "missed_now": total - round(total * fix_done["score_after"] / 100),
        "security": ({"before": sec_info.get("score_before"), "after": sec_info.get("score_after"),
                      "total": sec_info.get("total")} if sec_info else None),
        "rows": rows[:3],
    }


def write(example="wallet"):
    html = LANDING.read_text()
    a, b = html.index(START) + len(START), html.index(END)
    data = build(example)
    blob = "\n" + json.dumps(data, ensure_ascii=False) + "\n  "
    LANDING.write_text(html[:a] + blob + html[b:])
    return data


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--example", default="wallet")
    args = ap.parse_args()
    print(json.dumps(write(args.example), indent=1)[:400])
