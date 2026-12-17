"""Repo-mode fixes from a real user run (fastapi-book-project): pinned pytest, include globs, errors."""

import subprocess

import pytest

from blitz import project, sandbox
from blitz.project import ProjectError, detect, explain_install_failure, match_include, project_python_version

PATHS = ["main.py", "api/router.py", "api/db/schemas.py", "api/routes/books.py", "core/config.py"]


@pytest.mark.parametrize("pattern, expected", [
    ("api/routes/*.py", ["api/routes/books.py"]),
    ("./api/routes/", ["api/routes/books.py"]),
    ("api/routes", ["api/routes/books.py"]),                    # a folder
    ("**/books.py", ["api/routes/books.py"]),
    ("api/**/*.py", ["api/db/schemas.py", "api/router.py", "api/routes/books.py"]),
    ("books.py", ["api/routes/books.py"]),                      # a file name
    ("myrepo/api/routes/*.py", ["api/routes/books.py"]),        # relative to the repo root (subfolder chosen)
    ("api\\routes\\*.py", ["api/routes/books.py"]),             # Windows separators
    ("nothing/*.py", []),                                       # never degrades to *.py
])
def test_include_patterns(pattern, expected):
    assert match_include(PATHS, [pattern])[pattern] == expected


def _repo(tmp_path, requirements="", init="", routes_init=""):
    (tmp_path / "api" / "routes").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "main.py").write_text("def app():\n    return 1\n")
    (tmp_path / "api" / "__init__.py").write_text(init)
    (tmp_path / "api" / "routes" / "__init__.py").write_text(routes_init)
    (tmp_path / "api" / "routes" / "books.py").write_text("def get_book(i):\n    if i < 0:\n        raise ValueError\n    return i\n")
    (tmp_path / "tests" / "test_books.py").write_text(
        "from api.routes.books import get_book\n\ndef test_get():\n    assert get_book(1) == 1\n")
    if requirements:
        (tmp_path / "requirements.txt").write_text(requirements)
    return tmp_path


def test_detect_applies_glob_skips_empty_inits_and_reports_matches(tmp_path):
    root = _repo(tmp_path, init='"""api package"""\nfrom . import routes\n__all__ = ["routes"]\n')
    info = detect(root)
    assert "api/__init__.py" not in info["sources"] and "api/routes/__init__.py" not in info["sources"]
    info = detect(root, ["api/routes/*.py"])
    assert info["sources"] == ["api/routes/books.py"]
    assert info["include_matches"] == {"api/routes/*.py": ["api/routes/books.py"]}
    with pytest.raises(ProjectError, match="No source file matches nothing/\\*.py.*api/routes/books.py"):
        detect(root, ["nothing/*.py"])


def test_install_failure_message_names_the_pin_and_shows_pips_tail():
    out = "\n".join(f"line {i}" for i in range(40)) + (
        "\nERROR: Cannot install pytest==8.3.4 and pytest==8.4.2 because these package versions have "
        "conflicting dependencies.\nERROR: ResolutionImpossible: for help visit https://pip.pypa.io/...")
    msg = explain_install_failure(out, ["pytest==8.3.4", "fastapi==0.115.8"])
    assert "Your requirements pin pytest 8.3.4; Blitz uses your version" in msg
    assert "ResolutionImpossible" in msg and "line 39" in msg and "line 5\n" not in msg   # only the tail
    msg2 = explain_install_failure(
        "  cargo:rerun-if-env-changed=PYO3_CROSS_LIB_DIR\n  ERROR: Failed building wheel for watchfiles\n"
        "  note: This error originates from a subprocess\nerror: failed-wheel-build-for-install\n"
        "× Failed to build installable wheels for some pyproject.toml based projects\n╰─> pydantic_core, watchfiles\n",
        [], python_hint="3.14")
    assert "failed to build or install on Python 3.14: watchfiles, pydantic_core" in msg2
    assert "--sandbox docker" in msg2 and "╰─> pydantic_core, watchfiles" in msg2


def test_project_python_version(tmp_path):
    (tmp_path / "runtime.txt").write_text("python-3.11.9\n")
    assert project_python_version(tmp_path) == "3.11"
    (tmp_path / "runtime.txt").unlink()
    (tmp_path / "pyproject.toml").write_text('[project]\nname="x"\nrequires-python = ">=3.9,<3.12"\n')
    assert project_python_version(tmp_path) == "3.11"


def test_venv_keeps_the_projects_pinned_pytest(tmp_path, monkeypatch):
    """Regression: requirements pin an older pytest; Blitz must not force its own version."""
    root = _repo(tmp_path / "repo", requirements="pytest==8.3.4\n")
    monkeypatch.setattr(project, "VENV_ROOT", tmp_path / "venvs")
    python, _, _ = project.ensure_venv(root)
    v = subprocess.run([python, "-c", "import pytest; print(pytest.__version__)"], capture_output=True, text=True)
    assert v.stdout.strip() == "8.3.4"


def test_sandbox_image_keeps_the_projects_pinned_pytest():
    if not sandbox.docker_available():
        pytest.skip("Docker isn't running")
    image = sandbox.python_project_image(["pytest==8.3.4", "iniconfig==2.0.0"])
    out = subprocess.run(["docker", "run", "--rm", image, "python", "-c", "import pytest; print(pytest.__version__)"],
                         capture_output=True, text=True)
    assert out.stdout.strip() == "8.3.4"
