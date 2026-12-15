"""Sandboxed execution (Docker). Docker-dependent tests are skipped when Docker isn't running."""

import os

import pytest

from blitz import runner, sandbox


@pytest.fixture
def docker_mode():
    if not sandbox.docker_available():
        pytest.skip("Docker isn't running")
    sandbox.configure("docker")
    yield
    sandbox.configure("off")


def test_status_and_modes(monkeypatch):
    sandbox.configure("off")
    st = sandbox.status()
    assert st["sandboxed"] is False and st["message"]
    monkeypatch.setattr(sandbox, "_state", {"mode": "off", "available": False})
    with pytest.raises(sandbox.SandboxError):
        sandbox.configure("docker")
    sandbox.configure("auto")
    assert sandbox.active() is False          # auto without Docker → plain processes (with a badge)
    sandbox.configure("off")


def test_web_reports_sandbox_status():
    from fastapi.testclient import TestClient
    from blitz.web import app
    body = TestClient(app).get("/api/sandbox").json()
    assert set(body) >= {"sandboxed", "mode", "message"}


def test_sandboxed_pytest_judges_like_plain(docker_mode):
    code = "def add(a, b):\n    return a + b\n"
    tests = "from code_under_test import add\n\ndef test_add():\n    assert add(1, 2) == 3\n"
    assert runner.run_pytest(code, tests)[0] == "pass"
    assert runner.run_pytest(code.replace("a + b", "a - b"), tests)[0] == "fail"
    assert runner.eval_call_on_code(code, "from code_under_test import add", "add(2, 3)") == "5"


def test_sandbox_blocks_network_writes_and_secrets(docker_mode, monkeypatch):
    monkeypatch.setenv("FIREWORKS_API_KEY", "fw_should_never_leak")
    code = "x = 1\n"
    ev = lambda call: runner.eval_call_on_code(code, "import os, socket", call)  # noqa: E731
    assert ev("socket.create_connection(('1.1.1.1', 80), timeout=3)") == "raises OSError"
    assert ev("open('/usr/blitz_owned', 'w')") == "raises OSError"
    assert ev("os.getuid()") == str(sandbox._user()[0]) and ev("os.getuid()") != "0"   # never root
    assert ev("os.environ.get('FIREWORKS_API_KEY')") == "None"


def test_sandboxed_hang_is_a_timeout(docker_mode, monkeypatch):
    monkeypatch.setattr(runner, "TEST_TIMEOUT_SECONDS", 3)
    monkeypatch.setattr(runner, "SANDBOX_OVERHEAD_SECONDS", 4)
    code = "def spin():\n    while True:\n        pass\n"
    tests = "from code_under_test import spin\n\ndef test_spin():\n    spin()\n"
    assert runner.run_pytest(code, tests)[0] == "timeout"
