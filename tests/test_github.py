"""PR comment rendering (no network)."""

from blitz.github import MARKER, render_comment

DATA = {
    "run": {"score": 0, "total": 2, "caught": 0, "missed": 2},
    "mutants": [
        {"id": 0, "file": "src/p/m.py", "line": 3, "before": "  if x > 1:", "after": "  if x >= 1:", "status": "missed"},
        {"id": 1, "file": "src/p/m.py", "line": 5, "before": "  y = 1", "after": "  y = 2", "status": "missed"},
    ],
    "fix": {
        "score_after": 50, "likely_equivalent": 1, "adjusted_score_after": 100,
        "swarm": {"agents": 3, "bugs": 2, "attempts": 6, "wall_ms": 4200},
        "results": [
            {"id": 0, "file": "src/p/m.py", "line": 3, "verified": True, "reason": "Never checks x == 1.",
             "test_code": "def test_blitz_0():\n    assert f(1) is False", "breaking": {"call": "f(1)", "original": "False", "mutant": "True"}},
            {"id": 1, "file": "src/p/m.py", "line": 5, "verified": False,
             "equivalence": {"verdict": "likely_equivalent", "why": "y is unused"}},
        ],
    },
    "calls": [{"model": "accounts/fireworks/models/deepseek-v4p1-flash", "step": "s"}],
    "total_ms": 9000,
}


def test_comment_has_marker_table_details_and_footer():
    body = render_comment(DATA, artifact_url="https://a", test_pr_url="https://pr", run_url="https://run")
    assert body.startswith(MARKER)
    assert "**Score 0% → 50%**" in body and "adjusted 100%" in body
    assert "| ✅ | `src/p/m.py:3`" in body and "| ≡ | `src/p/m.py:5`" in body
    assert "<details><summary>✅ Verified test for `src/p/m.py:3` — breaking input <code>f(1)</code>" in body
    assert "[Test PR with 1 verified tests](https://pr)" in body and "[Full HTML report](https://a)" in body
    assert "deepseek-v4p1-flash" in body and "swarm 3×2 = 6 attempts" in body


def test_comment_no_changes_and_error():
    assert "No changed Python lines" in render_comment(None)
    assert "couldn't run" in render_comment(None, error="baseline failed")
