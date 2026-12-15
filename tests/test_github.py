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
    assert "No changed source lines" in render_comment(None)
    assert "couldn't run" in render_comment(None, error="baseline failed")


# --- PR bot robustness: comment first, test PR non-fatal ------------------------------------

import json  # noqa: E402

import pytest  # noqa: E402

from blitz import github  # noqa: E402


def test_action_posts_comment_before_opening_the_pr_and_pr_step_cannot_fail_the_job():
    import yaml
    from pathlib import Path
    steps = yaml.safe_load((Path(__file__).resolve().parent.parent / "action.yml").read_text())["runs"]["steps"]
    names = [s.get("name", s.get("uses", "")) for s in steps]
    comment = names.index("Post / update the sticky PR comment")
    pr = names.index("Open a PR with the verified tests")
    gate = names.index("Enforce min-score")
    assert comment < pr < gate
    assert steps[pr].get("continue-on-error") is True
    assert all("@v7" in s["uses"] for s in steps if "uses" in s)


@pytest.fixture
def gh_env(tmp_path, monkeypatch):
    data = {**DATA, "fix": {**DATA["fix"], "new_test_files": {"tests/test_blitz_p_m.py": "def test_blitz_0(): pass"}}}
    jf = tmp_path / "blitz.json"
    jf.write_text(json.dumps(data))
    out = tmp_path / "gh_output"
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    posted = []
    monkeypatch.setattr(github, "upsert_comment", lambda repo, pr, body, token: posted.append(body) or "https://c")
    return jf, out, posted


def test_open_pr_403_is_not_fatal_and_explains_in_the_comment(gh_env, monkeypatch, capsys):
    jf, out, posted = gh_env

    def forbidden(*a, **k):
        raise github.GitHubError("POST", "/repos/o/r/pulls", 403,
                                 "GitHub Actions is not permitted to create or approve pull requests.")
    monkeypatch.setattr(github, "open_test_pr", forbidden)
    rc = github.main(["open-pr", "--json", str(jf), "--pr", "1", "--head-ref", "feat"])
    assert rc == 0
    stdout = capsys.readouterr().out
    assert "::warning" in stdout and "Allow GitHub Actions to create and approve pull requests" in stdout
    [body] = posted
    assert "Couldn't open a PR with these tests" in body and "blitz-report" in body
    assert "Verified test for" in body          # the tests themselves are still in the comment
    assert not out.exists() or "url=" not in out.read_text()


def test_open_pr_any_error_is_not_fatal(gh_env, monkeypatch, capsys):
    jf, _, posted = gh_env
    monkeypatch.setattr(github, "open_test_pr", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("git push rejected")))
    assert github.main(["open-pr", "--json", str(jf), "--pr", "1", "--head-ref", "feat"]) == 0
    assert "git push rejected" in posted[0] and "::warning" in capsys.readouterr().out


def test_open_pr_success_updates_comment_with_link(gh_env, monkeypatch):
    jf, out, posted = gh_env
    monkeypatch.setattr(github, "open_test_pr", lambda *a, **k: "https://github.com/o/r/pull/2")
    assert github.main(["open-pr", "--json", str(jf), "--pr", "1", "--head-ref", "feat"]) == 0
    assert "url=https://github.com/o/r/pull/2" in out.read_text()
    assert "[Test PR with 1 verified tests](https://github.com/o/r/pull/2)" in posted[0]


def test_comment_post_failure_is_a_warning_not_a_crash(gh_env, monkeypatch, capsys):
    jf, _, _ = gh_env

    def boom(*a, **k):
        raise github.GitHubError("POST", "/x", 403, "Resource not accessible by integration")
    monkeypatch.setattr(github, "upsert_comment", boom)
    assert github.main(["comment", "--json", str(jf), "--pr", "1"]) == 0
    assert "::warning" in capsys.readouterr().out
