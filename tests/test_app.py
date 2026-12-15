"""API-level checks: safety limits and the old JSON endpoint (no AI calls)."""

from fastapi.testclient import TestClient

import app as blitz_app

client = TestClient(blitz_app.app)

CODE = "def can_vote(age):\n    if age >= 18:\n        return True\n    return False\n"
TESTS = (
    "from code_under_test import can_vote\n\n"
    "def test_can_vote():\n"
    "    assert can_vote(30) is True\n"
    "    assert can_vote(10) is False\n"
)


def test_run_json_endpoint():
    d = client.post("/api/run", json={"code": CODE, "tests": TESTS}).json()
    assert d["score"] == 50
    assert d["total"] == 4


def test_rejects_input_over_50kb():
    big = CODE + "#" * (51 * 1024)
    d = client.post("/api/run", json={"code": big, "tests": TESTS}).json()
    assert "50 KB" in d["error"]


def test_caps_mutants_at_60():
    code = "def f():\n" + "".join(f"    x{i} = {i}\n" for i in range(80)) + "    return 0\n"
    tests = "from code_under_test import f\n\ndef test_f():\n    f()\n"
    d = client.post("/api/run", json={"code": code, "tests": tests}).json()
    assert d["total"] == blitz_app.MAX_MUTANTS == 60


def test_failing_original_tests_stop_the_run():
    bad = TESTS + "\ndef test_wrong():\n    assert can_vote(20) is False\n"
    d = client.post("/api/run", json={"code": CODE, "tests": bad}).json()
    assert "fail on the original" in d["error"]
