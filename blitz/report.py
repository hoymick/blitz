"""Standalone HTML report for CLI / CI runs (same look as the web report)."""

import html
from datetime import datetime, timezone

from blitz.project import excluded_lines

_CSS = """
body{font-family:Inter,-apple-system,system-ui,sans-serif;background:#09090b;color:#fafafa;padding:40px;max-width:980px;margin:0 auto}
h1{margin:0}.sub{color:#a1a1aa;margin:4px 0 20px}.score{font-size:42px;font-weight:800}
.m{border:1px solid #1f1f23;border-left:3px solid #3f3f46;border-radius:6px;padding:10px 14px;margin:10px 0;background:#0e0e11}
.m.caught{border-left-color:#22c55e}.m.missed{border-left-color:#ef4444}.m.timeout{border-left-color:#f59e0b}
.m.fixed{border-left-color:#14B8A6}.m.equivalent{border-left-color:#f59e0b}.m.excluded{border-left-color:#52525b;opacity:.75}
.mh{display:flex;justify-content:space-between;color:#a1a1aa;font-size:13px}
pre{font-family:"JetBrains Mono",ui-monospace,Menlo,monospace;font-size:12px;padding:6px 9px;border-radius:4px;white-space:pre-wrap;background:#0c0c0f}
pre.b{background:rgba(239,68,68,.09);color:#fca5a5}pre.a{background:rgba(34,197,94,.09);color:#86efac}
.why{color:#a1a1aa;font-size:13px;margin:6px 0}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid #1f1f23}
th{color:#71717a;font-size:11px;text-transform:uppercase;letter-spacing:.1em}h2{margin-top:34px}
"""


def _e(x):
    return html.escape(str(x if x is not None else ""))


def render(out):
    run, fix = out["run"], out.get("fix") or {}
    results = {r["id"]: r for r in fix.get("results", [])}
    before = run["score"]
    after = fix.get("score_after")
    rows = []
    for m in out["mutants"]:
        r = results.get(m["id"])
        eq = (r or {}).get("equivalence") or {}
        status = "fixed" if r and r.get("verified") else (
            "equivalent" if eq.get("verdict") == "likely_equivalent" else m["status"])
        extra = ""
        if m.get("excluded"):
            from blitz.project import EXCLUDED_LABELS
            extra += f'<div class="why">excluded: {_e(EXCLUDED_LABELS.get(m["excluded"], m["excluded"]))} (not counted in the score)</div>' 
        if m.get("smart") and m.get("why"):
            extra += f'<div class="why">🧠 {_e(m["why"])}</div>'
        if r and r.get("verified"):
            br = r.get("breaking")
            extra += f'<div class="why">Why missed: {_e(r.get("reason"))}</div>'
            if br:
                extra += f'<div class="why">Breaking input: {_e(br["call"])} → original {_e(br["original"])}, bug {_e(br["mutant"])}</div>'
            extra += f'<pre>{_e(r.get("test_code"))}</pre>'
        elif eq:
            extra += f'<div class="why">{_e(eq.get("verdict", "").replace("_", " "))}: {_e(eq.get("why"))}</div>'
        rows.append(
            f'<div class="m {status}"><div class="mh"><strong>{_e(m.get("file") or "")}:{m["line"]} · #{m["id"]}</strong>'
            f'<span>{status}{" · 🧠 AI" if m.get("smart") else ""}</span></div>'
            f'<pre class="b">− {_e(m["before"].strip())}</pre><pre class="a">+ {_e(m["after"].strip())}</pre>{extra}</div>')
    calls = "".join(
        f'<tr><td>{_e(c["step"])}</td><td>{_e(c.get("model"))}</td><td>{c.get("ms")}</td>'
        f'<td>{_e((c.get("tokens") or {}).get("total"))}</td><td>{_e(c.get("tokens_per_second"))}</td></tr>'
        for c in out.get("calls", []))
    sw = fix.get("swarm") or {}
    proj = out.get("project") or {}
    diff = proj.get("diff")
    quarantined = out.get("baseline_failures") or []
    quar = (f'<div class="sub">⚠ {len(quarantined)} test(s) failed before Blitz ran (excluded '
            f'from judging): {_e(", ".join(quarantined))}</div>' if quarantined else "")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Blitz report</title><style>{_CSS}</style></head><body>
<h1>&gt;_ Blitz report</h1>
<div class="sub">{_e(proj.get("root", ""))}{f" · diff vs {_e(diff['ref'])}" if diff else ""} · {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}</div>
{quar}<div class="score">Score {before}%{f" → {after}%" if after is not None else ""}</div>
<div class="sub">{run["caught"]} caught · {run["missed"]} missed · {run["total"]} mutants{f" ({run['smart']} 🧠 AI)" if run.get("smart") else ""}{"".join(" · " + _e(p) for p in excluded_lines(run))}
{f" · adjusted {fix['adjusted_score_after']}% ({fix['likely_equivalent']} likely equivalent)" if fix.get("likely_equivalent") else ""}
{f" · swarm {sw['agents']}×{sw['bugs']} = {sw['attempts']} attempts in {sw['wall_ms'] / 1000:.1f}s" if sw else ""}</div>
<h2>Mutants</h2>{"".join(rows)}
<h2>New tests</h2><pre>{_e(fix.get("new_tests_text") or "(none)")}</pre>
<h2>Nexus calls · Fireworks Nexus Auto</h2>
<table><thead><tr><th>Step</th><th>Model</th><th>ms</th><th>Tokens</th><th>tok/s</th></tr></thead>
<tbody>{calls or "<tr><td colspan=5>(none)</td></tr>"}</tbody></table>
</body></html>"""
