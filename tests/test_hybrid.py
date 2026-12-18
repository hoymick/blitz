"""Hybrid fast path: one-shot regression pass first (published as soon as it is verified), the
swarm concurrently, dedupe, and the whole-file fallback when changed lines have no mutants."""

import re
import subprocess
import textwrap

from blitz import fixer, hybrid
from blitz.fixer import SnippetTarget
from blitz.mutator import generate_mutants
from blitz.project import Project

CODE = "def can_vote(age):\n    if age >= 18:\n        return True\n    return False\n"
TESTS = ("from code_under_test import can_vote\n\n\ndef test_can_vote():\n"
         "    assert can_vote(30) is True\n    assert can_vote(10) is False\n")
REGRESSION = ("from code_under_test import can_vote\n\n\n"
              "def test_regression_boundary():\n    assert can_vote(18) is True\n")


def mutants():
    ms, _ = generate_mutants(CODE)
    return [m for m in ms if m["after"].strip() in ("if age > 18:", "return True", "return False")][:2]


class StubTarget(SnippetTarget):
    """SnippetTarget + a regression-pass verification result set by the test."""

    def __init__(self, code, tests, regression_ok=True, regression_detail=""):
        super().__init__(code, tests)
        self.regression_ok, self.regression_detail = regression_ok, regression_detail
        self.regression_checks = 0

    def verify_regression(self, test_code, targets):
        self.regression_checks += 1
        return self.regression_ok, self.regression_detail


def good_reply(mid):
    return (f"REASON: boundary.\n```python\nfrom code_under_test import can_vote\n\n"
            f"def test_blitz_{mid}_boundary():\n    assert can_vote(18) is True\n```\n")


def test_normalize_test_ignores_docstrings_and_whitespace():
    a = '"""doc"""\ndef test_x():\n    assert f(1) == 2\n'
    b = "\n\ndef test_x():\n\n    # comment\n    assert f(1) == 2\n"
    c = "def test_x():\n    assert f(1) == 3\n"
    assert hybrid.normalize_test(a) == hybrid.normalize_test(b) != hybrid.normalize_test(c)
    items = [{"n": 1, "c": a}, {"n": 2, "c": b}, {"n": 3, "c": c}]
    kept = hybrid.dedupe_by_code(items, code=lambda x: x["c"])
    assert [x["n"] for x in kept] == [1, 3]


def test_regression_pass_is_verified_first_and_published_immediately(monkeypatch):
    ms = mutants()
    calls = []

    def fake_chat(prompt, step, temperature=None, model=None, group=None, timeout=None):
        calls.append((step, group))
        if group == "regression":
            assert "Commit title" in prompt and "def can_vote" in prompt
            return REGRESSION, {"step": step, "model": "stub", "ms": 5, "tokens": {}, "group": group}
        mid = int(re.search(r"#(\d+)", step).group(1))
        return good_reply(mid), {"step": step, "model": "stub", "ms": 5, "tokens": {}, "group": group}

    monkeypatch.setattr(fixer.ai, "chat", fake_chat)
    target = StubTarget(CODE, TESTS)
    events = []
    summary = fixer.fix_flow(target, ms, ms, score_before=0, swarm=2, fast=True, emit=events.append,
                             regression_pass=True, regression_prompt="Commit title: x\n\n```python\ndef can_vote(age) ...")
    assert calls[0] == ("regression pass", "regression")          # the one-shot pass goes first
    assert target.regression_checks == 1
    reg = summary["results"][-1]
    assert reg["kind"] == "regression" and reg["verified"] and reg["test_code"].startswith("from code_under_test")
    assert summary["regression_pass"] == {"verified": True, "detail": None, "ms": reg["ms"]}
    reg_events = [e for e in events if e["type"] == "result" and e["result"].get("kind") == "regression"]
    assert len(reg_events) == 1 and reg_events[0]["result"]["verified"]
    assert summary["first_verified_ms"] is not None
    assert summary["status"] == "completed"


def test_regression_pass_rejected_is_not_published(monkeypatch):
    ms = mutants()

    def fake_chat(prompt, step, temperature=None, model=None, group=None, timeout=None):
        if group == "regression":
            return REGRESSION, {"step": step, "model": "stub", "ms": 5, "tokens": {}, "group": group}
        return "not a test", {"step": step, "model": "stub", "ms": 5, "tokens": {}, "group": group}

    monkeypatch.setattr(fixer.ai, "chat", fake_chat)
    target = StubTarget(CODE, TESTS, regression_ok=False, regression_detail="passes on every mutant")
    events = []
    summary = fixer.fix_flow(target, ms, ms, score_before=0, swarm=1, fast=True, emit=events.append,
                             regression_pass=True, regression_prompt="p")
    assert summary["regression_pass"]["verified"] is False
    assert "passes on every mutant" in summary["regression_pass"]["detail"]
    assert not [e for e in events if e["type"] == "result" and e["result"].get("kind") == "regression"]
    assert summary["results"][-1]["verified"] is False


