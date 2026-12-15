"""Swarm, winner selection, equivalence and breaking inputs (stubbed AI)."""

import json
import re

from blitz import fixer
from blitz.fixer import SnippetTarget, check_equivalence, extract_breaking_call, pick_winner
from blitz.mutator import generate_mutants

CODE = "def can_vote(age):\n    if age >= 18:\n        return True\n    return False\n"
TESTS = (
    "from code_under_test import can_vote\n\n\n"
    "def test_can_vote():\n"
    "    assert can_vote(30) is True\n"
    "    assert can_vote(10) is False\n"
)


def mutant_with(after):
    mutants, _ = generate_mutants(CODE)
    return next(m for m in mutants if m["after"].strip() == after)


def lane_reply(mid, lane):
    """Lane 0 writes a long test, lane 1 a short one, lane 2 a wrong one."""
    bodies = {
        0: "    ages = [18]\n    for a in ages:\n        assert can_vote(a) is True\n",
        1: "    assert can_vote(18) is True\n",
        2: "    assert can_vote(40) is True\n",  # also passes on the mutant -> fails verification
    }
    body = bodies.get(lane, bodies[1])
    return (f"REASON: lane {lane}.\n```python\nfrom code_under_test import can_vote\n\n"
            f"def test_blitz_{mid}_edge():\n{body}```\n")


def test_swarm_verifies_every_lane_and_picks_simplest(monkeypatch):
    m = mutant_with("if age > 18:")
    lanes_seen = []

    def fake_chat(prompt, step, temperature=None, model=None, group=None):
        lane = int(re.search(r"lane (\d+)", step).group(1)) - 1
        lanes_seen.append((lane, temperature))
        return lane_reply(m["id"], lane), {"step": step, "model": f"stub-{lane}", "ms": 5 + lane,
                                           "tokens": {}, "group": group}

    monkeypatch.setattr(fixer.ai, "chat", fake_chat)
    events = []
    summary = fixer.fix_flow(SnippetTarget(CODE, TESTS), [m], [m], score_before=0, swarm=3,
                             emit=events.append, equivalence=False)
    res = summary["results"][0]
    assert res["verified"]
    assert [l["verified"] for l in res["lanes"]] == [True, True, False]
    assert res["winner"] == 1                       # shortest verified test wins
    assert "can_vote(18) is True" in res["test_code"]
    assert summary["swarm"]["attempts"] == 3
    assert summary["swarm"]["verified_candidates"] == 2
    temps = sorted(t for _, t in lanes_seen)
    assert temps[0] == 0.2 and temps[-1] == 0.9     # temperature spread across lanes
    lane_states = {(e["lane"], e["state"]) for e in events if e["type"] == "lane"}
    assert (2, "failed") in lane_states and (1, "verified") in lane_states
    assert summary["score_after"] == 100


def test_pick_winner_prefers_deterministic():
    good = {"verified": True, "ms": 9, "metrics": {"nondeterministic": False, "lines": 9, "asserts": 2, "clear_name": False}}
    flaky = {"verified": True, "ms": 1, "metrics": {"nondeterministic": True, "lines": 2, "asserts": 1, "clear_name": True}}
    assert pick_winner([flaky, good]) is good
    assert pick_winner([{"verified": False}]) is None


def test_test_name_check_is_exact():
    assert fixer.has_test_named("def test_blitz_1_boundary():\n    pass", 1)
    assert not fixer.has_test_named("def test_blitz_12():\n    pass", 1)


def test_breaking_input_inlines_literals_and_runs_both():
    m = mutant_with("if age > 18:")
    test = ("from code_under_test import can_vote\n\n"
            "def test_blitz_1_boundary():\n    age = 18\n    assert can_vote(age) is True\n")
    setup, call, display = extract_breaking_call(test, {"can_vote"})
    assert display == "can_vote(18)"
    assert SnippetTarget(CODE, TESTS).compare(setup, call, m) == ("True", "False")


def test_breaking_input_from_pytest_raises():
    code = "def withdraw(balance, amount):\n    if amount > balance:\n        raise ValueError('no')\n    return balance - amount\n"
    test = ("import pytest\nfrom code_under_test import withdraw\n\n"
            "def test_blitz_0_x():\n    with pytest.raises(ValueError):\n        withdraw(10, 11)\n")
    setup, call, display = extract_breaking_call(test, {"withdraw"})
    assert display == "withdraw(10, 11)"
    mutant = {"code": code.replace("amount > balance", "amount > balance + 5")}
    assert SnippetTarget(code, "").compare(setup, call, mutant) == ("raises ValueError", "-1")


def _equiv_chat(payload):
    def chat(prompt, step, temperature=None, model=None):
        return json.dumps(payload), {"step": step, "model": "stub", "ms": 1, "tokens": {}}
    return chat


def test_equivalence_proven_different_is_uncovered():
    m = mutant_with("if age > 18:")
    verdict = check_equivalence(SnippetTarget(CODE, TESTS), m, _equiv_chat(
        {"equivalent": True, "why": "wrong", "setup": "from code_under_test import can_vote", "call": "can_vote(18)"}))
    assert verdict["verdict"] == "uncovered"      # running it beats the AI's claim
    assert (verdict["original"], verdict["mutant"]) == ("True", "False")


def test_equivalence_likely_equivalent():
    code = "def f(x):\n    y = x * 1\n    return x\n"
    mutant = {"id": 0, "line": 2, "before": "    y = x * 1", "after": "    y = x * 2",
              "code": "def f(x):\n    y = x * 2\n    return x\n"}
    verdict = check_equivalence(SnippetTarget(code, ""), mutant, _equiv_chat(
        {"equivalent": True, "why": "y is never used", "setup": "", "call": ""}))
    assert verdict["verdict"] == "likely_equivalent"


