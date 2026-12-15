"""Blitz MCP server (stdio): lets coding agents mutation-test their own tests.

Run with `blitz mcp` (or `python -m blitz_mcp.server`). Register it in an agent with
`blitz agents install claude|codex|opencode|cursor`.

Tools
- blitz_check   score + the planted bugs the tests miss
- blitz_fix     verified tests for those bugs (optionally written into the project)
- blitz_explain breaking input + why the tests miss one bug

Blitz runs in a worker thread; its events are turned into MCP progress
notifications. Nothing is printed to stdout (stdout is the protocol wire).
"""

import asyncio
import logging
import queue
from typing import Annotated, Any

from pydantic import Field

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from blitz_mcp import tools

log = logging.getLogger("blitz.mcp")

mcp = MCPServer(
    "blitz",
    instructions=(
        "Blitz mutation-tests a Python project: it plants small bugs and checks whether the tests "
        "catch them. Use blitz_check after writing or changing tests (pass diff_ref='HEAD' to test only "
        "your uncommitted changes), blitz_explain for one missed bug, and blitz_fix to get tests that "
        "are verified to pass on the real code and fail on the bug."
    ),
)


def _describe(ev):
    t = ev.get("type")
    if t == "status":
        return ev.get("message")
    if t == "baseline":
        return f"Baseline: {ev.get('tests_passed')} tests passed in {ev.get('ms', 0) / 1000:.1f}s"
    if t == "start":
        return f"Judging {ev.get('total')} mutants…"
    if t == "fix_start":
        return f"Writing tests for {ev.get('missed')} missed mutants (swarm {ev.get('swarm')})…"
    if t == "result":
        r = ev.get("result") or {}
        return f"Mutant #{r.get('id')}: {'verified test' if r.get('verified') else 'no verified test'}"
    return None


async def _run_with_progress(ctx, fn, **kwargs):
    """Run a blocking Blitz call in a thread; forward its events as progress notifications."""
    events = queue.Queue()
    counts = {"mutant": 0, "total": None}

    def emit(ev):
        events.put(ev)

    task = asyncio.ensure_future(asyncio.to_thread(fn, emit=emit, **kwargs))
    step = 0
    while True:
        done = task.done()
        while True:
            try:
                ev = events.get_nowait()
            except queue.Empty:
                break
            if ev.get("type") == "start":
                counts["total"] = ev.get("total")
            if ev.get("type") == "mutant":
                counts["mutant"] += 1
                if counts["mutant"] % 5 and counts["mutant"] != counts["total"]:
                    continue
                msg = f"Judged {counts['mutant']}/{counts['total'] or '?'} mutants"
            else:
                msg = _describe(ev)
            if msg:
                step += 1
                try:
                    await ctx.report_progress(step, message=msg)
                except Exception:  # noqa: BLE001 - progress is best effort
                    log.debug("progress notification failed", exc_info=True)
        if done:
            break
        await asyncio.sleep(0.25)
    try:
        return task.result()
    except tools.ToolError as exc:
        raise ToolError(str(exc)) from exc  # shown to the agent as-is


@mcp.tool()
async def blitz_check(
    ctx: Context,
    path: Annotated[str, Field(description="Project folder (pytest project).")] = ".",
    diff_ref: Annotated[str | None, Field(
        description="Only mutate lines changed vs this git ref, e.g. 'HEAD' for uncommitted changes.")] = None,
    smart: Annotated[bool, Field(description="Also ask Nexus Auto for realistic 'smart' mutants.")] = True,
    max_files: Annotated[int, Field(ge=1, le=50, description="Max source files to mutate.")] = 5,
    max_mutants: Annotated[int, Field(ge=1, le=100, description="Max mutants per file (sampled).")] = 25,
    budget_seconds: Annotated[int, Field(ge=30, le=3600, description="Time budget for judging.")] = 600,
) -> dict[str, Any]:
    """Mutation-test the project's tests. Returns the score and the planted bugs the tests MISS
    (file, line, change, mutant id). Use the ids with blitz_explain."""
    return await _run_with_progress(ctx, tools.check, path=path, diff_ref=diff_ref, smart=smart,
                                    max_files=max_files, max_mutants=max_mutants,
                                    budget_seconds=budget_seconds)


@mcp.tool()
async def blitz_fix(
    ctx: Context,
    path: Annotated[str, Field(description="Project folder (pytest project).")] = ".",
    diff_ref: Annotated[str | None, Field(
        description="Only mutate lines changed vs this git ref, e.g. 'HEAD'.")] = None,
    swarm: Annotated[int, Field(ge=1, le=8, description="Parallel AI agents per missed mutant.")] = 3,
    write: Annotated[bool, Field(
        description="Write the verified tests into the project's tests folder.")] = False,
    max_files: Annotated[int, Field(ge=1, le=50, description="Max source files to mutate.")] = 5,
    budget_seconds: Annotated[int, Field(ge=30, le=3600, description="Time budget for judging.")] = 600,
) -> dict[str, Any]:
    """Write tests for every missed mutant. Each test is verified: passes on the real code, fails
    on the bug. Returns score before/after, per-bug breaking inputs and the test files."""
    return await _run_with_progress(ctx, tools.fix, path=path, diff_ref=diff_ref, swarm=swarm,
                                    write=write, max_files=max_files, budget_seconds=budget_seconds)


@mcp.tool()
async def blitz_explain(
    ctx: Context,
    mutant_id: Annotated[int, Field(description="Mutant id from blitz_check's missed_mutants.")],
    path: Annotated[str | None, Field(
        description="Project folder of that blitz_check (default: the most recent one).")] = None,
) -> dict[str, Any]:
    """Explain one missed mutant: a concrete breaking input (run on original vs bug), why the
    tests miss it, and a verified test that catches it."""
    return await _run_with_progress(ctx, tools.explain, mutant_id=mutant_id, path=path)


def main():
    logging.basicConfig(level=logging.WARNING)  # stderr; stdout is the MCP wire
    mcp.run()


if __name__ == "__main__":
    main()
