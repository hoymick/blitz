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


def test_check_include_and_fix_only_one_line(tmp_path, monkeypatch, capsys):
    """Editor integrations: `check --include FILE --json` and `fix --line FILE:LINE`."""
    import json as _json
    from blitz import ai, fixer
    from blitz.cli import main
    from tests.test_project import FEES
    (tmp_path / "src" / "shipcalc").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "shipcalc"\nversion = "0"\ndependencies = []\n')
    (tmp_path / "src" / "shipcalc" / "__init__.py").write_text("")
    (tmp_path / "src" / "shipcalc" / "fees.py").write_text(FEES)
    (tmp_path / "src" / "shipcalc" / "other.py").write_text("def two():\n    return 2\n")
    (tmp_path / "tests" / "test_fees.py").write_text(
        "from shipcalc.fees import shipping_fee\n\n\ndef test_basic():\n    assert shipping_fee(3) == 11\n")
    assert main(["check", str(tmp_path), "--include", "src/shipcalc/fees.py", "--json"]) == 0
    data = _json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert {m["file"] for m in data["missed_mutants"]} == {"src/shipcalc/fees.py"}

    asked = []

    def fake_chat(prompt, step, temperature=None, model=None, group=None):
        import re
        mid = re.search(r"test_blitz_(\d+)", prompt).group(1)
        asked.append(prompt)
        return (f"REASON: x.\n```python\nfrom shipcalc.fees import shipping_fee\n\n"
                f"def test_blitz_{mid}_at_20():\n    assert shipping_fee(20) == 45\n```\n",
                {"step": step, "model": "stub", "ms": 1, "tokens": {}})
    monkeypatch.setattr(fixer.ai, "chat", fake_chat)
    monkeypatch.setattr(ai, "is_enabled", lambda: True)
    out = tmp_path / "fix.json"
    assert main(["fix", str(tmp_path), "--include", "src/shipcalc/fees.py", "--no-smart", "--swarm", "1",
                 "--line", "src/shipcalc/fees.py:5", "--yes", "-q", "--json", str(out)]) == 0
    fix = _json.loads(out.read_text())["fix"]
    assert fix["results"] and all(r["line"] == 5 for r in fix["results"])
    assert all("line 5 was changed" in p for p in asked)
    assert (tmp_path / "tests" / "test_blitz_shipcalc_fees.py").exists()
