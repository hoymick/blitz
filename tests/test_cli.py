"""CLI on a generated project (no AI: --no-smart, no fix)."""

import json

from blitz.cli import main
from tests.test_project import proj  # noqa: F401  (fixture)


def test_cli_run_json_html_and_min_score(proj, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.delenv("FIREWORKS_API_KEY", raising=False)
    out, report = tmp_path / "out.json", tmp_path / "r.html"
    code = main(["run", str(proj), "--no-smart", "--include", "fees.py", "--json", str(out),
                 "--html", str(report), "--min-score", "90", "-q"])
    assert code == 1                                 # 33% < 90%
    data = json.loads(out.read_text())
    assert data["run"]["score"] == 33 and data["run"]["total"] == 12
    assert "Blitz report" in report.read_text()
    assert main(["run", str(proj), "--no-smart", "--include", "fees.py", "--min-score", "30", "-q"]) == 0


def test_cli_project_error_exit_code(tmp_path):
    assert main(["run", str(tmp_path), "--no-smart", "-q"]) == 2   # no tests found
