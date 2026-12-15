"""Register Blitz with coding agents, and the Claude Code Stop hook.

`blitz agents install claude|codex|opencode|cursor` writes project-level config that
registers the `blitz mcp` server (plus, for Claude Code, a /blitz skill and an
optional Stop hook). It shows a diff and asks before writing anything.

The configs never contain the Fireworks key: the server reads FIREWORKS_API_KEY
from the agent's environment, a `.env` in the project, or `~/.blitz/.env`.
"""

import difflib
import json
import shutil
import sys
from pathlib import Path

AGENTS = ("claude", "codex", "opencode", "cursor")
SERVER_NAME = "blitz"
DEFAULT_THRESHOLD = 80
HOOK_TIMEOUT_SECONDS = 600

SKILL = """\
---
name: blitz
description: Mutation-test the tests you just wrote or changed with Blitz, and add verified tests for the bugs they miss. Use after writing or changing code and tests, before saying a task is done, or when asked to "run blitz".
---

# /blitz — check the tests, then close the gaps

1. Call the `blitz_check` MCP tool with `diff_ref: "HEAD"` (only the lines you changed) and
   `path` = the project root. It plants small bugs and reports the ones your tests MISS.
2. If `missed_mutants` is empty, say so and stop.
3. For anything unclear, call `blitz_explain` with the mutant id: it returns a concrete
   breaking input (run on the real code vs the bug) and a verified test.
4. Call `blitz_fix` with `diff_ref: "HEAD"` and `write: true`. Every test it writes passes on the
   real code and fails on the bug. Read the written tests; keep them if they read like tests a
   person would write, rename or tidy them if needed.
5. Run the project's test suite, then `blitz_check` again and report the score before → after.

If a missed mutant is "likely equivalent" (no input can tell it apart), say so instead of
forcing a test.
"""


def blitz_command():
    """Absolute path of this `blitz` executable, so agents don't depend on PATH/venv activation."""
    exe = Path(sys.executable).parent / ("blitz.exe" if sys.platform == "win32" else "blitz")
    if exe.exists():
        return str(exe)
    return shutil.which("blitz") or "blitz"


def _load_json(path):
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return {}
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} isn't plain JSON (comments?): add the snippet by hand:\n") from exc


def _dump_json(data):
    return json.dumps(data, indent=2) + "\n"


def plan(agent, root, command=None, hook=False, threshold=DEFAULT_THRESHOLD, env_file=None):
    """{relative path: new text} for one agent. Existing config is merged, not replaced.

    `env_file`: a dotenv file the server loads FIREWORKS_API_KEY from (BLITZ_ENV_FILE); the
    config stores only that path, never the key.
    """
    root = Path(root)
    cmd = command or blitz_command()
    env = {"BLITZ_ENV_FILE": str(Path(env_file).expanduser().resolve())} if env_file else None
    changes = {}
    if agent in ("claude", "cursor"):
        rel = ".mcp.json" if agent == "claude" else ".cursor/mcp.json"
        data = _load_json(root / rel)
        entry = {"command": cmd, "args": ["mcp"], **({"env": env} if env else {})}
        if agent == "cursor":
            entry = {"type": "stdio", **entry}
        data.setdefault("mcpServers", {})[SERVER_NAME] = entry
        changes[rel] = _dump_json(data)
    if agent == "claude":
        changes[".claude/skills/blitz/SKILL.md"] = SKILL
        if hook:
            rel = ".claude/settings.json"
            data = _load_json(root / rel)
            hook_cmd = f"{cmd} hook claude-stop --threshold {int(threshold)}"
            stop = data.setdefault("hooks", {}).setdefault("Stop", [])
            stop[:] = [g for g in stop if not any("hook claude-stop" in h.get("command", "")
                                                  for h in g.get("hooks", []))]
            stop.append({"hooks": [{"type": "command", "command": hook_cmd, "timeout": HOOK_TIMEOUT_SECONDS}]})
            changes[rel] = _dump_json(data)
    elif agent == "codex":
        rel = ".codex/config.toml"
        path = root / rel
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        block = (f"[mcp_servers.{SERVER_NAME}]\n"
                 f"command = {json.dumps(cmd)}\n"
                 'args = ["mcp"]\n'
                 'env_vars = ["FIREWORKS_API_KEY"]\n'
                 "startup_timeout_sec = 30\n"
                 "tool_timeout_sec = 900   # mutation runs take minutes, not seconds\n"
                 + (f"\n[mcp_servers.{SERVER_NAME}.env]\nBLITZ_ENV_FILE = {json.dumps(env['BLITZ_ENV_FILE'])}\n"
                    if env else ""))
        if f"[mcp_servers.{SERVER_NAME}]" in text:
            start = text.index(f"[mcp_servers.{SERVER_NAME}]")
            nxt = start
            while True:  # skip our own sub-tables like [mcp_servers.blitz.env]
                nxt = text.find("\n[", nxt + 1)
                if nxt == -1 or not text.startswith(f"\n[mcp_servers.{SERVER_NAME}.", nxt):
                    break
            text = text[:start] + block + (text[nxt + 1:] if nxt != -1 else "")
        else:
            text = (text.rstrip() + "\n\n" if text.strip() else "") + block
        changes[rel] = text
    elif agent == "opencode":
        rel = next((r for r in ("opencode.json", "opencode.jsonc") if (root / r).exists()), "opencode.json")
        data = _load_json(root / rel)
        data.setdefault("$schema", "https://opencode.ai/config.json")
        data.setdefault("mcp", {}).setdefault("servers", {})[SERVER_NAME] = {
            "type": "local", "command": [cmd, "mcp"], **({"environment": env} if env else {})}
        changes[rel] = _dump_json(data)
    elif agent not in ("claude", "cursor"):
        raise ValueError(f"unknown agent {agent!r}; choose from {', '.join(AGENTS)}")
    return changes


