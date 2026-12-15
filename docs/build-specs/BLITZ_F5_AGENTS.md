# Blitz — Feature: Blitz for coding agents (MCP server + Claude Code hook)

Goal: coding agents (Claude Code, Codex, OpenCode, Cursor) can call Blitz themselves to
check the tests they wrote and get verified missing tests back. Keep everything working.

## A. MCP server (commit: "Agents: Blitz MCP server")
1. Read the current MCP Python SDK docs; implement `blitz_mcp/server.py` (stdio transport),
   runnable as `blitz mcp`.
2. Tools (clear JSON schemas, concise outputs sized for agents):
   - `blitz_check(path=".", diff_ref=null, smart=true, max_files=5)` → score, missed
     mutants (file, line, before→after, reason), equivalent ones, wall-clock, models used.
   - `blitz_fix(path=".", diff_ref=null, swarm=3, write=false)` → verified tests (code +
     target file); if write=true, writes them into the project tests folder.
   - `blitz_explain(mutant_id)` → breaking input + why the tests missed it.
3. Long runs: stream progress notifications; enforce time budgets; never expose env
   secrets to user-code subprocesses.
4. Tests for the server tools in tests/.

## B. Agent integrations (commit: "Agents: Claude Code/Codex/OpenCode setup")
1. `blitz agents install claude|codex|opencode|cursor` writes the right config to register
   the MCP server for that tool (project-level config; show the diff and ask before
   writing; `--yes` to skip).
2. Claude Code: also provide an optional hook (Stop or PostToolUse after test edits) that
   runs `blitz check --diff HEAD` and, if score < threshold, tells the agent which bugs its
   tests miss so it fixes them before finishing. Plus a slash command / skill file
   "/blitz" that runs check → fix.
3. Document all of it in docs/agents.md with copy-paste setup.

## C. Demo: agent closes its own test gaps (commit: "Agents: demo")
1. `examples/agent-demo/`: a small task (e.g. "add a loyalty discount to cart_total").
2. Script + instructions to record: the agent implements it with a quick test → Blitz hook
   reports 3 missed bugs → agent calls blitz_fix → score 40% → 100%. Save the real
   transcript/output to examples/agent-demo/RUN.md (real run, not invented).
3. Landing page: section "Works inside your coding agent" with the MCP tool list, the
   install command, and the real before/after from RUN.md.
