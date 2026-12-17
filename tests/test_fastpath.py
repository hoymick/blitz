"""PR fast path: end-to-end budget (setup, baseline, mutation, AI fix), first verified test first."""

import re
import textwrap
import threading
import time

import pytest

from blitz import cli, fixer, project
from blitz.fixer import SnippetTarget
from blitz.mutator import generate_mutants
from blitz.project import Project, run_project

CODE = "def can_vote(age):\n    if age >= 18:\n        return True\n    return False\n"
TESTS = (
    "from code_under_test import can_vote\n\n\n"
    "def test_can_vote():\n"
    "    assert can_vote(30) is True\n"
    "    assert can_vote(10) is False\n"
)


def mutants():
    ms, _ = generate_mutants(CODE)
    return [m for m in ms if m["after"].strip() in ("if age > 18:", "return True", "return False")][:2]


def good_reply(mid):
    return (f"REASON: boundary.\n```python\nfrom code_under_test import can_vote\n\n"
            f"def test_blitz_{mid}_boundary():\n    assert can_vote(18) is True\n```\n")


def bad_reply(mid):
    return (f"REASON: nope.\n```python\nfrom code_under_test import can_vote\n\n"
            f"def test_blitz_{mid}_nope():\n    assert can_vote(30) is True\n```\n")


def test_fix_flow_deadline_already_passed_defers_every_bug(monkeypatch):
    calls = []
    monkeypatch.setattr(fixer.ai, "chat", lambda *a, **k: calls.append(1))
    ms = mutants()
    events = []
    summary = fixer.fix_flow(SnippetTarget(CODE, TESTS), ms, ms, score_before=50, swarm=2,
                             emit=events.append, deadline=time.perf_counter() - 1)
    assert calls == []                                  # no AI call after the deadline
    assert summary["status"] == "incomplete" and summary["deferred"] == len(ms)
    assert all(r["deferred"] and not r["verified"] for r in summary["results"])
    assert summary["score_after"] == 50                 # nothing verified: score unchanged
    assert summary["first_verified_ms"] is None


def test_fast_mode_returns_first_verified_then_budget_runs_out(monkeypatch):
    """Fake clock: 2 s per AI call. Lane 1 verifies at 2 s; lane 2's call ends past the 2.5 s
    deadline, so it is not verified, the re-score is skipped and the run is incomplete."""
    clock = {"t": 1000.0}
    monkeypatch.setattr(fixer.time, "perf_counter", lambda: clock["t"])
    ms = mutants()

    def fake_chat(prompt, step, temperature=None, model=None, group=None, timeout=None):
        clock["t"] += 2.0
        mid = int(re.search(r"#(\d+)", step).group(1))
        return good_reply(mid), {"step": step, "model": "stub", "ms": 2000, "tokens": {}, "group": group}

    monkeypatch.setattr(fixer.ai, "chat", fake_chat)
    monkeypatch.setattr(SnippetTarget, "rescore", lambda *a, **k: (_ for _ in ()).throw(AssertionError("rescore")))
    events = []
    summary = fixer.fix_flow(SnippetTarget(CODE, TESTS), ms, ms, score_before=0, swarm=1, fast=True,
                             emit=events.append, deadline=1002.5, rescore_estimate_s=10)
    results = {r["id"]: r for r in summary["results"]}
    assert results[ms[0]["id"]]["verified"] and not results[ms[0]["id"]].get("deferred")
    assert results[ms[1]["id"]]["deferred"] and not results[ms[1]["id"]]["verified"]
    assert summary["status"] == "incomplete" and summary["deferred"] == 1 and summary["rescore_skipped"] is True
    assert summary["score_after"] is None               # not re-measured after the deadline
    assert summary["first_verified_ms"] is not None and summary["first_verified_ms"] <= 4000   # fake clock
    verified_events = [e["result"] for e in events if e["type"] == "result" and e["result"]["verified"]]
    assert len(verified_events) == 1 and verified_events[0]["id"] == ms[0]["id"]
    assert len([e for e in events if e["type"] == "ai_call"]) == 1   # the second call was never made


def test_fast_mode_emits_the_verified_result_before_the_other_lane_finishes(monkeypatch):
    ms = [mutants()[0]]
    events = []
    lock = threading.Lock()
    slow_done = []

    def fake_chat(prompt, step, temperature=None, model=None, group=None, timeout=None):
        lane = int(re.search(r"lane (\d+)", step).group(1))
        if lane == 2:
            time.sleep(5.0)                             # the slow lane
            with lock:
                slow_done.append(time.perf_counter())
            return bad_reply(ms[0]["id"]), {"step": step, "model": "stub", "ms": 800, "tokens": {}, "group": group}
        return good_reply(ms[0]["id"]), {"step": step, "model": "stub", "ms": 5, "tokens": {}, "group": group}

    monkeypatch.setattr(fixer.ai, "chat", fake_chat)

    def emit(ev):
        with lock:
            events.append((time.perf_counter(), ev))
    summary = fixer.fix_flow(SnippetTarget(CODE, TESTS), ms, ms, score_before=0, swarm=2, fast=True,
                             emit=emit, equivalence=True)
    assert summary["results"][0]["verified"] and summary["status"] == "completed"
    t_result = next(t for t, e in events if e["type"] == "result" and e["result"]["verified"])
    assert t_result < slow_done[0]                      # surfaced before the slow lane came back
    assert not any(e.get("type") == "ai_call" and (e.get("call") or {}).get("group") == "equivalence" for _, e in events)


