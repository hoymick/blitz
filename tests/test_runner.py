import runner
from runner import run_pytest

CODE = "def add(a, b):\n    return a + b\n"


def test_pass():
    tests = "from code_under_test import add\n\ndef test_add():\n    assert add(1, 2) == 3\n"
    status, _ = run_pytest(CODE, tests)
    assert status == "pass"


def test_fail_includes_output():
    tests = "from code_under_test import add\n\ndef test_add():\n    assert add(1, 2) == 4\n"
    status, output = run_pytest(CODE, tests)
    assert status == "fail"
    assert "assert" in output


def test_timeout(monkeypatch):
    monkeypatch.setattr(runner, "TEST_TIMEOUT_SECONDS", 1)
    code = "def spin():\n    while True:\n        pass\n"
    tests = "from code_under_test import spin\n\ndef test_spin():\n    spin()\n"
    status, _ = run_pytest(code, tests)
    assert status == "timeout"


def test_runs_in_isolated_temp_dir():
    tests = (
        "import os\n"
        "def test_cwd():\n"
        "    assert sorted(f for f in os.listdir('.') if f.endswith('.py')) == "
        "['code_under_test.py', 'test_code.py']\n"
    )
    status, _ = run_pytest(CODE, tests)
    assert status == "pass"
