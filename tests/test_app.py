"""API-level checks: safety limits and the old JSON endpoint (no AI calls)."""

from fastapi.testclient import TestClient

from blitz import web as blitz_app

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


def test_pages_served():
    landing = client.get("/")
    assert landing.status_code == 200 and "Prove it." in landing.text
    workspace = client.get("/app")
    assert workspace.status_code == 200 and "Run Blitz" in workspace.text
    assert client.get("/static/blitz.css").status_code == 200


def test_stats_are_real_totals(tmp_path, monkeypatch):
    monkeypatch.setenv("BLITZ_STATS_PATH", str(tmp_path / "stats.json"))
    empty = client.get("/api/stats").json()
    assert empty == {"runs": 0, "mutants_tested": None, "tests_verified": None, "avg_run_seconds": None}

    client.post("/api/run", json={"code": CODE, "tests": TESTS})
    after = client.get("/api/stats").json()
    assert after["runs"] == 1
    assert after["mutants_tested"] == 4
    assert after["tests_verified"] == 0
    assert after["avg_run_seconds"] is not None