def test_fast_mode_skips_equivalence_checks(monkeypatch):
    ms = [mutants()[0]]
    groups = []

    def fake_chat(prompt, step, temperature=None, model=None, group=None, timeout=None):
        groups.append(group)
        return bad_reply(ms[0]["id"]), {"step": step, "model": "stub", "ms": 5, "tokens": {}, "group": group}

    monkeypatch.setattr(fixer.ai, "chat", fake_chat)
    summary = fixer.fix_flow(SnippetTarget(CODE, TESTS), ms, ms, score_before=0, swarm=1, fast=True,
                             equivalence=True)
    assert set(groups) == {"swarm"} and groups.count("swarm") >= 1   # one lane: 1 attempt + 1 retry
    assert summary["results"][0]["equivalence"] is None


@pytest.fixture()
def proj(tmp_path):
    (tmp_path / "src" / "shipcalc").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "shipcalc"\nversion = "0"\ndependencies = []\n')
    (tmp_path / "src" / "shipcalc" / "__init__.py").write_text("")
    (tmp_path / "src" / "shipcalc" / "fees.py").write_text(textwrap.dedent('''\
        def shipping_fee(weight_kg, express=False):
            if weight_kg <= 0:
                raise ValueError("weight must be positive")
            fee = 5 + 2 * weight_kg
            if weight_kg > 20:
                fee = fee + 15
            if express:
                fee = fee * 2
            return round(fee, 2)
    '''))
    (tmp_path / "tests" / "test_fees.py").write_text(
        "from shipcalc.fees import shipping_fee\n\n\ndef test_basic():\n    assert shipping_fee(3) == 11\n")
    return tmp_path


def test_project_run_deadline_defers_unjudged_mutants(proj):
    p = Project(proj, include=["fees.py"])
    try:
        p.setup()
        p.plan()
        p.file_baselines()
        summary = p.run(budget_seconds=600, deadline=time.perf_counter() - 1)   # out of time
    finally:
        p.cleanup()
    assert summary["status"] == "incomplete" and summary["budget_expired"] is True
    assert summary["tested"] == 0 and summary["deferred"] == summary["skipped"] == len(p.mutants) > 0
    assert summary["score"] == 0


def test_end_to_end_budget_that_runs_out_before_the_baseline_is_incomplete(proj, monkeypatch):
    monkeypatch.setattr(project.Project, "pytest",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("baseline should not run")))
    out = run_project(proj, include=["fees.py"], end_to_end_budget=1e-9)
    assert out["status"] == "incomplete" and out["budget"]["expired"] and out["budget"]["stage"] == "baseline"
    assert out["run"]["score"] is None and out["fix"] is None
    assert out["deferred"]["mutants"] == out["deferred"]["bugs"] == 0


def test_cli_incomplete_run_fails_min_score_and_exits_zero_otherwise(proj, monkeypatch):
    out = {"project": {"baseline_ms": 10}, "run": {"score": 50, "total": 8, "caught": 4, "missed": 2, "timeouts": 0,
                                                   "uncompiled": 0, "skipped": 4, "deferred": 4, "tested": 8,
                                                   "budget_expired": True, "status": "incomplete", "smart": 0,
                                                   "run_ms": 100, "by_file": {}},
           "fix": {"results": [{"id": 0, "line": 3, "file": "fees.py", "verified": True, "reason": "boundary",
                                "test_code": "def test_blitz_0():\n    pass\n"}],
                   "deferred": 2, "status": "incomplete", "score_before": 50, "score_after": None,
                   "rescore_skipped": True, "new_test_files": {}, "new_tests_text": ""},
           "calls": [], "mutants": [], "status": "incomplete",
           "budget": {"seconds": 120, "fast": True, "expired": True, "stage": "fix"},
           "deferred": {"mutants": 4, "bugs": 2, "verified_tests": 1}, "first_verified_ms": 3000, "total_ms": 120000}
    monkeypatch.setattr(cli, "run_project", lambda *a, **k: out)
    assert out["budget"]["fast"] is True
    jf = proj / "out.json"
    args = cli.build_parser().parse_args(["run", str(proj), "--no-smart", "--budget-seconds", "120", "--fast",
                                          "--json", str(jf), "-q"])
    assert cli.cmd_run(args) == 0                                  # reported as incomplete, not a failure
    import json
    saved = json.loads(jf.read_text())
    assert saved["status"] == "incomplete" and saved["deferred"]["mutants"] == 4
    args = cli.build_parser().parse_args(["run", str(proj), "--no-smart", "--min-score", "70", "-q"])
    assert cli.cmd_run(args) == 1                                  # incomplete never passes min-score
