"""The in-browser bridge (site_src/py/blitz_live.py) also runs under CPython: same contract."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "site_src" / "py"))
blitz_live = pytest.importorskip("blitz_live")

CODE = "def can_vote(age):\n    if age >= 18:\n        return True\n    return False\n"
TESTS = "from code_under_test import can_vote\n\ndef test_a():\n    assert can_vote(30) is True\n    assert can_vote(10) is False\n"


def test_judge_verify_breaking(tmp_path, monkeypatch):
    monkeypatch.setattr(blitz_live, "WORK", str(tmp_path))
    ms = blitz_live.mutants(CODE, False)
    assert blitz_live.run_tests(CODE, TESTS)[0] == "pass"
    boundary = next(m for m in ms if m["after"].strip() == "if age > 18:")
    assert blitz_live.run_tests(boundary["code"], TESTS)[0] == "pass"          # missed by the weak tests
    test = f"from code_under_test import can_vote\n\ndef test_blitz_{boundary['id']}_eighteen():\n    assert can_vote(18) is True\n"
    chk = blitz_live.check_reply(f"REASON: 18 untested.\n```python\n{test}```", boundary["id"])
    assert chk["ok"] and chk["metrics"]["asserts"] == 1
    assert blitz_live.verify(CODE, TESTS, test, boundary["code"]) == [True, ""]
    assert blitz_live.breaking(CODE, test, boundary["code"]) == {"call": "can_vote(18)", "original": "True",
                                                                 "mutant": "False"}
    lp = blitz_live.lane_prompt(CODE, TESTS, boundary, 1, 3)
    assert "test_blitz_" in lp["prompt"] and lp["temperature"] == 0.55 and lp["angle"]


def test_security_and_gaming_rules_are_the_same_as_the_app(tmp_path, monkeypatch):
    monkeypatch.setattr(blitz_live, "WORK", str(tmp_path))
    code = "def reverse(user, x):\n    if not user.get('is_admin'):\n        raise PermissionError('no')\n    return x\n"
    sec = [m for m in blitz_live.mutants(code, True) if m.get("security")]
    assert sec and sec[0]["kind"] == "auth"
    gaming = "```python\nimport inspect\n\ndef test_blitz_0_x():\n    assert 'age' in inspect.getsource(object)\n```"
    assert blitz_live.check_reply(gaming, 0)["ok"] is False
