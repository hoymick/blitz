"""Tests written by Blitz for `blitz.runner` (dogfood run, 2026-12-15), reviewed by hand.

Dropped in review: a test of the 10s default timeout that relied on a SIGALRM trick (slow and
Unix-only); that mutant (`TEST_TIMEOUT_SECONDS` 10 → 11) stays uncaught.
"""

from blitz.runner import eval_call, eval_call_on_code, safe_env


def test_blitz_safe_env_excludes_pip_settings_by_default(monkeypatch):
    monkeypatch.setenv("PIP_INDEX_URL", "https://example.invalid/simple")
    assert "PIP_INDEX_URL" not in safe_env()


def test_blitz_eval_call_returns_the_repr(tmp_path):
    assert eval_call("x = 1", "x + 2", cwd=tmp_path) == "3"


def test_blitz_eval_call_on_code_imports_the_snippet():
    code = "def add(a, b):\n    return a + b\n"
    assert eval_call_on_code(code, "from code_under_test import add", "add(2, 3)") == "5"
