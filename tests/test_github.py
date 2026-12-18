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
    gate = names.index("Gate: report the result and enforce min-score")
    assert comment < pr < gate
    assert steps[pr].get("continue-on-error") is True
    assert steps[gate].get("if") == "always()"
    assert all("@v7" in s["uses"] for s in steps if "uses" in s)
    action = yaml.safe_load((Path(__file__).resolve().parent.parent / "action.yml").read_text())
    assert action["inputs"]["budget-seconds"]["default"] == "120"     # fast PR path
    assert action["outputs"]["status"]["value"] == "${{ steps.gate.outputs.status }}"
    run_step = steps[names.index("Run Blitz on the changed lines")]["run"]
    assert "--budget-seconds" in run_step and "--fast" in run_step
    artifact = next(s for s in steps if s.get("id") == "artifact")
    assert artifact["uses"].startswith("actions/upload-artifact@v7") and "blitz-report" in artifact["with"]["name"]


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


# --- the result gate: completed / incomplete / failed / no eligible changes --------------------

def _data(**kw):
    d = {**DATA, "run": {**DATA["run"], "score": 80, "total": 10, "caught": 8, "missed": 2, "tested": 10,
                         "deferred": 0, "skipped": 0, "status": "completed"},
         "status": "completed", "budget": {"seconds": 120, "expired": False, "stage": None},
         "deferred": {"mutants": 0, "bugs": 0, "verified_tests": 0}}
    d.update(kw)
    return d


def test_gate_successful_score_passes_or_fails_on_min_score():
    res = github.classify(_data(), 0, "", "70")
    assert (res["status"], res["exit"], res["score"]) == ("completed", 0, 80)
    assert "80%" in res["message"] and "min-score 70%" in res["message"]
    res = github.classify(_data(), 0, "", "90")
    assert (res["status"], res["exit"]) == ("completed", 1)
    assert "below min-score 90%" in res["message"]
    assert github.classify(_data(), 0, "", "")["exit"] == 0          # no min-score: report only


def test_gate_failed_baseline_fails_with_or_without_min_score():
    stderr = "Traceback ...\n✗ The project's tests don't pass before mutation (baseline fail). Fix them first.\n"
    for min_score in ("", "70"):
        res = github.classify(None, 2, stderr, min_score)
        assert res["status"] == "failed" and res["exit"] == 1 and res["score"] is None
        assert "baseline fail" in res["message"]
    assert github.classify(_data(), 2, "boom", "70")["status"] == "failed"   # errored even with a partial json


def test_gate_budget_expired_run_is_incomplete_and_never_passes_min_score():
    expired = _data(status="incomplete",
                    run={**_data()["run"], "score": 50, "total": 8, "caught": 4, "tested": 8, "deferred": 4,
                         "skipped": 4, "status": "incomplete", "budget_expired": True},
                    budget={"seconds": 120, "expired": True, "stage": "mutation"},
                    deferred={"mutants": 4, "bugs": 2, "verified_tests": 1})
    res = github.classify(expired, 0, "", "70")
    assert (res["status"], res["exit"]) == ("incomplete", 1)
    assert "tested 8 mutants, deferred 4" in res["message"] and "cannot pass min-score 70%" in res["message"]
    res = github.classify(expired, 0, "", "")
    assert (res["status"], res["exit"]) == ("incomplete", 0)           # reported as incomplete, not as a pass
    assert "tested 8 mutants, deferred 4" in res["message"]
    # no score at all (budget ran out during the baseline) is incomplete too, never a completed score
    no_score = _data(run={**_data()["run"], "score": None, "total": 0, "tested": 0, "deferred": 6, "skipped": 6})
    res = github.classify(no_score, 0, "", "70")
    assert (res["status"], res["exit"]) == ("incomplete", 1)


def test_gate_no_eligible_changes_is_not_a_failure():
    stderr = "✗ No source files to mutate in the diff."
    for min_score in ("", "70"):
        res = github.classify(None, 2, stderr, min_score)
        assert (res["status"], res["exit"]) == ("no_changes", 0)


def test_gate_cli_writes_outputs_and_exit_code(tmp_path, monkeypatch, capsys):
    jf = tmp_path / "blitz.json"
    jf.write_text(json.dumps(_data()))
    out = tmp_path / "gh_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    assert github.main(["gate", "--json", str(jf), "--exit-code", "0", "--min-score", "70"]) == 0
    assert "status=completed" in out.read_text() and "score=80" in out.read_text()
    assert "::notice" in capsys.readouterr().out
    expired = _data(status="incomplete", run={**_data()["run"], "skipped": 3, "deferred": 3})
    jf.write_text(json.dumps(expired))
    out.write_text("")
    assert github.main(["gate", "--json", str(jf), "--exit-code", "0", "--min-score", "70"]) == 1
    assert "status=incomplete" in out.read_text()
    assert "::error" in capsys.readouterr().out
    jf.unlink()
    err = tmp_path / "stderr.txt"
    err.write_text("The project's tests don't pass before mutation (baseline fail).")
    assert github.main(["gate", "--json", str(jf), "--exit-code", "2", "--error-file", str(err)]) == 1
    assert "status=failed" in out.read_text()


def test_comment_shows_incomplete_run_with_counts_and_verified_tests():
    expired = _data(status="incomplete",
                    run={**_data()["run"], "score": 50, "total": 8, "caught": 4, "tested": 8, "deferred": 4,
                         "skipped": 4, "status": "incomplete"},
                    budget={"seconds": 120, "expired": True, "stage": "mutation"},
                    deferred={"mutants": 4, "bugs": 2, "verified_tests": 1},
                    fix={**DATA["fix"], "results": [
                        {**DATA["fix"]["results"][0], "verified": True},
                        {**DATA["fix"]["results"][1], "verified": False, "deferred": True, "equivalence": None}]})
    body = github.render_comment(expired)
    assert "**Incomplete run**" in body and "the 120s budget ran out during mutation" in body
    assert "Tested 8 mutants, deferred 4" in body and "1 verified test(s), 2 bug(s) deferred" in body
    assert "| ⏳ | `src/p/m.py:5`" in body
    assert "Verified test for `src/p/m.py:3`" in body
    no_changes = github.render_comment(None)
    assert "no eligible changes" in no_changes and "No changed source lines" in no_changes


def test_open_test_pr_is_a_draft_with_the_verified_tests(gh_env, monkeypatch):
    jf, _, _ = gh_env
    data = json.loads(jf.read_text())
    posted = {}
    monkeypatch.setattr(github, "_git", lambda *a, **k: "")
    def fake_request(method, path, token, body=None):
        if method == "POST":
            posted.update(body)
            return {"html_url": "https://github.com/o/r/pull/9"}
        return []
    monkeypatch.setattr(github, "_request", fake_request)
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        (github.Path(d) / "tests").mkdir()
        (github.Path(d) / "tests" / "test_blitz_p_m.py").write_text("def test_blitz_0(): pass")
        url = github.open_test_pr(data, "o/r", 1, "feat", ".", "t", workdir=d)
    assert url == "https://github.com/o/r/pull/9"
    assert posted["draft"] is True and posted["head"] == "blitz/tests-for-pr-1" and "verified" in posted["body"]
