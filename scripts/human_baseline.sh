#!/usr/bin/env bash
# Time yourself writing, by hand, the tests Blitz wrote in the hero run (docs/hero-run.md).
#
#   scripts/human_baseline.sh            # sets up the repo, starts a timer, waits for you
#
# 1. clones jeffmaine/fastapi-book-project at the pinned commit and applies the agent's change
# 2. starts the clock; you write tests (no AI) until `blitz check --security --diff HEAD`
#    catches every planted bug on the changed lines (the hero run's 19 mutants, 9 🛡)
# 3. press Enter: the script stops the clock, re-checks, and writes docs/hero-run/human-baseline.json
#
# Nothing is uploaded. Requires Docker (Blitz runs the project's Python 3.12 deps in its sandbox).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BLITZ="${BLITZ:-$ROOT/.venv/bin/blitz}"
WORK="$(mktemp -d)/fastapi-book-project"
git clone -q https://github.com/jeffmaine/fastapi-book-project "$WORK"
cd "$WORK"
git checkout -q 4edf4c3d3cbb9701a1c8ceb1560d740a4563df6c
git -c user.name=human -c user.email=human@example.com commit -q --allow-empty -m "start"
git apply "$ROOT/docs/hero-run/agent-change.diff"
git -c user.name=human -c user.email=human@example.com commit -qam "agent change (from the hero run)"
echo
echo "Repo ready: $WORK"
echo "The agent's change is committed. Write tests in tests/ (by hand, no AI) until this reports"
echo "100% and 🛡 100%:   $BLITZ check $WORK --diff HEAD~1 --security --sandbox docker"
echo
read -r -p "Press Enter to START the clock… " _
START=$(date +%s)
read -r -p "Clock running. Press Enter when your tests catch every planted bug… " _
END=$(date +%s)
echo "Checking your tests…"
OUT="$("$BLITZ" check "$WORK" --diff HEAD~1 --security --sandbox docker --json | tail -1)"
echo "$OUT"
python3 - "$START" "$END" "$OUT" "$ROOT/docs/hero-run/human-baseline.json" <<'PY'
import json, sys
start, end, out, path = int(sys.argv[1]), int(sys.argv[2]), json.loads(sys.argv[3]), sys.argv[4]
rec = {"seconds": end - start, "minutes": round((end - start) / 60, 1), "score": out.get("score"),
       "security_score": out.get("security_score"), "missed": len(out.get("missed_mutants") or []),
       "note": "one person, by hand, no AI; same repo state as the hero run"}
json.dump(rec, open(path, "w"), indent=1)
print(f"Human baseline: {rec['minutes']} min, score {rec['score']}%, security {rec['security_score']}% -> {path}")
PY
