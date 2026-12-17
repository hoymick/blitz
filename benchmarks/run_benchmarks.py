"""Benchmark Blitz on real open-source projects.

For each project: shallow-clone it (recording the exact commit), run
`blitz run --fix --json` on a few files, and write benchmarks/results.md from
the measured JSON. Every number in results.md comes from these runs.

Usage (from the repo root, with FIREWORKS_API_KEY in .env):
    .venv/bin/python benchmarks/run_benchmarks.py [--only boltons,toolz] [--swarm 3]
"""

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "benchmarks" / ".work"
RESULTS = ROOT / "benchmarks" / "results"

# "commit": the exact commit each published result was measured on (the same SHA as results.md).
BENCHMARKS = [
    {"name": "boltons", "url": "https://github.com/mahmoud/boltons",
     "commit": "d31d821d56c8f7756af9c30a864077f2e5855321",
     "include": ["boltons/strutils.py", "boltons/mathutils.py", "boltons/queueutils.py"]},
    {"name": "toolz", "url": "https://github.com/pytoolz/toolz",
     "commit": "451af60dec590a6010e2babdbf391ea8f815122f",
     "include": ["toolz/itertoolz.py", "toolz/dicttoolz.py", "toolz/functoolz.py"]},
    {"name": "more-itertools", "url": "https://github.com/more-itertools/more-itertools",
     "commit": "a54fa18cd4c8be04382216eb026ec686fda69e3d",
     "include": ["more_itertools/recipes.py", "more_itertools/more.py"]},
    # a small FastAPI app from a real user run (requirements pin pytest 8.3.4)
    {"name": "fastapi-book-project", "url": "https://github.com/jeffmaine/fastapi-book-project",
     "commit": "4edf4c3d3cbb9701a1c8ceb1560d740a4563df6c",
     "include": ["api/routes/*.py"], "args": ["--sandbox", "docker"]},   # its pins need Python ≤ 3.13
    # Rust (cargo test); mutants that don't compile are reported separately and not counted
    {"name": "semver", "url": "https://github.com/dtolnay/semver",
     "commit": "9e60e4c214ce1d6df47e0db031eb5bf9453789d4", "include": ["src/parse.rs"]},
    # JavaScript / TypeScript (Vitest, pnpm lockfile)
    {"name": "ufo", "url": "https://github.com/unjs/ufo", "language": "TypeScript · Vitest",
     "commit": "f06c800d0c59f2a4a1b9ba65eb6cb61a84419be6",
     "include": ["src/utils.ts", "src/query.ts", "src/parse.ts"]},
]


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def checkout(dest, commit):
    """Make sure `dest` is at exactly `commit` (fetching it if the clone doesn't have it yet)."""
    have = subprocess.run(["git", "-C", str(dest), "cat-file", "-e", f"{commit}^{{commit}}"],
                          capture_output=True).returncode == 0
    if not have:
        subprocess.run(["git", "-C", str(dest), "fetch", "--quiet", "--depth", "1", "origin", commit],
                       check=True, capture_output=True, text=True)
    git("checkout", "--quiet", "--force", "--detach", commit, cwd=dest)
    head = git("rev-parse", "HEAD", cwd=dest)
    if head != commit:
        raise RuntimeError(f"checkout failed: wanted {commit}, got {head}")
    return head


def clone(bench):
    dest = WORK / bench["name"]
    if not dest.exists():
        WORK.mkdir(parents=True, exist_ok=True)
        if bench.get("commit"):
            # full clone (blobless) so any pinned commit can be checked out, then pin it
            git("clone", "--quiet", "--filter=blob:none", "--no-checkout", bench["url"], str(dest))
        else:
            git("clone", "--depth", "1", "--quiet", bench["url"], str(dest))
    commit = bench.get("commit") or git("rev-parse", "HEAD", cwd=dest)
    return dest, checkout(dest, commit)


