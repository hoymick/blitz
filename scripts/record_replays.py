"""Record real Blitz runs for the static demo's replay mode.

Drives the RUNNING app (default http://127.0.0.1:8000) through its real
streaming endpoints, for each example: a mutation run with smart mutants ON,
then "write missing tests". Every streamed event is saved with its real
arrival offset (ms since that request started) to
site/replays/<example_id>.json, plus site/replays/index.json.

The Fireworks key never touches this script: the server reads it from .env.
This only checks /api/ai-status and refuses to record without AI enabled.

Usage:
    .venv/bin/uvicorn app:app --port 8000      # in another terminal
    .venv/bin/python scripts/record_replays.py [--base-url URL] [--only cart,vote]
"""

import argparse
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SWARM = 5  # agents per missed mutant (the web UI default)
RACE_EXAMPLES = {"password"}  # also record a ⚔️ race (swarm vs one agent, one call at a time)
OUT_DIR = ROOT / "site" / "replays"


def get_json(base, path):
    with urllib.request.urlopen(base + path, timeout=30) as r:
        return json.load(r)


def stream(base, path, payload):
    """POST to an SSE endpoint; return [{"t": ms_offset, "event": {...}}]."""
    req = urllib.request.Request(
        base + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    started = time.perf_counter()
    events = []
    with urllib.request.urlopen(req, timeout=600) as r:
        for raw in r:
            line = raw.decode("utf-8").rstrip("\n")
            if not line.startswith("data: "):
                continue
            t = int((time.perf_counter() - started) * 1000)
            events.append({"t": t, "event": json.loads(line[6:])})
    return events


def slim(event):
    """Drop the full mutated source from mutant events (UI never shows it)."""
    if event.get("type") == "mutant":
        event = {**event, "mutant": {k: v for k, v in event["mutant"].items() if k != "code"}}
    return event


def record(base, ex):
    print(f"\n== {ex['name']} ==")
    run_events = stream(base, "/api/run/stream",
                        {"code": ex["code"], "tests": ex["tests"], "smart": True,
                         "security": bool(ex.get("security")), "language": ex.get("language")})
    done = run_events[-1]["event"] if run_events else {}
    if done.get("type") != "done":
        raise SystemExit(f"run for {ex['id']} did not finish: {done}")
    # The fix request needs the full mutants (with code, for smart ones).
    mutants = [e["event"]["mutant"] for e in run_events if e["event"]["type"] == "mutant"]   # incl. smart ones
    missed = [m for m in mutants if m["status"] == "missed"]
    print(f"run: {done['score']}% · {done['total']} mutants ({done.get('smart', 0)} AI) · "
          f"{done['missed']} missed · {done['run_ms']} ms")

    fix_events = []
    if missed:
        fix_events = stream(base, "/api/fix/stream", {
            "code": ex["code"], "tests": ex["tests"], "mutants": missed,
            "score_before": done["score"], "all_mutants": mutants,
            "swarm": SWARM, "ultrafast": False,
            "security": bool(ex.get("security")), "language": ex.get("language"),
        })
        fdone = fix_events[-1]["event"] if fix_events else {}
        if fdone.get("type") != "done":
            raise SystemExit(f"fix for {ex['id']} did not finish: {fdone}")
        if fdone.get("ai_error"):
            raise SystemExit(f"fix for {ex['id']}: AI unavailable, not recording: {fdone['ai_error']}")
        ok = sum(1 for r in fdone["results"] if r["verified"])
        sw = fdone.get("swarm") or {}
        print(f"fix: {fdone['score_before']}% -> {fdone['score_after']}% "
              f"(adjusted {fdone.get('adjusted_score_after')}%) · {ok}/{len(fdone['results'])} verified · "
              f"swarm {sw.get('attempts')} attempts in {sw.get('wall_ms')} ms · {fdone['total_ms']} ms")

    race_events = []
    if missed and ex["id"] in RACE_EXAMPLES:
        race_events = stream(base, "/api/race/stream", {
            "code": ex["code"], "tests": ex["tests"], "mutants": missed,
            "score_before": done["score"], "all_mutants": mutants, "swarm": SWARM,
        })
        rdone = race_events[-1]["event"] if race_events else {}
        if rdone.get("type") != "race_done":
            raise SystemExit(f"race for {ex['id']} did not finish: {rdone}")
        print(f"race: blitz {rdone['blitz']['ms']} ms ({rdone['blitz']['verified']} verified) vs "
              f"baseline {rdone['baseline']['ms']} ms ({rdone['baseline']['verified']} verified) "
              f"→ {rdone['speedup']}× faster")

    return {
        "example_id": ex["id"],
        "name": ex["name"],
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "smart": True,
        "swarm": SWARM,
        "code": ex["code"],
        "tests": ex["tests"],
        "run": [{"t": e["t"], "event": slim(e["event"])} for e in run_events],
        "fix": fix_events,
        **({"race": race_events} if race_events else {}),
    }


def summarize(replay):
    run_done = replay["run"][-1]["event"]
    fix_done = replay["fix"][-1]["event"] if replay["fix"] else None
    calls = [e["event"]["call"] for part in ("run", "fix") for e in replay[part]
             if e["event"]["type"] == "ai_call"]
    return {
        "mutants": run_done["total"],
        "run_ms": run_done["run_ms"],
        "score_before": run_done["score"],
        "score_after": fix_done["score_after"] if fix_done else run_done["score"],
        "tests_verified": sum(1 for r in fix_done["results"] if r["verified"]) if fix_done else 0,
        "likely_equivalent": fix_done.get("likely_equivalent", 0) if fix_done else 0,
        "swarm_attempts": (fix_done.get("swarm") or {}).get("attempts", 0) if fix_done else 0,
        "race": next((e["event"] for e in replay.get("race", []) if e["event"]["type"] == "race_done"), None),
        "models": sorted({c["model"] for c in calls}),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--only", help="comma-separated example ids")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    status = get_json(base, "/api/ai-status")
    if not status.get("enabled"):
        sys.exit("AI is not enabled on the running app — add FIREWORKS_API_KEY to .env "
                 "and restart the server.")

    examples = get_json(base, "/api/examples")["examples"]
    if args.only:
        wanted = set(args.only.split(","))
        examples = [e for e in examples if e["id"] in wanted]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for ex in examples:
        replay = record(base, ex)
        (OUT_DIR / f"{ex['id']}.json").write_text(json.dumps(replay, indent=1))

    # index.json: example metadata for the landing page + per-replay summaries,
    # built from whatever replay files exist (all real recordings).
    all_examples = get_json(base, "/api/examples")["examples"]
    index = {"examples": [], "sandbox": get_json(base, "/api/sandbox")}
    for ex in all_examples:
        path = OUT_DIR / f"{ex['id']}.json"
        if not path.exists():
            continue
        replay = json.loads(path.read_text())
        index["examples"].append({
            **{k: ex[k] for k in ("id", "name", "default", "blurb", "missed_line", "missed_note")},
            "language": ex.get("language", "python"),
            "security": bool(ex.get("security")),
            **({"agent": ex["agent"]} if ex.get("agent") else {}),   # the agent-pr demo's PR title + message
            "code": replay["code"],
            "tests": replay["tests"],
            "recorded_at": replay["recorded_at"],
            "summary": summarize(replay),
        })
    (OUT_DIR / "index.json").write_text(json.dumps(index, indent=1))
    print(f"\nwrote {len(index['examples'])} replays + index.json to {OUT_DIR.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
