"""Replay the agent-PR page's "Full pytest run (recorded)" block — no key, no AI calls.

The agent-PR example is a synthetic pull request bundled with the repo (blitz/examples.py, id
'agent-pr'), so there are no commit hashes to check out: this script materialises the exact
bundled code and tests into a temporary folder, plants the same bugs the page shows (the missed
mutants of the recorded run, site/replays/agent-pr.json), and re-runs the same real pytest
commands the page's recorded block was built with:

  1. the agent's own 5 tests on the clean code           -> all pass
  2. for every missed planted bug:
       the agent's own tests on the bugged code          -> all pass (the hole: they miss it)
       the proven Blitz test on the bugged code          -> 1 failed, by assertion
       the proven Blitz test on the clean code           -> 1 passed

It compares every verdict with the recorded one on the page (blitz/static/agentpr-pytest.json)
and exits nonzero on any mismatch.

Usage: .venv/bin/python scripts/replay_agent_pr.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import build_realbug as B  # noqa: E402


def counts(d):
    return {k: d[k] for k in ("passed", "failed", "errors", "exc_kinds")}


def main():
    from blitz.examples import EXAMPLES
    ex = next(e for e in EXAMPLES if e["id"] == "agent-pr")
    rep = json.loads((ROOT / "site" / "replays" / "agent-pr.json").read_text())
    results = [x["event"]["result"] for x in rep["fix"] if x["event"].get("type") == "result"]
    saved = json.loads((ROOT / "blitz" / "static" / "agentpr-pytest.json").read_text())

    now = B._ap_recorded_runs(ex, results)      # the same runs, executed again
    bad = []

    def cmp(label, a, b):
        if counts(a) != counts(b):
            bad.append(f"{label}: recorded {counts(a)} != now {counts(b)}")

    cmp("agent's own tests on the clean code", saved["agent_tests_clean"], now["agent_tests_clean"])
    sbugs = {(b["line"], b["before"], b["after"]): b for b in saved["bugs"]}
    for b in now["bugs"]:
        key = (b["line"], b["before"], b["after"])
        s = sbugs.get(key)
        if s is None:
            bad.append(f"bug line {b['line']}: not in the recorded block")
            continue
        cmp(f"agent's tests on bug line {b['line']}", s["agent_tests_on_bug"], b["agent_tests_on_bug"])
        st, bt = s.get("blitz_test"), b.get("blitz_test")
        if bool(st) != bool(bt):
            bad.append(f"bug line {b['line']}: proven test recorded={bool(st)} now={bool(bt)}")
        elif st:
            cmp(f"Blitz test on bug line {b['line']}", st["on_bug"], bt["on_bug"])
            cmp(f"Blitz test on clean code (bug line {b['line']})", st["on_clean"], bt["on_clean"])
    for key in set(sbugs) - {(b["line"], b["before"], b["after"]) for b in now["bugs"]}:
        bad.append(f"bug line {key[0]}: missing from the rerun")

    n_tests = sum(1 for b in now["bugs"] if b.get("blitz_test"))
    print(f"agent-PR replay: {len(now['bugs'])} planted bug(s), {n_tests} proven test(s) re-run with real pytest")
    print(f"  agent's own tests on the clean code: {counts(now['agent_tests_clean'])}")
    for b in now["bugs"]:
        line = f"  bug line {b['line']}: agent's tests {counts(b['agent_tests_on_bug'])}"
        if b.get("blitz_test"):
            line += f" · Blitz test on bug {counts(b['blitz_test']['on_bug'])} / on clean {counts(b['blitz_test']['on_clean'])}"
        print(line)
    if bad:
        print("MISMATCHES vs the recorded block:")
        for m in bad:
            print("  -", m)
        return 1
    print("all verdicts match the recorded block — replay OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