def run_one(bench, swarm, max_mutants):
    path, commit = clone(bench)
    out = RESULTS / f"{bench['name']}.json"
    RESULTS.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-m", "blitz.cli", "run", str(path), "--fix", "--swarm", str(swarm),
           "--max-mutants", str(max_mutants), "--include", *bench["include"], *bench.get("args", []),
           "--json", str(out), "-q"]
    print(f"\n== {bench['name']} @ {commit[:10]} ==\n$ {' '.join(cmd[2:])}", flush=True)
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=ROOT)
    wall = time.perf_counter() - t0
    if proc.returncode not in (0, 1) or not out.exists():
        print(f"!! {bench['name']} failed (exit {proc.returncode})")
        return None
    data = json.loads(out.read_text())
    data["_bench"] = {"name": bench["name"], "url": bench["url"], "commit": commit, "pinned": bench.get("commit"),
                      "language": bench.get("language"), "args": bench.get("args"),
                      "include": bench["include"], "swarm": swarm, "max_mutants": max_mutants,
                      "wall_s": round(wall, 1), "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    # don't publish this machine's absolute paths
    text = json.dumps(data, indent=1).replace(str(ROOT) + "/", "")
    out.write_text(text)
    return json.loads(text)


def row(data):
    b, run, fix = data["_bench"], data["run"], data.get("fix") or {}
    results = fix.get("results", [])
    verified = sum(1 for r in results if r.get("verified"))
    eq = fix.get("likely_equivalent", 0)
    models = sorted({(c.get("model") or "?").rsplit("/", 1)[-1] for c in data.get("calls", [])})
    after = fix.get("score_after", run["score"])
    adj = fix.get("adjusted_score_after")
    sw = fix.get("swarm") or {}
    return {
        "project": f"[{b['name']}]({b['url']}/tree/{b['commit']}) `{b['commit'][:7]}`"
                   + (f" ({b['language']})" if b.get("language") else ""),
        "files": ", ".join(f"`{f if any(c in f for c in '*?') else Path(f).name}`" for f in b["include"]),
        "mutants": f"{run['total']} ({run.get('smart', 0)} AI)",
        "caught": run["caught"], "missed": run["missed"], "equivalent": eq,
        "verified": verified,
        "score": f"{run['score']}% → **{after}%**" + (f" (adj. {adj}%)" if eq and adj is not None else ""),
        "attempts": f"{sw.get('attempts', 0)} in {sw.get('wall_ms', 0) / 1000:.0f}s",
        "wall": f"{b['wall_s']:.0f}s",
        "models": ", ".join(f"`{m}`" for m in models) or "—",
    }


def write_markdown(all_data):
    cols = [("project", "Project @ commit"), ("files", "Files"), ("mutants", "Mutants"), ("caught", "Caught"),
            ("missed", "Missed"), ("equivalent", "≡ Likely equiv."), ("verified", "Verified tests"),
            ("score", "Score before → after"), ("attempts", "Swarm attempts"), ("wall", "Total wall-clock"),
            ("models", "Models (Nexus Auto)")]
    rows = [row(d) for d in all_data]
    lines = [
        "# Blitz benchmarks — real open-source projects",
        "",
        "Every number below was measured by `benchmarks/run_benchmarks.py` "
        f"(`blitz run --fix --swarm {all_data[0]['_bench']['swarm']} --max-mutants {all_data[0]['_bench']['max_mutants']}`, "
        "smart mutants on, Fireworks Nexus Auto). Full JSON per project is in `benchmarks/results/`.",
        "",
        "| " + " | ".join(c[1] for c in cols) + " |",
        "|" + "|".join("---" for _ in cols) + "|",
    ]
    for r in rows:
        lines.append("| " + " | ".join(str(r[c[0]]) for c in cols) + " |")
    tot = lambda k: sum(int(str(r[k]).split()[0]) for r in rows)
    lines += [
        "",
        f"**Totals:** {sum(d['run']['total'] for d in all_data)} mutants, "
        f"{sum(d['run']['missed'] for d in all_data)} missed by the existing suites, "
        f"{tot('verified')} new tests written and verified (each passes on the project's code and fails on the bug), "
        f"{tot('equivalent')} likely-equivalent mutants.",
        "",
        "Notes: sampling is deterministic. Up to `--max-mutants` (25) AST mutants per file are taken evenly "
        "spaced (every k-th; no random seed is involved), plus up to 6 AI \"smart\" mutants per file. Swarm lanes "
        "use a fixed angle and temperature order. The AI's outputs (smart mutants, tests) vary between runs, so "
        "re-runs give similar but not identical numbers. Each mutant runs only the tests that import its module. "
        "\"Score\" is the mutation score on the sampled mutants before and after adding Blitz's verified tests. "
        "For Rust, mutants that don't compile are reported separately (see the JSON `run.uncompiled`) and not counted. "
        "Measured "
        + ", ".join(sorted({d['_bench']['measured_at'][:10] for d in all_data})) + ".",
    ]
    (ROOT / "benchmarks" / "results.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--swarm", type=int, default=3)
    ap.add_argument("--max-mutants", type=int, default=25)
    ap.add_argument("--table-only", action="store_true", help="rebuild results.md from saved JSON")
    args = ap.parse_args()
    benches = [b for b in BENCHMARKS if not args.only or b["name"] in args.only.split(",")]
    if not args.table_only:
        for b in benches:
            run_one(b, args.swarm, args.max_mutants)
    all_data = []
    for b in BENCHMARKS:
        f = RESULTS / f"{b['name']}.json"
        if f.exists():
            d = json.loads(f.read_text())
            if "_bench" in d:
                all_data.append(d)
    if all_data:
        write_markdown(all_data)


if __name__ == "__main__":
    main()
