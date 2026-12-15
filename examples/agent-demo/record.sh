#!/usr/bin/env bash
# Record a REAL Claude Code session closing its own test gaps with Blitz.
#
#   examples/agent-demo/record.sh            # writes transcript.jsonl + RUN.md here
#
# 1. copies project/ to a temp git repo
# 2. `blitz agents install claude --hook` (MCP server + /blitz skill + Stop hook)
# 3. `claude -p "<TASK.md>"`: Claude implements the feature with a quick test; the Blitz Stop
#    hook blocks the stop with the bugs that test misses; Claude calls blitz_fix
# 4. measures the score on the changed lines before/after with `blitz check`
#
# The Fireworks key is never put in the agent's environment. Only the Blitz MCP server
# loads it, from the file named by BLITZ_ENV_FILE (default: this repo's .env).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
BLITZ="${BLITZ:-$ROOT/.venv/bin/blitz}"
ENV_FILE="${BLITZ_ENV_FILE:-$ROOT/.env}"
WORK="$(mktemp -d)/shop"

cp -R "$HERE/project" "$WORK"
cd "$WORK"
git init -q
git -c user.name=demo -c user.email=demo@example.com add -A
git -c user.name=demo -c user.email=demo@example.com commit -qm "shop: cart_total"
THRESHOLD="${THRESHOLD:-100}"   # strict: every planted bug on the changed lines must be caught
"$BLITZ" agents install claude --hook --threshold "$THRESHOLD" --env-file "$ENV_FILE" --yes > /dev/null
rm -f "$HERE/.hook.jsonl"
# log each hook decision so RUN.md can show it (stream-json doesn't include hook output)
"$ROOT/.venv/bin/python" - "$HERE/.hook.jsonl" <<'PY'
import json, sys
p = ".claude/settings.json"; d = json.load(open(p))
h = d["hooks"]["Stop"][-1]["hooks"][0]; h["command"] += f" --log {sys.argv[1]}"
json.dump(d, open(p, "w"), indent=2)
PY
git -c user.name=demo -c user.email=demo@example.com add -A
git -c user.name=demo -c user.email=demo@example.com commit -qm "blitz for claude"

echo "== baseline: $("$BLITZ" check . | head -1)"
export PATH="$ROOT/.venv/bin:$PATH"          # python/pytest for the agent's own test runs
unset FIREWORKS_API_KEY || true
START=$(date +%s)
claude -p "$(cat "$HERE/TASK.md")" \
  --output-format stream-json --verbose \
  --permission-mode acceptEdits \
  --allowedTools "mcp__blitz__blitz_check" "mcp__blitz__blitz_fix" "mcp__blitz__blitz_explain" \
                 "Bash(python -m pytest:*)" "Bash(pytest:*)" "Read" "Edit" "Write" "Glob" "Grep" \
  > "$HERE/transcript.jsonl"
END=$(date +%s)

"$BLITZ" check . --diff HEAD --json > "$HERE/.after.json" || true
PYTHONPATH=src "$ROOT/.venv/bin/python" -m pytest -q > "$HERE/.pytest.txt" 2>&1 || true
git -c user.name=demo -c user.email=demo@example.com add -A
git diff --cached HEAD -- '*.py' > "$HERE/agent.diff" || true
"$ROOT/.venv/bin/python" "$HERE/render_run.py" --work "$WORK" --seconds $((END - START)) --threshold "$THRESHOLD"
echo "wrote $HERE/RUN.md (work dir: $WORK)"