def diff(root, changes):
    out = []
    for rel, new in changes.items():
        path = Path(root) / rel
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        if old == new:
            continue
        out.extend(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                        f"a/{rel}" if old else "/dev/null", f"b/{rel}"))
    return "".join(out)


def write(root, changes):
    written = []
    for rel, new in changes.items():
        path = Path(root) / rel
        if path.exists() and path.read_text(encoding="utf-8") == new:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(new, encoding="utf-8")
        written.append(rel)
    return written


# --- Claude Code Stop hook -------------------------------------------------------------

def _hook_reason(out, threshold):
    run = out["run"]
    lines = [f"Blitz: your tests catch {run['caught']}/{run['total']} planted bugs on the lines you changed "
             f"(mutation score {run['score']}%, threshold {threshold}%). These bugs would get past them:"]
    missed = [m for m in out["mutants"] if m["status"] == "missed"]
    for m in missed[:10]:
        lines.append(f"  - #{m['id']} {m['file']}:{m['line']}  {m['before'].strip()}  →  {m['after'].strip()}")
    if len(missed) > 10:
        lines.append(f"  … and {len(missed) - 10} more")
    lines.append("Add tests that fail on these changes (call the blitz_fix MCP tool with diff_ref='HEAD' and "
                 "write=true to get verified ones), run the tests, then finish. If a mutant can't change "
                 "behaviour (equivalent), say so.")
    return "\n".join(lines)


def claude_stop_hook(stdin_text, cwd, threshold=DEFAULT_THRESHOLD, run=None, log=None):
    """Like `_claude_stop_hook`, and appends each decision to `log` (JSON lines) if given."""
    import time as _time
    started = _time.time()
    info = {}
    result = _claude_stop_hook(stdin_text, cwd, threshold, run, info)
    if log:
        entry = {"at": _time.strftime("%Y-%m-%dT%H:%M:%S"), "seconds": round(_time.time() - started, 1),
                 "threshold": threshold, **info,
                 "decision": (result or {}).get("decision") or ("note" if result else "allow"),
                 "reason": (result or {}).get("reason")}
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
    return result


def _claude_stop_hook(stdin_text, cwd, threshold, run, info):
    """Return the JSON to print (or None to let Claude stop).

    Blocks at most once per stop (`stop_hook_active`), only when Python lines changed vs HEAD,
    and only when the mutation score on those lines is below `threshold`. Plain AST mutants:
    no AI calls, so it's fast and free.
    """
    from blitz.project import ProjectError, changed_lines, run_project

    try:
        payload = json.loads(stdin_text or "{}")
    except json.JSONDecodeError:
        payload = {}
    if payload.get("stop_hook_active"):
        info["skipped"] = "stop_hook_active"
        return None
    root = Path(payload.get("cwd") or cwd)
    try:
        from blitz.js_project import JS_DIFF_PATTERNS
        changed, _ = changed_lines(root, "HEAD", ("*.py", *JS_DIFF_PATTERNS))
    except ProjectError:
        return None  # not a git repo / no HEAD yet
    if not changed:
        return None
    run = run or run_project
    try:
        out = run(root, diff_ref="HEAD", smart=False, fix=False, max_files=10, budget_seconds=300)
    except ProjectError as exc:
        msg = str(exc)
        if "No mutants" in msg:
            return None
        return {"hookSpecificOutput": {"hookEventName": "Stop",
                                       "additionalContext": f"Blitz couldn't check the tests: {msg[:500]}"}}
    info.update(score=out["run"]["score"], caught=out["run"]["caught"], total=out["run"]["total"],
                missed=[f"{m['file']}:{m['line']} {m['before'].strip()} -> {m['after'].strip()}"
                        for m in out["mutants"] if m["status"] == "missed"])
    if not out["run"]["total"] or out["run"]["score"] >= threshold or not out["run"]["missed"]:
        return None
    return {"decision": "block", "reason": _hook_reason(out, threshold)}
