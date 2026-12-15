"""`blitz` command line.

    blitz run [PATH] [--diff [REF]] [--smart/--no-smart] [--fix] [--swarm N]
              [--json out.json] [--html report.html] [--max-files N] [--min-score N]
    blitz fix [PATH] ... [--yes]      run + write the verified tests into the project
    blitz serve [--port 8000]         start the web UI
    blitz badge blitz.json            write a shields.io endpoint badge from a run

Exit code: 0 ok · 1 score below --min-score · 2 usage / project error.
"""

import argparse
import json
import sys
import threading
import time
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, MofNCompleteColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table

from blitz import __version__, ai, fixer
from blitz.project import (DEFAULT_BASELINE_TIMEOUT, DEFAULT_BUDGET_SECONDS, DEFAULT_MAX_FILES,
                           DEFAULT_MAX_MUTANTS_PER_FILE, ProjectError, run_project)

console = Console(stderr=True, highlight=False)
STATUS_STYLE = {"caught": "green", "missed": "red", "timeout": "yellow", "fixed": "magenta",
                "equivalent": "yellow", "skipped": "dim"}


def _percentile(values, pct):
    return fixer._percentile(values, pct)


class LiveView:
    """Turns streamed events into rich progress + log lines."""

    def __init__(self, quiet=False):
        self.quiet = quiet
        self.progress = Progress(SpinnerColumn(), TextColumn("{task.description}"), BarColumn(),
                                 MofNCompleteColumn(), TimeElapsedColumn(), console=console,
                                 disable=quiet, transient=True)
        self.run_task = None
        self.fix_task = None
        self.counts = {"caught": 0, "missed": 0, "timeout": 0, "skipped": 0}
        self.lock = threading.Lock()

    def __enter__(self):
        self.progress.__enter__()
        return self

    def __exit__(self, *exc):
        self.progress.__exit__(*exc)

    def log(self, text):
        if not self.quiet:
            self.progress.console.print(text)

    def __call__(self, ev):
        with self.lock:
            t = ev["type"]
            if t == "project":
                i = ev["info"]
                d = i.get("diff")
                self.log(f"[bold]📁 {i['root']}[/] · {len(i['sources'])} source file(s) · {len(i['tests'])} test file(s)"
                         + (f" · diff vs [cyan]{d['ref']}[/] ({sum(len(v) for v in d['lines'].values())} changed lines)" if d else ""))
            elif t == "status":
                self.log(f"[dim]· {ev['message']}[/]")
            elif t == "baseline":
                self.log(f"[green]✓[/] baseline green: {ev.get('tests_passed') or '?'} tests in {ev['ms'] / 1000:.1f}s")
            elif t == "start":
                self.run_task = self.progress.add_task("Judging mutants", total=ev["total"])
            elif t == "mutant":
                s = ev["mutant"]["status"]
                self.counts[s] = self.counts.get(s, 0) + 1
                self.progress.update(self.run_task, advance=1, description=(
                    f"Judging mutants [green]{self.counts['caught']} caught[/] [red]{self.counts['missed']} missed[/]"))
            elif t == "fix_start":
                self.fix_task = self.progress.add_task(f"🐝 Swarm × {ev['swarm']}", total=ev["missed"])
            elif t == "result" and self.fix_task is not None:
                r = ev["result"]
                if r["verified"] or r.get("equivalence"):
                    self.progress.update(self.fix_task, advance=1)
                mark = "[magenta]✅ verified[/]" if r["verified"] else "[red]✗ no verified test[/]"
                self.log(f"  #{r['id']} {r.get('file') or ''}:{r['line']} {mark}"
                         + (f" · {r['attempts']} attempts" if r.get("attempts") else ""))
            elif t == "equiv":
                self.log(f"  #{ev['id']} [yellow]≡ {ev['verdict'].replace('_', ' ')}[/] {ev.get('why') or ''}")


