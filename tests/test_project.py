"""Project mode on a generated mini project (no AI; uses the cached venv)."""

import subprocess
import textwrap

import pytest

from blitz import fixer, project
from blitz.project import Project, ProjectTarget, changed_lines, detect, merge_test_sources, module_name, run_project

FEES = textwrap.dedent('''\
    def shipping_fee(weight_kg, express=False):
        if weight_kg <= 0:
            raise ValueError("weight must be positive")
        fee = 5 + 2 * weight_kg
        if weight_kg > 20:
            fee = fee + 15
        if express:
            fee = fee * 2
        return round(fee, 2)
''')


@pytest.fixture()
def proj(tmp_path):
    (tmp_path / "src" / "shipcalc").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "shipcalc"\nversion = "0"\ndependencies = []\n')
    (tmp_path / "src" / "shipcalc" / "__init__.py").write_text("")
    (tmp_path / "src" / "shipcalc" / "fees.py").write_text(FEES)
    (tmp_path / "src" / "shipcalc" / "unused.py").write_text("def other(x):\n    return x + 1\n")
    (tmp_path / "tests" / "test_fees.py").write_text(
        "from shipcalc.fees import shipping_fee\n\n\ndef test_basic():\n    assert shipping_fee(3) == 11\n")
    return tmp_path


def test_detect_src_layout(proj):
    info = detect(proj)
    assert info["src_roots"] == ["src"]
    assert "src/shipcalc/fees.py" in info["sources"]
    assert info["tests"] == ["tests/test_fees.py"]
    assert module_name("src/shipcalc/fees.py", ["src"]) == "shipcalc.fees"
    assert module_name("pkg/__init__.py", ["."]) == "pkg"


def test_relevant_tests_by_import():
    imports = {"tests/test_a.py": {"pkg.a", "pkg.a.f"}, "tests/test_b.py": {"pkg.b"}, "tests/test_all.py": {"pkg"}}
    assert project.relevant_tests("pkg.a", imports) == ["tests/test_a.py", "tests/test_all.py"]


def test_relevant_tests_ignores_sibling_submodule_imports():
    mods = {"pkg", "pkg.a", "pkg.b"}
    imports = {
        "tests/test_b.py": {"pkg", "pkg.b"},              # from pkg import b  -> not a test of pkg.a
        "tests/test_reexport.py": {"pkg", "pkg.helper"},  # from pkg import helper (re-export) -> counts
        "tests/test_plain.py": {"pkg"},                   # import pkg -> counts
    }
    assert project.relevant_tests("pkg.a", imports, mods.__contains__) == [
        "tests/test_plain.py", "tests/test_reexport.py"]


def test_run_project_judges_mutants_with_relevant_tests(proj):
    out = run_project(proj, include=["fees.py"])
    run = out["run"]
    assert run["total"] == 12 and run["caught"] == 4 and run["missed"] == 8
    assert set(out["project"]["sources"]) == {"src/shipcalc/fees.py"}
    assert all(m["file"] == "src/shipcalc/fees.py" for m in out["mutants"])


def test_project_target_verifies_and_rescores(proj, monkeypatch):
    p = Project(proj, include=["fees.py"])
    try:
        p.setup()
        p.plan()
        p.file_baselines()
        p.run()
        missed = [m for m in p.judged if m["status"] == "missed" and m["after"].strip() == "if weight_kg >= 20:"]
        assert missed

        def fake_chat(prompt, step, temperature=None, model=None, group=None):
            mid = missed[0]["id"]
            return (f"REASON: boundary.\n```python\nfrom shipcalc.fees import shipping_fee\n\n"
                    f"def test_blitz_{mid}_at_20():\n    assert shipping_fee(20) == 45\n```\n",
                    {"step": step, "model": "stub", "ms": 1, "tokens": {}})

        monkeypatch.setattr(fixer.ai, "chat", fake_chat)
        summary = fixer.fix_flow(ProjectTarget(p), missed, [m for m in p.judged], 33, swarm=1)
        res = summary["results"][0]
        assert res["verified"]
        assert res["breaking"] == {"call": "shipping_fee(20)", "original": "45", "mutant": "60"}
        assert summary["score_after"] > 33
        files = p.new_test_files(summary["results"])
        assert list(files) == ["tests/test_blitz_shipcalc_fees.py"]
    finally:
        p.cleanup()


