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
import re
import sys
import threading
import time
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, MofNCompleteColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table

from blitz import __version__, ai, fixer
from blitz.project import (DEFAULT_BASELINE_TIMEOUT, DEFAULT_BUDGET_SECONDS, DEFAULT_MAX_FILES, excluded_lines,
                           DEFAULT_MAX_MUTANTS_PER_FILE, ProjectError, run_project)

console = Console(stderr=True, highlight=False)
STATUS_STYLE = {"caught": "green", "missed": "red", "timeout": "yellow", "fixed": "cyan",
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
                mark = "[cyan]✅ verified[/]" if r["verified"] else "[red]✗ no verified test[/]"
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
        if m.get("security"):
            why = f"[bold yellow]🛡 {m.get('impact') or m.get('kind')}[/]" + (f"\n{why}" if why else "")
        table.add_row(f"{m.get('file') or ''}:{m['line']}",
                      f"[red]{m['before'].strip()}[/]\n[green]{m['after'].strip()}[/]",
                      f"[{STATUS_STYLE.get(status, 'white')}]{status}[/]", why)
        shown += 1
    if shown:
        console.print(table)

    after = fix.get("score_after")
    line = (f"[bold]Score {run['score']}%[/]" if run.get("score") is not None else "[bold]No score yet[/]") \
        + (f" → [bold green]{after}%[/]" if after is not None else "")
    if fix.get("likely_equivalent"):
        line += f"  ·  adjusted {fix['adjusted_score_after']}% ({fix['likely_equivalent']} likely equivalent)"
    if run.get("security_total"):
        sec = fix.get("security") or {}
        line += (f"\n[bold yellow]🛡 Security score {run['security_score']}%[/]"
                 + (f" → [bold green]{sec['score_after']}%[/]" if sec.get("score_after") is not None else "")
                 + f" ({run['security_caught']}/{run['security_total']} security bugs caught)")
    detail = (f"{run['caught']} caught · {run['missed']} missed · {run['timeouts']} timeout · {run['total']} mutants"
              + (f" ({run['smart']} 🧠 AI)" if run.get("smart") else "")
              + (f" · {run['skipped']} skipped (budget)" if run.get("skipped") else "")
              + (f" · {run['uncompiled']} didn't compile (not counted)" if run.get("uncompiled") else "")
              + "".join(f" · {part}" for part in excluded_lines(run))
              + f" · judged in {run['run_ms'] / 1000:.1f}s")
    if fix.get("rescore_skipped"):
        detail += "\n⏱ re-score skipped (budget)"
    if fix.get("first_verified_ms") is not None:
        detail += f"\nfirst verified test at {fix['first_verified_ms'] / 1000:.1f}s (complete run: {out.get('total_ms', 0) / 1000:.1f}s)"
    if fix.get("swarm"):
        sw, ph = fix["swarm"], fix["phases"]
        detail += (f"\n🐝 swarm {sw['agents']} × {sw['bugs']} bugs = {sw['attempts']} attempts in {sw['wall_ms'] / 1000:.1f}s"
                   f" (parallel fan-out: {sw['sum_call_ms'] / 1000:.1f}s of summed call time in {sw['wall_ms'] / 1000:.1f}s)"
                   f" · {sum(1 for r in fix['results'] if r['verified'])} verified tests"
                   f" · explain {ph['explain_ms'] / 1000:.1f}s · re-score {ph['rescore_ms'] / 1000:.1f}s")
        if sw.get("fallback_note"):
            detail += f"\n⚡ {sw['fallback_note']}"
    if fix.get("ai_error"):
        detail += f"\n[red]⚠ {fix['ai_error']}[/]"
    quarantined = out.get("baseline_failures") or []
    if quarantined:
        detail += (f"\n[yellow]⚠ {len(quarantined)} test(s) failed before Blitz ran — quarantined "
                   f"(excluded from judging): {', '.join(quarantined)[:300]}[/]")
    status = out.get("status") or "completed"
    title = "Blitz" if status == "completed" else "Blitz — incomplete (budget expired)"
    console.print(Panel(f"{line}\n[dim]{detail}[/]", title=title,
                        border_style="cyan" if status == "completed" else "yellow"))
    if status == "incomplete":
        b, d = out.get("budget") or {}, out.get("deferred") or {}
        secs = f"{b.get('seconds')}s " if b.get("seconds") else ""
        verified = [r for r in fix.get("results", []) if r.get("verified")]
        msg = (f"⏱ Incomplete: the {secs}budget ran out during {b.get('stage') or 'the run'}. "
               f"Tested {run.get('tested', 0)} mutants, deferred {d.get('mutants', run.get('deferred', 0))} · "
               f"{len(verified)} verified test(s), {d.get('bugs', fix.get('deferred', 0))} bug(s) deferred")
        console.print(Panel(msg, border_style="yellow"))
        for r in verified:
            console.print(f"  [green]✓ verified[/] {r.get('file') or ''}:{r['line']} — {(r.get('reason') or '')[:90]}")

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


def _parse_lines(values):
    out = set()
    for v in values or []:
        rel, _, line = v.rpartition(":")
        if rel and line.isdigit():
            out.add((rel.replace("\\", "/"), int(line)))
    return out or None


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
                              emit=view, keep=write, only_lines=_parse_lines(args.line),
                              security=args.security, end_to_end_budget=getattr(args, "budget_seconds", None) or None,
                              fast=bool(getattr(args, "fast", False)),
                              regression_pass=bool(getattr(args, "regression_pass", False)))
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
                    n = (text.count("def test_") + len(re.findall(r"\b(?:test|it)\(\s*['\"`]", text))
                         + len(re.findall(r"#\[test\]", text)))
                    console.print(f"[bold]{rel}[/] ({n} tests)")
                ok = args.yes or (sys.stdin.isatty() and console.input("Write these files into the project? [y/N] ").strip().lower() in ("y", "yes"))
                if ok:
                    written = project.write_tests(out["fix"]["results"])
                    console.print(f"[green]✓ wrote {', '.join(written)}[/]")
                else:
                    console.print("[dim]Not written (use --yes to skip the question).[/]")
    finally:
        if project:
            project.cleanup()
    if args.min_score is not None:
        score = out["run"].get("score")
        if score is None or out.get("status") == "incomplete":
            console.print(f"[red bold]✗ incomplete run cannot pass --min-score {args.min_score}%[/]")
            return 1
        if score < args.min_score:
            console.print(f"[red bold]✗ score {score}% is below --min-score {args.min_score}%[/]")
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