def _summary(out, show_all=False):
    run, fix = out["run"], out.get("fix") or {}
    results = {r["id"]: r for r in fix.get("results", [])}
    table = Table(title="Mutants" if show_all else "Mutants your tests missed", header_style="bold", expand=True)
    table.add_column("where", style="cyan", no_wrap=True)
    table.add_column("before → after")
    table.add_column("status", no_wrap=True)
    table.add_column("why / breaking input")
    shown = 0
    for m in out["mutants"]:
        r = results.get(m["id"])
        if not show_all and m["status"] != "missed":
            continue
        eq = ((r or {}).get("equivalence") or {}).get("verdict")
        status = "fixed" if r and r.get("verified") else ("equivalent" if eq == "likely_equivalent" else m["status"])
        why = ""
        if r and r.get("verified"):
            br = r.get("breaking")
            why = (r.get("reason") or "") + (f"\n[dim]{br['call']} → {br['original']} vs bug {br['mutant']}[/]" if br else "")
        elif r and r.get("equivalence"):
            why = r["equivalence"].get("why") or ""
        elif m.get("why"):
            why = "🧠 " + m["why"]
        table.add_row(f"{m.get('file') or ''}:{m['line']}",
                      f"[red]{m['before'].strip()}[/]\n[green]{m['after'].strip()}[/]",
                      f"[{STATUS_STYLE.get(status, 'white')}]{status}[/]", why)
        shown += 1
    if shown:
        console.print(table)

    after = fix.get("score_after")
    line = f"[bold]Score {run['score']}%[/]" + (f" → [bold green]{after}%[/]" if after is not None else "")
    if fix.get("likely_equivalent"):
        line += f"  ·  adjusted {fix['adjusted_score_after']}% ({fix['likely_equivalent']} likely equivalent)"
    detail = (f"{run['caught']} caught · {run['missed']} missed · {run['timeouts']} timeout · {run['total']} mutants"
              + (f" ({run['smart']} 🧠 AI)" if run.get("smart") else "")
              + (f" · {run['skipped']} skipped (budget)" if run.get("skipped") else "")
              + f" · judged in {run['run_ms'] / 1000:.1f}s")
    if fix.get("swarm"):
        sw, ph = fix["swarm"], fix["phases"]
        detail += (f"\n🐝 swarm {sw['agents']} × {sw['bugs']} bugs = {sw['attempts']} attempts in {sw['wall_ms'] / 1000:.1f}s"
                   f" (speedup {sw['speedup']}×) · {sum(1 for r in fix['results'] if r['verified'])} verified tests"
                   f" · explain {ph['explain_ms'] / 1000:.1f}s · re-score {ph['rescore_ms'] / 1000:.1f}s")
        if sw.get("fallback_note"):
            detail += f"\n⚡ {sw['fallback_note']}"
    if fix.get("ai_error"):
        detail += f"\n[red]⚠ {fix['ai_error']}[/]"
    console.print(Panel(f"{line}\n[dim]{detail}[/]", title="Blitz", border_style="magenta"))

    calls = out.get("calls") or []
    if calls:
        t = Table(title="Nexus Auto calls", header_style="bold")
        for col in ("step", "calls", "models", "p50 ms", "p95 ms", "tok/s"):
            t.add_column(col, justify="right" if col not in ("step", "models") else "left")
        groups = {}
        for c in calls:
            groups.setdefault(c.get("group") or c["step"], []).append(c)
        for g, cs in groups.items():
            ms = [c["ms"] for c in cs]
            toks = sum((c.get("tokens") or {}).get("completion") or 0 for c in cs)
            models = ", ".join(sorted({(c.get("model") or "?").rsplit("/", 1)[-1] for c in cs}))
            t.add_row(g, str(len(cs)), models, str(_percentile(ms, 50)), str(_percentile(ms, 95)),
                      f"{toks / (sum(ms) / 1000):.0f}" if sum(ms) else "—")
        console.print(t)


def _jsonable(out):
    return {k: v for k, v in out.items() if not k.startswith("_")}


def cmd_run(args, write=False):
    path = Path(args.path).resolve()
    smart = args.smart if args.smart is not None else ai.is_enabled()
    want_fix = args.fix or write
    if want_fix and not ai.is_enabled():
        console.print(f"[yellow]{ai.MISSING_KEY_MESSAGE} — continuing without the fix step.[/]")
        want_fix = False
    with LiveView(quiet=args.quiet) as view:
        try:
            out = run_project(path, include=args.include, max_files=args.max_files,
                              max_mutants_per_file=args.max_mutants, diff_ref=args.diff, smart=smart,
                              fix=want_fix, swarm=args.swarm, ultrafast=args.ultrafast,
                              budget_seconds=args.budget, baseline_timeout=args.baseline_timeout,
                              emit=view, keep=write)
        except ProjectError as exc:
            console.print(f"[red bold]✗ {exc}[/]")
            return 2
    project = out.pop("_project", None)
    try:
        _summary(out, show_all=args.all)
        if args.json:
            Path(args.json).write_text(json.dumps(_jsonable(out), indent=1, default=str))
            console.print(f"[dim]JSON → {args.json}[/]")
        if args.html:
            from blitz.report import render
            Path(args.html).write_text(render(out))
            console.print(f"[dim]HTML report → {args.html}[/]")
        if write and out.get("fix"):
            files = out["fix"].get("new_test_files") or {}
            if not files:
                console.print("[yellow]No verified tests to write.[/]")
            else:
                for rel, text in files.items():
                    console.print(f"[bold]{rel}[/] ({text.count('def test_')} tests)")
                ok = args.yes or (sys.stdin.isatty() and console.input("Write these files into the project? [y/N] ").strip().lower() in ("y", "yes"))
                if ok:
                    written = project.write_tests(out["fix"]["results"])
                    console.print(f"[green]✓ wrote {', '.join(written)}[/]")
                else:
                    console.print("[dim]Not written (use --yes to skip the question).[/]")
    finally:
        if project:
            project.cleanup()
    if args.min_score is not None and out["run"]["score"] < args.min_score:
        console.print(f"[red bold]✗ score {out['run']['score']}% is below --min-score {args.min_score}%[/]")
        return 1
    return 0