def test_diff_mode_only_changed_lines(proj):
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    git = lambda *a: subprocess.run(["git", "-C", str(proj), *a], check=True, capture_output=True, env={**env, "PATH": "/usr/bin:/bin:/usr/local/bin"})
    git("init", "-q")
    git("add", "-A")
    git("commit", "-q", "-m", "init")
    fees = proj / "src" / "shipcalc" / "fees.py"
    fees.write_text(fees.read_text().replace("fee = fee * 2", "fee = fee * 2  # express doubles"))
    lines, ref = changed_lines(proj, "HEAD")
    assert lines == {"src/shipcalc/fees.py": {8}}
    out = run_project(proj, diff_ref="HEAD")
    assert {m["line"] for m in out["mutants"]} == {8}
    assert out["project"]["diff"]["ref"] == "HEAD"


def test_merge_test_sources_dedupes_imports():
    merged = merge_test_sources([
        "from m import f\n\ndef test_blitz_1():\n    assert f(1) == 1\n",
        "import pytest\nfrom m import f\n\ndef test_blitz_2():\n    with pytest.raises(ValueError):\n        f(0)\n",
    ], "title")
    assert merged.count("from m import f") == 1 and "import pytest" in merged
    compile(merged, "x", "exec")



def test_merge_drops_duplicate_tests_and_redundant_inner_imports():
    a = "from shop.cart import cart_total\n\ndef test_blitz_1_boundary():\n    from shop.cart import cart_total\n\n    assert cart_total([(50.0, 1)], loyalty_years=3) == 45.0\n"
    b = "def test_blitz_2_exact_threshold():\n    from shop.cart import cart_total\n    assert cart_total([(50.0, 1)], loyalty_years=3) == 45.0\n"
    c = "from shop.cart import cart_total\n\ndef test_blitz_3_five_years():\n    assert cart_total([(100.0, 1)], loyalty_years=5) == 85.0\n"
    merged = merge_test_sources([a, b, c], "t")
    assert merged.count("def test_") == 2 and "test_blitz_2" not in merged
    assert merged.count("from shop.cart import cart_total") == 1
    assert "\n\n\n\n" not in merged and ":\n\n    assert" not in merged
    compile(merged, "merged", "exec")

def test_testpaths_limit_the_suite(proj):
    (proj / "bench").mkdir()
    (proj / "bench" / "test_slow.py").write_text("def test_x():\n    open('missing.txt')\n")
    (proj / "other").mkdir()
    (proj / "other" / "test_other.py").write_text("def test_y():\n    assert False\n")
    (proj / "pyproject.toml").write_text((proj / "pyproject.toml").read_text() + '\n[tool.pytest.ini_options]\ntestpaths = ["tests"]\n')
    assert detect(proj)["tests"] == ["tests/test_fees.py"]


def test_workspaces_never_contain_dotenv_secrets(proj):
    (proj / ".env").write_text("FIREWORKS_API_KEY=fw_secret\n")
    (proj / ".env.local").write_text("X=1\n")
    (proj / ".env.example").write_text("FIREWORKS_API_KEY=\n")
    ws = project.Workspaces(proj, 1)
    try:
        for root in [ws.base, *ws.paths]:
            assert not (root / ".env").exists() and not (root / ".env.local").exists()
        assert (ws.base / ".env.example").exists()
    finally:
        ws.cleanup()


def test_baseline_quarantines_failing_tests(proj):
    # a test that already fails on the unmodified code: quarantined (excluded from judging),
    # listed in the report as failing before Blitz ran — the run completes instead of aborting
    (proj / "tests" / "test_flaky.py").write_text(
        "from shipcalc.fees import shipping_fee\n\n\ndef test_always_fails():\n    assert shipping_fee(3) == 999\n")
    out = run_project(proj, include=["fees.py"])
    assert out["baseline_failures"] == ["tests/test_flaky.py::test_always_fails"]
    run = out["run"]
    assert run["total"] == 12 and run["caught"] == 4 and run["missed"] == 8  # same as the clean suite
    from blitz.report import render
    assert "failed before Blitz ran" in render(out) and "test_flaky.py" in render(out)


