"""Real usage totals for the landing page's BY THE NUMBERS section.

Stored in ~/.blitz/stats.json, updated after every run and every fix. Path can be overridden with BLITZ_STATS_PATH (tests use this).
"""

import json
import os
import threading
from pathlib import Path

_lock = threading.Lock()
_DEFAULT_PATH = Path.home() / ".blitz" / "stats.json"
_EMPTY = {"runs": 0, "mutants_tested": 0, "total_run_ms": 0, "tests_verified": 0}


def _path():
    return Path(os.environ.get("BLITZ_STATS_PATH") or _DEFAULT_PATH)


def _load():
    try:
        data = json.loads(_path().read_text())
        return {**_EMPTY, **{k: int(v) for k, v in data.items() if k in _EMPTY}}
    except (OSError, ValueError, TypeError):
        return dict(_EMPTY)


def _save(data):
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)


def record_run(mutants_tested, run_ms):
    with _lock:
        data = _load()
        data["runs"] += 1
        data["mutants_tested"] += int(mutants_tested)
        data["total_run_ms"] += int(run_ms)
        _save(data)


def record_fix(tests_verified):
    if not tests_verified:
        return
    with _lock:
        data = _load()
        data["tests_verified"] += int(tests_verified)
        _save(data)


def summary():
    """Public numbers; None where there's no data yet (UI shows "—")."""
    with _lock:
        data = _load()
    runs = data["runs"]
    return {
        "runs": runs,
        "mutants_tested": data["mutants_tested"] if runs else None,
        "tests_verified": data["tests_verified"] if runs else None,
        "avg_run_seconds": round(data["total_run_ms"] / runs / 1000, 1) if runs else None,
    }