def cmd_serve(args):
    import uvicorn
    console.print(f"[bold]>_ Blitz[/] web UI on http://{args.host}:{args.port}/app")
    uvicorn.run("blitz.web:app", host=args.host, port=args.port)
    return 0


def cmd_badge(args):
    from blitz.badge import badge_from_run
    out = json.loads(Path(args.json).read_text())
    badge = badge_from_run(out, use=args.use)
    Path(args.out).write_text(json.dumps(badge))
    console.print(f"[green]✓[/] {args.out}: {badge['message']}")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="blitz", description="Mutation testing that writes the missing tests — and verifies every one.")
    parser.add_argument("--version", action="version", version=f"blitz {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def run_args(p):
        p.add_argument("path", nargs="?", default=".", help="project folder (default: .)")
        p.add_argument("--diff", nargs="?", const="auto", default=None, metavar="REF",
                       help="only mutate lines changed vs REF (default origin/main, else HEAD~1)")
        p.add_argument("--smart", action=argparse.BooleanOptionalAction, default=None,
                       help="AI smart mutants (default: on when FIREWORKS_API_KEY is set)")
        p.add_argument("--swarm", type=int, default=fixer.DEFAULT_SWARM, help="AI agents per missed mutant (1-8)")
        p.add_argument("--ultrafast", action="store_true", help="ask for the Ultra-fast router for test writing")
        p.add_argument("--json", metavar="FILE", help="write the full result as JSON")
        p.add_argument("--html", metavar="FILE", help="write a standalone HTML report")
        p.add_argument("--max-files", type=int, default=DEFAULT_MAX_FILES)
        p.add_argument("--max-mutants", type=int, default=DEFAULT_MAX_MUTANTS_PER_FILE, help="per file")
        p.add_argument("--include", nargs="*", metavar="GLOB", help="only these source files (globs)")
        p.add_argument("--budget", type=int, default=DEFAULT_BUDGET_SECONDS, help="seconds for judging mutants")
        p.add_argument("--baseline-timeout", type=int, default=DEFAULT_BASELINE_TIMEOUT)
        p.add_argument("--min-score", type=int, default=None, help="exit 1 if the mutation score is below this")
        p.add_argument("--all", action="store_true", help="list every mutant, not just missed ones")
        p.add_argument("-q", "--quiet", action="store_true")

    p_run = sub.add_parser("run", help="judge a project's tests (optionally --fix)")
    run_args(p_run)
    p_run.add_argument("--fix", action="store_true", help="write + verify missing tests with the AI swarm (not written to disk)")
    p_fix = sub.add_parser("fix", help="run + write the verified tests into the project")
    run_args(p_fix)
    p_fix.add_argument("--yes", "-y", action="store_true", help="don't ask before writing files")
    p_serve = sub.add_parser("serve", help="start the web UI")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    p_badge = sub.add_parser("badge", help="shields.io endpoint JSON from a --json result")
    p_badge.add_argument("json")
    p_badge.add_argument("--out", default="blitz-badge.json")
    p_badge.add_argument("--use", choices=["before", "after"], default="before")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command in ("run", "fix"):
        args.fix = getattr(args, "fix", False)
        if not hasattr(args, "yes"):
            args.yes = False
        started = time.perf_counter()
        code = cmd_run(args, write=args.command == "fix")
        console.print(f"[dim]done in {time.perf_counter() - started:.1f}s[/]")
        return code
    if args.command == "serve":
        return cmd_serve(args)
    if args.command == "badge":
        return cmd_badge(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
