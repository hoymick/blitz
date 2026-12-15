# Blitz inside your coding agent

## Summary

```bash
.venv/bin/pip install -e ".[mcp]"
blitz agents install claude --hook     # or codex | opencode | cursor; shows the diff, asks first
```

Your agent can then call `blitz_check` (score + missed bugs), `blitz_explain` (a breaking input)
and `blitz_fix` (verified tests, optionally written into the project). The Claude Code Stop
hook runs `blitz hook claude-stop`. It checks only the changed lines, with AST mutants and no
AI, and blocks the agent once if the score is under the threshold. Full setup for every agent:
[docs/agents.md](agents.md).

A real recorded run is in [examples/agent-demo/RUN.md](../examples/agent-demo/RUN.md). Claude is
asked for a loyalty discount with "just one quick happy-path test". The hook stops it at
**40%** (4/10) on the changed lines (a small shop project written for the demo). Claude calls `blitz_fix`, and finishes at **90%** (100%
adjusted: the survivor is an equivalent default value), with 13 tests passing.

Coding agents write tests that go green. Blitz tells them whether those tests would actually
catch a bug, and gives them verified tests for the ones that wouldn't. It runs as an
**MCP server** (`blitz mcp`, stdio), so Claude Code, Codex, OpenCode and Cursor can call it
themselves.

## Install

```bash
pip install "blitz-tests[mcp]"        # or, from this repo: .venv/bin/pip install -e ".[mcp]"
```

Blitz needs `FIREWORKS_API_KEY` for the AI parts (smart mutants, writing tests). Plain mutation
testing works without it. The server looks for the key in this order:

1. the `FIREWORKS_API_KEY` environment variable of the agent,
2. a dotenv file named by `BLITZ_ENV_FILE` (`blitz agents install … --env-file PATH` stores
   only that **path** in the agent config, never the key),
3. `.env` in the project folder (or a parent folder),
4. `~/.blitz/.env`.

User code (your tests, the mutants) always runs with a stripped environment. It never sees
the key, `GITHUB_TOKEN` or other secrets.

## Register it with your agent

Run this in your project folder. Blitz shows the diff and asks before writing anything; pass
`--yes` to skip the question.

| Agent | Command | Writes |
|---|---|---|
| Claude Code | `blitz agents install claude [--hook]` | `.mcp.json`, `.claude/skills/blitz/SKILL.md`, (`.claude/settings.json` with `--hook`) |
| Codex | `blitz agents install codex` | `.codex/config.toml` (`[mcp_servers.blitz]`, `tool_timeout_sec = 900`) |
| OpenCode | `blitz agents install opencode` | `opencode.json` (`mcp.servers.blitz`, type `local`) |
| Cursor | `blitz agents install cursor` | `.cursor/mcp.json` |

Existing config is merged, not replaced, and installing twice changes nothing. The server
command is the absolute path of the `blitz` you ran, so the agent doesn't need your venv on
`PATH`. Use `--command blitz` if you'd rather commit a portable config.

What you'd write by hand (Claude Code, `.mcp.json`):

```json
{
  "mcpServers": {
    "blitz": { "command": "blitz", "args": ["mcp"] }
  }
}
```

Codex (`.codex/config.toml`; project config only applies to trusted projects):

```toml
[mcp_servers.blitz]
command = "blitz"
args = ["mcp"]
env_vars = ["FIREWORKS_API_KEY"]
startup_timeout_sec = 30
tool_timeout_sec = 900   # mutation runs take minutes, not seconds
```

Claude Code asks you to approve project MCP servers the first time. Approve `blitz`.

## The tools

| Tool | Arguments | Returns |
|---|---|---|
| `blitz_check` | `path="."`, `diff_ref=null` (`"HEAD"` = only your uncommitted changes), `smart=true`, `max_files=5`, `max_mutants=25`, `budget_seconds=600` | score, caught/missed/timeouts, **missed mutants** (`id`, file, line, `before → after`, why), wall-clock, models used |
| `blitz_fix` | `path="."`, `diff_ref=null`, `swarm=3`, `write=false`, `max_files=5`, `budget_seconds=600` | score before → after (and adjusted), per-bug breaking input, verified test files (path + code), files written if `write=true` |
| `blitz_explain` | `mutant_id`, `path=null` (default: last check) | the change, why the tests miss it, a **breaking input** run on original vs bug, a verified test, or an equivalence verdict |

Long runs send MCP **progress notifications** (venv, baseline, "Judged 15/40 mutants", each
verified test). Every call has a time budget. Errors (no tests, failing baseline, bad path)
come back as tool errors the agent can read, not crashes.

Every test from `blitz_fix` / `blitz_explain` has been **run**: it passes on your code and
fails on the planted bug. Tests that inspect source or bytecode, or monkeypatch built-ins or
the code under test, are rejected.

## Claude Code: Stop hook and /blitz

`blitz agents install claude --hook` adds a **Stop hook**:

```json
{
  "hooks": {
    "Stop": [
      { "hooks": [ { "type": "command", "command": "/path/to/blitz hook claude-stop --threshold 80", "timeout": 600 } ] }
    ]
  }
}
```

When Claude is about to finish, the hook does the following:

1. It looks at the Python/JS/TS lines changed vs `HEAD`, including new untracked files. With no
   changes, it does nothing.
2. It mutation-tests only those lines with plain AST mutants. That means **no AI calls**, so
   the hook is fast and free.
3. If the score is below the threshold, it **blocks the stop** with
   `{"decision": "block", "reason": …}`. The reason lists each bug the tests miss
   (`#7 src/shop/cart.py:14  years >= 3 → years > 3`) and tells Claude to call `blitz_fix`.
4. It blocks at most once per stop (`stop_hook_active`), so it can never loop. If Blitz
   can't run (e.g. the baseline fails), Claude gets a note and stops normally.

The **/blitz** skill (`.claude/skills/blitz/SKILL.md`) runs check → explain → fix → re-check on
demand.

Run the same check yourself with `blitz check --diff HEAD`. It prints one line per missed
mutant; add `--json` for machine-readable output and `--min-score 80` to exit 1 below 80%.

## A real run

[`examples/agent-demo/`](../examples/agent-demo/) holds a recorded Claude Code session.
Claude adds a loyalty discount with a quick test, the Blitz hook stops it with the bugs that
test misses, and Claude calls `blitz_fix`. See [RUN.md](../examples/agent-demo/RUN.md) for
the transcript and numbers.