def test_duplicate_regression_and_swarm_test_counted_once(monkeypatch):
    ms = [mutants()[0]]
    same = ("REASON: same test.\n```python\nfrom code_under_test import can_vote\n\n"
            "def test_blitz_%d_edge():\n    assert can_vote(18) is True\n```\n")

    def fake_chat(prompt, step, temperature=None, model=None, group=None, timeout=None):
        mid = ms[0]["id"]
        return same % mid, {"step": step, "model": "stub", "ms": 5, "tokens": {}, "group": group}

    monkeypatch.setattr(fixer.ai, "chat", fake_chat)
    target = StubTarget(CODE, TESTS)
    summary = fixer.fix_flow(target, ms, ms, score_before=0, swarm=1, fast=True, regression_pass=True,
                             regression_prompt="p")
    counted = [r for r in summary["results"] if r["verified"] and not r.get("duplicate")]
    assert len(counted) == 1 and summary["duplicates_removed"] == 1
    assert len([r for r in summary["results"] if r.get("duplicate")]) == 1


def test_plan_falls_back_to_the_whole_changed_file_when_changed_lines_have_no_mutants(tmp_path):
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "pkg"\nversion = "0"\ndependencies = []\n')
    (tmp_path / "src" / "pkg" / "__init__.py").write_text("")
    (tmp_path / "tests" / "test_fees.py").write_text("from pkg.fees import fee\n\n\ndef test_basic():\n    assert fee(3) == 11\n")
    fees = tmp_path / "src" / "pkg" / "fees.py"
    fees.write_text(textwrap.dedent('''\
        def fee(kg):
            if kg <= 0:
                raise ValueError("kg")
            return 5 + 2 * kg
    '''))
    git = lambda *a: subprocess.run(["git", "-C", str(tmp_path), *a], check=True, capture_output=True)  # noqa: E731
    git("init", "-q")
    git("-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
    # the "PR" only adds a comment line: no rule-based mutant can be planted on it
    fees.write_text("# shipping fee\ndef fee(kg):\n    if kg <= 0:\n        raise ValueError(\"kg\")\n    return 5 + 2 * kg\n")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "comment only")
    p = Project(tmp_path, include=["src/pkg/fees.py"], diff_ref="HEAD~1")
    try:
        muts = p.plan()
    finally:
        p.cleanup()
    assert p.diff_fallback is True and muts and all(m["file"] == "src/pkg/fees.py" for m in muts)
    assert any(m["line"] >= 2 for m in muts)      # mutants from the whole file, not the changed line


def test_fast_mode_verifies_a_candidate_on_its_own_test_file(tmp_path, monkeypatch):
    """Fast mode: the candidate is verified on its own test file (pass original, fail mutant),
    not by re-running the existing suite twice."""
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "pkg"\nversion = "0"\ndependencies = []\n')
    (tmp_path / "src" / "pkg" / "__init__.py").write_text("")
    (tmp_path / "src" / "pkg" / "fees.py").write_text("def fee(kg):\n    return 5 + 2 * kg\n")
    (tmp_path / "tests" / "test_fees.py").write_text("from pkg.fees import fee\n\n\ndef test_basic():\n    assert fee(0) == 5\n")
    p = Project(tmp_path, include=["src/pkg/fees.py"])
    calls = []
    real_pytest = p.pytest

    def spy(workspace, test_files, timeout, extra_args=()):
        calls.append(list(test_files))
        return real_pytest(workspace, test_files, timeout, extra_args)
    monkeypatch.setattr(p, "pytest", spy)
    try:
        p.setup()
        p.plan()
        p.file_baselines()
        p.run()
        missed = [m for m in p.judged if m["status"] == "missed"]
        assert missed
        target = p.target()
        target.deadline = None
        target.fast = False
        cand = "from pkg.fees import fee\n\n\ndef test_blitz_x():\n    assert fee(1) == 7\n"
        slow_ok, slow_detail = target.verify(cand, missed[0])
        assert slow_ok, slow_detail
        slow_calls = [c for c in calls if len(c) > 1]      # the slow path runs the existing suite + candidate
        assert slow_calls
        calls.clear()
        target.fast = True
        fast_ok, fast_detail = target.verify(cand, missed[0])
        assert fast_ok, fast_detail
        assert calls and all(len(c) == 1 and "blitz" in c[0] for c in calls)   # the candidate file only
    finally:
        p.cleanup()