def cmd_check(args):
    """Compact, agent-friendly check: score + missed mutants as plain lines (or JSON)."""
    try:
        out = run_project(Path(args.path), diff_ref=args.diff, smart=bool(args.smart and ai.is_enabled()),
                          max_files=args.max_files, max_mutants_per_file=args.max_mutants,
                          budget_seconds=args.budget, include=args.include, security=args.security)
    except ProjectError as exc:
        console.print(f"[red]✗[/] {exc}")
        return 2
    run = out["run"]
    missed = [m for m in out["mutants"] if m["status"] == "missed"]
    if args.json_out:
        print(json.dumps({"score": run["score"], "caught": run["caught"], "missed": run["missed"],
                          "security_score": run.get("security_score"),
                          "total": run["total"], "missed_mutants": [
                              {k: m.get(k) for k in ("id", "file", "line", "before", "after", "why", "smart",
                                                     "security", "kind", "impact")}
                              for m in missed]}))
    else:
        print(f"Blitz mutation score {run['score']}% ({run['caught']}/{run['total']} planted bugs caught)")
        if run.get("security_total"):
            print(f"Security score {run['security_score']}% ({run['security_caught']}/{run['security_total']} "
                  "security bugs caught)")
        for m in missed:
            tag = f"  🛡 {m.get('impact')}" if m.get("security") else ""
            print(f"  missed #{m['id']} {m['file']}:{m['line']}  {m['before'].strip()}  ->  {m['after'].strip()}{tag}")
    return 1 if args.min_score is not None and run["score"] < args.min_score else 0


