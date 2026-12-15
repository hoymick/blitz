"""Measure the cost of sandboxed execution: ms per mutant, Docker sandbox vs plain processes.

Usage (Docker running): .venv/bin/python benchmarks/sandbox_overhead.py  -> benchmarks/sandbox.md
Judging only (no AI): the same mutants are judged in both modes, best of N runs each.
"""

import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from blitz import sandbox  # noqa: E402
from blitz.examples import get_examples  # noqa: E402
from blitz.project import run_project  # noqa: E402
from blitz.web import run_mutation  # noqa: E402

REPEATS = 3


def snippet(example_id, language):
    ex = next(e for e in get_examples() if e["id"] == example_id)

    def go():
        r = run_mutation(ex["code"], ex["tests"], smart=False, language=language)
        return r["run_ms"], r["total"], r["score"]
    return go


def project(path):
    def go():
        out = run_project(ROOT / path, smart=False)
        return out["run"]["run_ms"], out["run"]["total"], out["run"]["score"]
    return go


CASES = [
    ("Snippet · Python (Password checker)", snippet("password", "python")),
    ("Snippet · TypeScript (Checkout, Vitest)", snippet("checkout", "typescript")),
    ("Project · Python (examples/demo-project)", project("examples/demo-project")),
    ("Project · TypeScript (examples/ts-demo-project)", project("examples/ts-demo-project")),
]


def measure(fn):
    fn()  # warm-up: image builds, caches, first imports
    runs = [fn() for _ in range(REPEATS)]
    best = min(runs, key=lambda r: r[0])
    return {"ms": best[0], "mutants": best[1], "score": best[2],
            "per_mutant": best[0] / best[1], "median_ms": statistics.median(r[0] for r in runs)}


def main():
    if not sandbox.docker_available():
        sys.exit("Docker isn't running.")
    rows = []
    for name, fn in CASES:
        sandbox.configure("off")
        plain = measure(fn)
        sandbox.configure("docker")
        boxed = measure(fn)
        assert plain["score"] == boxed["score"], (name, plain, boxed)
        rows.append((name, plain, boxed))
        print(name, f"{plain['per_mutant']:.0f} ms vs {boxed['per_mutant']:.0f} ms per mutant", flush=True)
    lines = [
        "# Sandbox overhead (measured)",
        "",
        f"`benchmarks/sandbox_overhead.py`, {datetime.now(timezone.utc).date()}, Docker Desktop on macOS "
        f"(8 CPUs), best of {REPEATS} runs after a warm-up, judging only (no AI). Same mutants and the same "
        "score in both modes.",
        "",
        "| Case | Mutants | Plain: wall-clock | Plain: per mutant | Sandbox: wall-clock | Sandbox: per mutant | Overhead |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, p, b in rows:
        lines.append(f"| {name} | {p['mutants']} | {p['ms'] / 1000:.1f}s | {p['per_mutant']:.0f} ms | "
                     f"{b['ms'] / 1000:.1f}s | {b['per_mutant']:.0f} ms | "
                     f"+{b['per_mutant'] - p['per_mutant']:.0f} ms ({b['ms'] / p['ms']:.1f}×) |")
    lines += ["", "Per mutant = wall-clock of the parallel judging phase ÷ mutants (8 workers for Python snippets, "
              "6 for JS)."]
    (ROOT / "benchmarks" / "sandbox.md").write_text("\n".join(lines) + "\n")
    print("wrote benchmarks/sandbox.md")


if __name__ == "__main__":
    main()