def test_baseline_aborts_when_nothing_passes(proj):
    (proj / "tests" / "test_fees.py").write_text(
        "from shipcalc.fees import shipping_fee\n\n\ndef test_basic():\n    assert shipping_fee(3) == 999\n")
    with pytest.raises(project.ProjectError, match="don't pass before mutation"):
        run_project(proj, include=["fees.py"])


def test_metadata_tree_copies_git_for_version_metadata(tmp_path):
    # version metadata often comes from git tags: the metadata build copy must see .git
    root = tmp_path
    (root / ".git").mkdir()
    (root / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    (root / "pyproject.toml").write_text('[project]\nname = "x"\n')
    dst = tmp_path / "build"
    project._metadata_tree(root, dst)
    assert (dst / "pyproject.toml").exists() and (dst / ".git" / "HEAD").exists()
    # a project without .git: nothing extra copied
    root2 = tmp_path / "nogit"
    root2.mkdir()
    (root2 / "setup.py").write_text("")
    dst2 = tmp_path / "build2"
    project._metadata_tree(root2, dst2)
    assert (dst2 / "setup.py").exists() and not (dst2 / ".git").exists()


def test_version_file_overlays(tmp_path):
    # generated version modules (hatch-vcs / setuptools-scm) exist only in the built wheel:
    # they are copied into every workspace copy; an unrelated package and an already-present
    # _version.py are ignored
    (tmp_path / "src" / "shipcalc").mkdir(parents=True)
    (tmp_path / "src" / "shipcalc" / "__init__.py").write_text("")
    site = tmp_path / "site-packages"
    (site / "shipcalc").mkdir(parents=True)
    (site / "shipcalc" / "_version.py").write_text("__version__ = '1.2.3'\n")
    (site / "unrelated").mkdir()
    (site / "unrelated" / "_version.py").write_text("x = 1\n")
    assert project.version_file_overlays(None, tmp_path, ["src"], site=site) == {
        "src/shipcalc/_version.py": "__version__ = '1.2.3'\n"}
    (tmp_path / "src" / "shipcalc" / "_version.py").write_text("local\n")
    assert project.version_file_overlays(None, tmp_path, ["src"], site=site) == {}


def test_docstring_only_smart_mutant_is_excluded_from_score(proj, monkeypatch):
    # a docstring-only mutant cannot change behaviour: it is not missed behaviour, so it is
    # excluded from the score, not judged, and the report says how many were excluded and why
    src = proj / "src" / "shipcalc" / "docs.py"
    src.write_text('def greet(name):\n    """Say hello to name."""\n    return "hi " + name\n')
    (proj / "tests" / "test_docs.py").write_text(
        'from shipcalc.docs import greet\n\n\ndef test_greet():\n    assert greet("a") == "hi a"\n')
    before_line = '    """Say hello to name."""'
    after_line = '    """Say hello to a name."""'

    def fake_smart(text, chat_fn, start_id=0, existing_codes=(), **kw):
        return ([{"id": 0, "line": 2, "before": before_line, "after": after_line,
                  "why": "docstring wording", "smart": True,
                  "code": text.replace(before_line, after_line)}], None, None)

    monkeypatch.setattr(project, "generate_smart_mutants", fake_smart)
    monkeypatch.setattr(project.ai, "is_enabled", lambda: True)
    out = run_project(proj, include=["docs.py"], smart=True)
    run = out["run"]
    assert run["excluded"] == {"docstring-only": 1} and run["excluded_total"] == 1
    excluded = [m for m in out["mutants"] if m["status"] == "excluded"]
    assert len(excluded) == 1 and excluded[0]["excluded"] == "docstring-only"
    assert project.excluded_lines(run) == ["1 excluded: docstring-only"]
    # the score counts only the mutants that can change behaviour (here: the rule-based one)
    counted = [m for m in out["mutants"] if m["status"] not in ("skipped", "uncompiled", "excluded")]
    assert run["total"] == len(counted) == 1
    assert run["caught"] + run["missed"] + run["timeouts"] == run["total"]
    from blitz.report import render
    html = render(out)
    assert "excluded: docstring-only" in html and "not counted in the score" in html