def test_adjusted_score_excludes_likely_equivalent(monkeypatch):
    code = "def f(x):\n    y = x * 1\n    return x\n"
    mutants, _ = generate_mutants(code)
    eq = next(m for m in mutants if m["after"].strip() == "y = x * 2")

    def fake_chat(prompt, step, temperature=None, model=None, group=None):
        if group == "equivalence":
            return json.dumps({"equivalent": True, "why": "unused", "setup": "", "call": ""}), {"step": step, "model": "s", "ms": 1, "tokens": {}}
        return "no test", {"step": step, "model": "s", "ms": 1, "tokens": {}}

    monkeypatch.setattr(fixer.ai, "chat", fake_chat)
    summary = fixer.fix_flow(SnippetTarget(code, "def test_x():\n    pass\n"), [eq], [eq], score_before=0, swarm=2)
    assert summary["likely_equivalent"] == 1
    assert summary["results"][0]["equivalence"]["verdict"] == "likely_equivalent"
    assert summary["adjusted_score_before"] is None   # every mutant was equivalent: nothing left to score


def test_introspection_tests_are_rejected(monkeypatch):
    code = "def label(n):\n    debug_level = 3\n    return 'p' if n > 0 else 'o'\n"
    mutants, _ = generate_mutants(code)
    eq = next(m for m in mutants if "debug_level = 4" in m["after"])
    cheat = (f"REASON: x\n```python\nfrom code_under_test import label\n\n"
             f"def test_blitz_{eq['id']}_c():\n    assert 3 in label.__code__.co_consts\n```\n")

    def fake_chat(prompt, step, temperature=None, model=None, group=None):
        if group == "equivalence":
            return json.dumps({"equivalent": True, "why": "unused", "setup": "", "call": ""}), {"step": step, "model": "s", "ms": 1, "tokens": {}}
        return cheat, {"step": step, "model": "s", "ms": 1, "tokens": {}}

    monkeypatch.setattr(fixer.ai, "chat", fake_chat)
    summary = fixer.fix_flow(SnippetTarget(code, "def test_x():\n    pass\n"), [eq], [eq], score_before=0, swarm=2)
    res = summary["results"][0]
    assert not res["verified"]
    assert all("inspects implementation" in l["detail"] for l in res["lanes"])
    assert res["equivalence"]["verdict"] == "likely_equivalent"


def test_patching_builtins_or_module_under_test_is_rejected():
    assert fixer.inspects_implementation('monkeypatch.setattr(builtins, "max", lambda a, b: a)')
    assert fixer.inspects_implementation('monkeypatch.setattr("shipfast.fees.ZONE_BASE", {})', "shipfast.fees")
    assert fixer.inspects_implementation("monkeypatch.setattr(fees, 'PER_KG', 0)", "shipfast.fees")
    assert not fixer.inspects_implementation("monkeypatch.setattr(time, 'time', lambda: 0)", "shipfast.fees")
    assert not fixer.inspects_implementation("assert shipping_fee('eu', 3, 10) == 11.49", "shipfast.fees")


def test_usage_cap_is_not_retried_and_message_is_clear():
    from blitz import ai

    class Exc(Exception):
        pass

    e = Exc("Error code: 429 - Your Nexus plan's rolling 5-hour usage cap has been reached. "
            "It resets on December 15, 2026 at 7:35 AM UTC. Convert to paid Pro")
    assert ai._is_quota_error(e)
    assert not ai._is_quota_error(Exc("Error code: 429 - too many requests"))
    msg = ai._quota_message(e)
    assert "usage cap" in msg and "7:35 AM UTC" in msg and "Convert" not in msg


def test_race_runs_both_lanes_and_measures(monkeypatch):
    from blitz import fixer
    from blitz.mutator import generate_mutants
    code = "def f(x):\n    return x > 1\n"
    tests = "from code_under_test import f\n\ndef test_a():\n    assert f(5)\n"
    muts, _ = generate_mutants(code)
    target = next(m for m in muts if m["after"].strip() == "return x >= 1")
    concurrent, peak = [0], [0]
    import threading
    lock = threading.Lock()

    def fake_chat(prompt, step, temperature=None, model=None, group=None):
        with lock:
            concurrent[0] += 1
            peak[0] = max(peak[0], concurrent[0])
        import time
        time.sleep(0.05)
        with lock:
            concurrent[0] -= 1
        return (f"REASON: 1 is never tested.\n```python\nfrom code_under_test import f\n\n"
                f"def test_blitz_{target['id']}_one():\n    assert f(1) is False\n```\n",
                {"step": step, "model": "stub", "ms": 50, "tokens": {}})

    monkeypatch.setattr(fixer.ai, "chat", fake_chat)
    events = []
    done = fixer.stream_race(code, tests, [{"id": target["id"]}], None, all_mutants=muts,
                             emit=events.append, swarm=3)
    lanes = {e.get("race_lane") for e in events if e["type"] == "done"}
    assert lanes == {"blitz", "baseline"}
    assert done["blitz"]["verified"] == done["baseline"]["verified"] == 1
    assert done["blitz"]["ai_calls"] == 3 and done["baseline"]["ai_calls"] == 1
    assert done["speedup"] == round(done["baseline"]["ms"] / done["blitz"]["ms"], 1)
    # swarm lane events keep their own `lane` (agent index) next to `race_lane`
    assert any(e["type"] == "lane" and isinstance(e["lane"], int) and e["race_lane"] == "blitz" for e in events)