def cmd_mcp(args):
    try:
        from blitz_mcp.server import main as serve_mcp
    except ImportError:
        print("The MCP server needs the `mcp` package: pip install 'blitz-tests[mcp]'", file=sys.stderr)
        return 2
    serve_mcp()
    return 0


def cmd_hook(args):
    from blitz import agents
    result = agents.claude_stop_hook(sys.stdin.read(), Path.cwd(), threshold=args.threshold, log=args.log)
    if result:
        print(json.dumps(result))
    return 0  # never fail the agent because of the hook itself


def cmd_agents(args):
    from blitz import agents
    root = Path(args.root).resolve()
    try:
        changes = agents.plan(args.agent, root, command=args.server_command, hook=args.hook, threshold=args.threshold,
                              env_file=args.env_file)
    except ValueError as exc:
        console.print(f"[red]✗[/] {exc}")
        return 2
    patch = agents.diff(root, changes)
    if not patch:
        console.print(f"[green]✓[/] {args.agent}: already set up in {root}")
        return 0
    console.print(f"[bold]Blitz → {args.agent}[/] will change these files in {root}:\n")
    console.print(patch, markup=False, highlight=False)
    if not args.yes:
        if not sys.stdin.isatty():
            console.print("[yellow]Not a terminal: re-run with --yes to write these changes.[/]")
            return 1
        if input("Write these changes? [y/N] ").strip().lower() not in ("y", "yes"):
            console.print("Nothing written.")
            return 1
    written = agents.write(root, changes)
    console.print(f"[green]✓[/] wrote {', '.join(written)}")
    tips = {
        "claude": "Restart Claude Code in this folder and approve the 'blitz' MCP server; then try /blitz.",
        "codex": "Codex loads .codex/config.toml for trusted projects; run `codex` here and check /mcp.",
        "opencode": "Run `opencode` here; the blitz tools appear under MCP.",
        "cursor": "Open the folder in Cursor and enable 'blitz' under Settings → MCP.",
    }
    console.print(tips[args.agent] + " The key is read from FIREWORKS_API_KEY, ./.env or ~/.blitz/.env.")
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
        p.add_argument("--ultrafast", action="store_true", help="request the explicit Ultra-fast router id (403 on Nexus-only plans -> falls back to auto)")
        p.add_argument("--json", metavar="FILE", help="write the full result as JSON")
        p.add_argument("--html", metavar="FILE", help="write a standalone HTML report")
        p.add_argument("--max-files", type=int, default=DEFAULT_MAX_FILES)
        p.add_argument("--max-mutants", type=int, default=DEFAULT_MAX_MUTANTS_PER_FILE, help="per file")
        p.add_argument("--include", nargs="*", metavar="GLOB", help="only these source files (globs)")
        p.add_argument("--line", action="append", metavar="FILE:LINE", default=None,
                       help="fix only the missed mutants on this line (repeatable; editor integrations)")
        p.add_argument("--budget", type=int, default=DEFAULT_BUDGET_SECONDS, help="seconds for judging mutants")
        p.add_argument("--budget-seconds", type=int, default=None, metavar="N",
                       help="end-to-end budget in seconds (setup, baseline, mutation, AI fix). When it runs out "
                            "the result is marked incomplete: tested and deferred counts + verified tests so far")
        p.add_argument("--fast", action="store_true",
                       help="PR fast path: the first verified test per bug wins immediately; skip equivalence checks")
        p.add_argument("--regression-pass", action="store_true",
                       help="hybrid fast path: one one-shot regression test pass first (published as soon as it is "
                            "verified), the swarm continues concurrently")
        p.add_argument("--baseline-timeout", type=int, default=DEFAULT_BASELINE_TIMEOUT)
        p.add_argument("--min-score", type=int, default=None, help="exit 1 if the mutation score is below this")
        p.add_argument("--all", action="store_true", help="list every mutant, not just missed ones")
        p.add_argument("-q", "--quiet", action="store_true")
        p.add_argument("--sandbox", choices=["off", "docker", "auto"], default=None,
                       help="run every test in a throwaway Docker container (no network, read-only, limits)")
        p.add_argument("--security", action="store_true",
                       help="🛡 also plant security bugs (auth, validation, money, idempotency, lockout, "
                            "secret leaks) and report a separate Security score")

    p_run = sub.add_parser("run", help="judge a project's tests (optionally --fix)")
    run_args(p_run)
    p_run.add_argument("--fix", action="store_true", help="write + verify missing tests with the AI swarm (not written to disk)")
    p_fix = sub.add_parser("fix", help="run + write the verified tests into the project")
    run_args(p_fix)
    p_fix.add_argument("--yes", "-y", action="store_true", help="don't ask before writing files")
    p_serve = sub.add_parser("serve", help="start the web UI")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    p_check = sub.add_parser("check", help="compact score + missed mutants (for agents and hooks)")
    p_check.add_argument("path", nargs="?", default=".")
    p_check.add_argument("--diff", nargs="?", const="auto", default=None, metavar="REF")
    p_check.add_argument("--smart", action=argparse.BooleanOptionalAction, default=False)
    p_check.add_argument("--max-files", type=int, default=10)
    p_check.add_argument("--max-mutants", type=int, default=DEFAULT_MAX_MUTANTS_PER_FILE)
    p_check.add_argument("--budget", type=int, default=600)
    p_check.add_argument("--min-score", type=int, default=None)
    p_check.add_argument("--json", dest="json_out", action="store_true")
    p_check.add_argument("--include", nargs="*", metavar="GLOB", help="only these source files (globs)")
    p_check.add_argument("--sandbox", choices=["off", "docker", "auto"], default=None)
    p_check.add_argument("--security", action="store_true", help="🛡 also plant security bugs")
    sub.add_parser("mcp", help="MCP server for coding agents (stdio)")
    p_hook = sub.add_parser("hook", help="agent hooks (reads the hook JSON on stdin)")
    p_hook.add_argument("event", choices=["claude-stop"])
    p_hook.add_argument("--threshold", type=int, default=80)
    p_hook.add_argument("--log", default=None, help="append each decision as a JSON line to this file")
    p_agents = sub.add_parser("agents", help="register Blitz with a coding agent")
    agents_sub = p_agents.add_subparsers(dest="agents_command", required=True)
    p_install = agents_sub.add_parser("install", help="write project config for claude|codex|opencode|cursor")
    p_install.add_argument("agent", choices=["claude", "codex", "opencode", "cursor"])
    p_install.add_argument("--root", default=".", help="project folder (default: .)")
    p_install.add_argument("--hook", action="store_true", help="claude: also add the Stop hook")
    p_install.add_argument("--threshold", type=int, default=80, help="hook: block below this score")
    p_install.add_argument("--command", dest="server_command", default=None, help="command that starts Blitz (default: this blitz)")
    p_install.add_argument("--env-file", default=None,
                           help="dotenv file the server reads FIREWORKS_API_KEY from (only the path is stored)")
    p_install.add_argument("--yes", "-y", action="store_true", help="write without asking")
    p_badge = sub.add_parser("badge", help="shields.io endpoint JSON from a --json result")
    p_badge.add_argument("json")
    p_badge.add_argument("--out", default="blitz-badge.json")
    p_badge.add_argument("--use", choices=["before", "after"], default="before")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if getattr(args, "sandbox", None):
        from blitz import sandbox
        try:
            sandbox.configure(args.sandbox)
        except sandbox.SandboxError as exc:
            console.print(f"[red]✗[/] {exc}")
            return 2
        if args.command in ("run", "fix", "check") and not getattr(args, "quiet", False) and not getattr(args, "json_out", False):
            st = sandbox.status()
            console.print("[green]🔒 sandboxed[/] (Docker: no network, read-only, limits)" if st["sandboxed"]
                          else "[yellow]⚠ not sandboxed[/]: Docker isn't available")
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
    if args.command == "check":
        return cmd_check(args)
    if args.command == "mcp":
        return cmd_mcp(args)
    if args.command == "hook":
        return cmd_hook(args)
    if args.command == "agents":
        return cmd_agents(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
