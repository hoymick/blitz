# Agent demo: a coding agent closes its own test gaps

A tiny shop project (`project/`) and a task for a coding agent (`TASK.md`): add a loyalty
discount to `cart_total`, with "just one quick happy-path test".

`record.sh` records a **real** Claude Code session (`claude -p`, stream-json) on a fresh copy of
the project. Blitz is registered with `blitz agents install claude --hook` (MCP server, `/blitz`
skill, Stop hook with a 100% threshold on the changed lines):

```bash
.venv/bin/pip install -e ".[mcp]"
examples/agent-demo/record.sh        # needs `claude` on PATH and FIREWORKS_API_KEY in ./.env
```

Results:

- [RUN.md](RUN.md): the hook stops Claude at **40%** on the changed lines. Claude calls
  `blitz_fix`, which writes 6 verified tests. The end score is **90%**, and 100% adjusted: the
  only survivor is an equivalent default value. Raw transcript: `transcript.jsonl`.
- [RUN-equivalent.md](RUN-equivalent.md): an earlier run with the plainer task "add a quick test
  for it". Claude wrote thorough tests itself (86%). The hook still blocked once. Claude used
  `blitz_explain`, saw that the one survivor is equivalent, and explained why instead of gaming a
  test.

The Fireworks key never enters Claude's environment: only the Blitz MCP server loads it, from the
file named by `BLITZ_ENV_FILE`. Claude Code's run was billed to the recording machine's Claude
plan (the transcript's `total_cost_usd` is about $0.3–0.5 per run).
