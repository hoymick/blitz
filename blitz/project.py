"""Project mode: run Blitz on a real Python project folder.

A Project is a folder copied into an isolated temp workspace:
  * detect sources (src/ layout or flat), tests, config files, conftest.py
  * an isolated venv per project, cached in ~/.blitz/venvs by a hash of the
    dependency spec; the project's own code is NOT installed — it is put on
    PYTHONPATH from the workspace, so mutated copies always shadow it
  * baseline: the test suite must pass before any mutation
  * mutate one file at a time; each mutant runs only the tests that import
    the mutated module (static import scan), else the whole suite
  * one workspace copy per parallel worker
  * the same AST + smart-mutant + swarm + verification code paths as the web
    app (ProjectTarget implements the fixer's target interface)

Every subprocess gets a whitelisted environment (runner.safe_env): no API
keys or tokens ever reach the project's code.
"""

import ast
import configparser
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from pathlib import Path

from blitz import ai, fixer
from blitz.mutator import classify_mutant, generate_mutants
from blitz.runner import eval_call, safe_env
from blitz.smart_mutants import generate_smart_mutants

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None

VENV_ROOT = Path(os.environ.get("BLITZ_HOME") or Path.home() / ".blitz") / "venvs"
INSTALL_TIMEOUT = 300
DEFAULT_MAX_FILES = 20
DEFAULT_MAX_MUTANTS_PER_FILE = 40
DEFAULT_BUDGET_SECONDS = 1800
DEFAULT_BASELINE_TIMEOUT = 300

EXCLUDE_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "env", ".env", ".tox", ".nox", "node_modules",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "build", "dist", "site",
    "site_src", "docs", "doc", "examples", "example", "benchmarks", "benchmark", ".github",
    ".eggs", "htmlcov", "scripts", "bench",
}
CONFIG_NAMES = ("pyproject.toml", "setup.cfg", "setup.py", "tox.ini", "pytest.ini")
_STATUS_MAP = {"fail": "caught", "pass": "missed", "timeout": "timeout", "compile_error": "uncompiled",
               "zero_tests": "error"}


class ProjectError(Exception):
    """A clear, user-facing problem (install failed, baseline red, ...)."""


class BudgetExpired(ProjectError):
    """The end-to-end budget ran out before the work finished (a fast-path run is incomplete)."""

# Mutants excluded from the behaviour score because they cannot change behaviour. Every report
# shows how many were excluded and why, so a higher score is not mistaken for better coverage.
EXCLUDED_LABELS = {
    "docstring-only": "docstring-only",
    "type-only": "type-only, not checked by a runtime test runner",
}


def excluded_lines(summary):
    """Human-readable 'N excluded: reason' parts from a run summary (empty when none)."""
    parts = []
    for reason, n in sorted((summary.get("excluded") or {}).items()):
        if n:
            parts.append(f"{n} excluded: {EXCLUDED_LABELS.get(reason, reason)}")
    return parts


# --- detection -----------------------------------------------------------------

def _is_test_file(rel):
    name = rel.name
    return name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py")) \
        or (name == "conftest.py")


def pytest_testpaths(root):
    """`testpaths` from pyproject / pytest.ini / tox.ini / setup.cfg (first one wins), or None."""
    root = Path(root)
    pyproject = root / "pyproject.toml"
    if pyproject.exists() and tomllib:
        try:
            opts = tomllib.loads(pyproject.read_text()).get("tool", {}).get("pytest", {}).get("ini_options", {})
            tp = opts.get("testpaths")
            if tp:
                return [tp] if isinstance(tp, str) else list(tp)
        except Exception:  # noqa: BLE001
            pass
    for name, section in (("pytest.ini", "pytest"), ("tox.ini", "pytest"), ("setup.cfg", "tool:pytest")):
        f = root / name
        if f.exists():
            cp = configparser.ConfigParser()
            try:
                cp.read(f)
            except configparser.Error:
                continue
            if cp.has_option(section, "testpaths"):
                return cp.get(section, "testpaths").split()
    return None


def _walk_py(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDE_DIRS and not d.startswith("."))
        for f in sorted(filenames):
            if f.endswith(".py"):
                yield Path(dirpath, f).relative_to(root)


def detect(root, include=None):
    """Inspect a project folder. `include` = optional list of glob patterns for sources."""
    root = Path(root).resolve()
    if not root.is_dir():
        raise ProjectError(f"Not a folder: {root}")
    all_py = list(_walk_py(root))
    tests = [p for p in all_py if _is_test_file(p) and p.name != "conftest.py"]
    testpaths = pytest_testpaths(root)
    if testpaths:  # the project's own definition of its suite
        roots = [Path(t.strip("/")) for t in testpaths]
        tests = [p for p in tests if any(r == Path(".") or p.parts[: len(r.parts)] == r.parts for r in roots)]
    conftests = [p for p in all_py if p.name == "conftest.py"]
    test_dirs = {p.parts[0] for p in tests if len(p.parts) > 1 and p.parts[0] in ("tests", "test", "testing")}

    src_roots = [Path("src")] if (root / "src").is_dir() else [Path(".")]
    sources = []
    for p in all_py:
        if p in tests or p.name in ("conftest.py", "setup.py", "noxfile.py", "fabfile.py"):
            continue
        if p.parts[0] in test_dirs or "tests" in p.parts[:-1] or "test" in p.parts[:-1]:
            continue
        if src_roots == [Path("src")] and p.parts[0] != "src":
            continue
        sources.append(p)
    sources = [p for p in sources if not _trivial_init(root / p)]
    include_matches = None
    if include:
        include_matches = match_include([str(p) for p in sources], include)
        wanted = {f for files in include_matches.values() for f in files}
        if not wanted:
            raise ProjectError(f"No source file matches {', '.join(include)}. Files Blitz can mutate here: "
                               + ", ".join(str(p) for p in sources[:15]) + (" …" if len(sources) > 15 else ""))
        sources = [p for p in sources if str(p) in wanted]
    configs = [n for n in CONFIG_NAMES if (root / n).exists()]
    reqs = sorted(str(p.relative_to(root)) for p in [*root.glob("*requirements*.txt"), *root.glob("requirements/*.txt")])
    return {
        "root": str(root),
        "src_roots": [str(s) for s in src_roots],
        "sources": [str(p) for p in sources],
        "tests": [str(p) for p in tests],
        "conftests": [str(p) for p in conftests],
        "configs": configs,
        "requirements": reqs,
        "testpaths": testpaths,
        "include_matches": include_matches,
    }


def _trivial_init(path):
    """An __init__.py with nothing to mutate (only imports, docstrings, __all__): skip it."""
    if path.name != "__init__.py":
        return False
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return False
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue
        if isinstance(node, ast.Assign) and all(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            continue
        return False
    return True


def _glob_match(path, pattern):
    import fnmatch
    candidates = {pattern}
    if "**/" in pattern:                       # `**/` may also match zero folders
        candidates.add(pattern.replace("**/", ""))
    for pat in candidates:
        if fnmatch.fnmatch(path, pat):
            return True
        if "/" not in pat and fnmatch.fnmatch(path.rsplit("/", 1)[-1], pat):
            return True
    return False


def match_include(paths, patterns):
    """{pattern: [matching paths]}. Patterns are globs relative to the project folder (`*`, `**`,
    `?`), a folder (`api/routes`, `api/routes/`), or a file name. A pattern written relative to
    the repo root still works when a subfolder was chosen (leading folders are tried off)."""
    out = {}
    paths = [p.replace("\\", "/") for p in paths]
    for raw in patterns:
        pat = raw.strip().replace("\\", "/")
        while pat.startswith("./"):
            pat = pat[2:]
        pat = pat.lstrip("/")
        hits = []
        if pat:
            variants = [pat]
            parts = pat.rstrip("/").split("/")
            # repo-root-relative patterns when a subfolder was chosen: drop leading folders, but
            # never down to a bare wildcard (`nothing/*.py` must not become `*.py`)
            variants += ["/".join(parts[i:]) + ("/" if pat.endswith("/") else "")
                         for i in range(1, len(parts) - 1)]
            for v in variants:
                folder = v.rstrip("/")
                has_glob = any(c in v for c in "*?[")
                is_dir = v.endswith("/") or (not has_glob and "." not in folder.rsplit("/", 1)[-1])
                for p in paths:
                    if _glob_match(p, v) or (is_dir and p.startswith(folder + "/")):
                        hits.append(p)
                if hits:
                    break
        out[raw] = sorted(set(hits))
    return out


def module_name(rel_source, src_roots):
    """'src/pkg/mod.py' -> 'pkg.mod' ; 'pkg/__init__.py' -> 'pkg'."""
    p = Path(rel_source)
    for s in src_roots:
        s = Path(s)
        if s != Path(".") and p.parts[: len(s.parts)] == s.parts:
            p = Path(*p.parts[len(s.parts):])
            break
    parts = list(p.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def test_imports(path):
    """Absolute module names imported by a test file."""
    try:
        tree = ast.parse(Path(path).read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return set()
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module)
            names.update(f"{node.module}.{a.name}" for a in node.names)
    return names


def relevant_tests(module, test_import_map, is_module=None):
    """Tests importing the module, a submodule of it, or one of its parent packages.

    A parent-package import only counts if it could reach the module: `import pkg`, or
    `from pkg import name` where `name` is not itself a submodule (it may be re-exported
    from `pkg/__init__`). `from pkg import other_submodule` does not count, so
    `from blitz import ai` isn't treated as a test of `blitz.mutator`. `is_module(name)`
    says whether a dotted name is a source module; without it every parent import counts.
    """
    hits = []
    for test, names in test_import_map.items():
        for n in names:
            if n == module or n.startswith(module + "."):
                hits.append(test)
                break
            if module.startswith(n + "."):
                children = [c for c in names if c.startswith(n + ".") and c.count(".") == n.count(".") + 1]
                if is_module is None or not children or any(not is_module(c) for c in children):
                    hits.append(test)
                    break
    return sorted(hits)


def module_exists(root, src_roots, name):
    """Is the dotted `name` a module or package under one of the source roots?"""
    rel = Path(*name.split("."))
    for s in src_roots:
        base = Path(root) / s / rel
        if base.with_suffix(".py").is_file() or (base / "__init__.py").is_file():
            return True
    return False


# --- git diff (diff mode) -------------------------------------------------------

def changed_lines(root, ref=None, patterns=("*.py",)):
    """{relpath: set(line numbers)} of added/changed lines in matching files vs `ref`."""
    root = Path(root)
    if ref is None:
        ref = "origin/main" if _git_ok(root, "rev-parse", "--verify", "-q", "origin/main") else "HEAD~1"
    try:
        out = subprocess.run(["git", "-C", str(root), "diff", "-U0", "--relative", "--no-color", ref, "--", *patterns],
                             capture_output=True, text=True, timeout=60, env=safe_env({"GIT_TERMINAL_PROMPT": "0"}))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ProjectError(f"git diff failed: {exc}") from exc
    if out.returncode != 0:
        raise ProjectError(f"git diff {ref} failed: {out.stderr.strip()[:300]}")
    result, current = {}, None
    for line in out.stdout.splitlines():
        if line.startswith("+++ "):
            path = line[4:].strip()
            current = None if path == "/dev/null" else path[2:] if path.startswith("b/") else path
            if current:
                result.setdefault(current, set())
        elif line.startswith("@@") and current:
            m = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if m:
                start, count = int(m.group(1)), int(m.group(2) or 1)
                result[current].update(range(start, start + count))
    # untracked new files (e.g. just written by a coding agent) are entirely "changed"
    try:
        new = subprocess.run(["git", "-C", str(root), "ls-files", "--others", "--exclude-standard", "--", *patterns],
                             capture_output=True, text=True, timeout=60, env=safe_env({"GIT_TERMINAL_PROMPT": "0"}))
        for rel in new.stdout.splitlines() if new.returncode == 0 else []:
            try:
                n = len((root / rel).read_text(encoding="utf-8", errors="replace").splitlines())
            except OSError:
                continue
            if n:
                result.setdefault(rel, set()).update(range(1, n + 1))
    except (OSError, subprocess.TimeoutExpired):
        pass
    return {k: v for k, v in result.items() if v}, ref


def _git_ok(root, *args):
    try:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=30,
                              env=safe_env()).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


# --- dependencies + cached venv ---------------------------------------------------

def dependency_spec(root):
    """(requirement strings, requirement files) for the project's runtime + test deps."""
    root = Path(root)
    reqs, files = [], []
    pyproject = root / "pyproject.toml"
    if pyproject.exists() and tomllib:
        try:
            data = tomllib.loads(pyproject.read_text())
        except Exception:  # noqa: BLE001 - malformed pyproject: ignore
            data = {}
        proj = data.get("project", {})
        reqs += [r for r in proj.get("dependencies", []) if isinstance(r, str)]
        for extra in ("test", "tests", "testing", "dev"):
            reqs += [r for r in proj.get("optional-dependencies", {}).get(extra, []) if isinstance(r, str)]
        for group in ("test", "tests", "testing", "dev"):
            reqs += [r for r in data.get("dependency-groups", {}).get(group, []) if isinstance(r, str)]
        poetry = data.get("tool", {}).get("poetry", {})
        for name, spec in {**poetry.get("dependencies", {}), **poetry.get("dev-dependencies", {})}.items():
            if name.lower() != "python" and isinstance(spec, str):
                reqs.append(name if spec in ("*", "") else f"{name}")
    setup_cfg = root / "setup.cfg"
    if setup_cfg.exists():
        cp = configparser.ConfigParser()
        try:
            cp.read(setup_cfg)
            if cp.has_option("options", "install_requires"):
                reqs += [l.strip() for l in cp.get("options", "install_requires").splitlines() if l.strip()]
            for extra in ("test", "tests", "testing"):
                if cp.has_option("options.extras_require", extra):
                    reqs += [l.strip() for l in cp.get("options.extras_require", extra).splitlines() if l.strip()]
        except configparser.Error:
            pass
    for pattern in ("*requirements*.txt", "requirements/*.txt"):
        for f in sorted(root.glob(pattern)):
            files.append(f)
    # the project itself is on PYTHONPATH, never installed; drop self-references
    name = None
    if pyproject.exists() and tomllib:
        try:
            name = (tomllib.loads(pyproject.read_text()).get("project", {}) or {}).get("name")
        except Exception:  # noqa: BLE001
            name = None
    norm = lambda s: re.split(r"[\s\[<>=!~;@]", s.strip(), 1)[0].lower().replace("_", "-")
    reqs = sorted({r for r in reqs if r and not r.startswith(("-e", ".")) and (not name or norm(r) != norm(name))})
    return reqs, files


def _project_name(root):
    root = Path(root)
    pyproject = root / "pyproject.toml"
    if pyproject.exists() and tomllib:
        try:
            name = (tomllib.loads(pyproject.read_text()).get("project", {}) or {}).get("name")
            if name:
                return name
        except Exception:  # noqa: BLE001
            pass
    return root.resolve().name


def _clean_requirements_file(path, dest_dir):
    """Copy a requirements file without editable/self installs; keep -r includes resolvable."""
    out = dest_dir / f"req-{uuid.uuid4().hex[:8]}.txt"
    lines = []
    for raw in path.read_text(errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(("-e", ".", "--editable")):
            continue
        if line.startswith(("-r", "--requirement", "-c", "--constraint")):
            parts = line.split(maxsplit=1)
            if len(parts) == 2:
                inc = (path.parent / parts[1]).resolve()
                if inc.exists():
                    lines.append(f"{parts[0]} {_clean_requirements_file(inc, dest_dir)}")
            continue
        lines.append(line)
    out.write_text("\n".join(lines) + "\n")
    return out


def _pinned(reqs, files, name):
    """The version the project pins for `name` (e.g. 'pytest' -> '8.3.4'), if any."""
    lines = list(reqs)
    for f in files:
        try:
            lines += f.read_text(errors="replace").splitlines()
        except OSError:
            pass
    for line in lines:
        m = re.match(rf"\s*{re.escape(name)}\s*==\s*([\w.]+)", line, re.I)
        if m:
            return m.group(1)
    return None


def project_python_version(root):
    """A concrete 'X.Y' from runtime.txt / .python-version / requires-python, or None."""
    root = Path(root)
    for name in ("runtime.txt", ".python-version"):
        f = root / name
        if f.exists():
            m = re.search(r"(3\.\d+)", f.read_text(errors="replace"))
            if m:
                return m.group(1)
    py = root / "pyproject.toml"
    if py.exists() and tomllib:
        try:
            spec = tomllib.loads(py.read_text()).get("project", {}).get("requires-python") or ""
        except Exception:  # noqa: BLE001
            spec = ""
        upper = re.search(r"<\s*3\.(\d+)", spec)
        if upper:
            return f"3.{int(upper.group(1)) - 1}"
        lower = re.search(r">=?\s*(3\.\d+)", spec)
        if lower:
            return lower.group(1)
    return None


def explain_install_failure(output, reqs=(), files=(), root=None, python_hint=None):
    """Plain-English hint + pip's real output (its summary lines first, then the last lines)."""
    text = output or ""
    lines = [l for l in text.splitlines() if l.strip()]
    key = [l for l in lines if re.match(r"\s*(ERROR|error:|×|╰─>|note: This error)", l)]
    tail = "\n".join((key[-8:] + ["…"] if key else []) + lines[-12:])
    hints = []
    pinned = _pinned(reqs, files, "pytest")
    if "ResolutionImpossible" in text or "conflicting dependencies" in text:
        if pinned and "pytest" in text:
            hints.append(f"Your requirements pin pytest {pinned}; Blitz uses your version (it only adds pytest "
                         "when the project doesn't have one).")
        else:
            hints.append("pip couldn't find versions of your requirements that work together (a version conflict).")
    failed = re.findall(r"Failed building wheel for ([\w.\-]+)", text)
    summary = re.search(r"Failed to build installable wheels[^\n]*\n\s*╰─>\s*([^\n]+)", text)
    if summary:
        failed += [x.strip() for x in summary.group(1).split(",")]
    for pat in (r"No matching distribution found for ([\w.\-<>=!~]+)",
                r"Could not find a version that satisfies the requirement ([\w.\-<>=!~]+)"):
        failed += re.findall(pat, text)
    failed = list(dict.fromkeys(f for f in failed if len(f) > 1))
    py = python_hint or f"{sys.version_info.major}.{sys.version_info.minor}"
    if failed:
        hints.append(f"These packages failed to build or install on Python {py}: {', '.join(failed)}. "
                     "Pinned old versions often have no wheels for a newer Python: pin the Python version in "
                     "runtime.txt / .python-version, or run with --sandbox docker (Python "
                     f"{getattr(__import__('blitz.sandbox', fromlist=['x']), 'DEFAULT_PYTHON', '3.12')}).")
    if root is not None and (ver := project_python_version(root)):
        hints.append(f"The project declares Python {ver}.")
    head = "Installing the project's dependencies failed. " + (" ".join(hints) if hints else "")
    return f"{head.strip()}\n\npip's output (summary, then the last lines):\n{tail}"


def ensure_venv(root, emit=None):
    """Create (or reuse) a cached venv with pytest + the project's deps. Returns its python."""
    emit = emit or (lambda ev: None)
    reqs, files = dependency_spec(root)
    h = hashlib.sha256()
    h.update(sys.version.encode())
    h.update(_project_name(root).encode())
    h.update("\n".join(reqs).encode())
    for f in files:
        h.update(f.name.encode() + f.read_bytes())
    if (root / ".git").is_dir():   # metadata is now built with .git (see below): don't reuse old venvs
        h.update(b"meta-build-with-git")
    key = h.hexdigest()[:16]
    venv = VENV_ROOT / key
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    marker = venv / ".blitz-ok"
    if marker.exists() and python.exists():
        emit({"type": "status", "message": f"Reusing cached venv {key} ({len(reqs)} deps)"})
        return str(python), key, True
    if venv.exists():
        shutil.rmtree(venv, ignore_errors=True)
    VENV_ROOT.mkdir(parents=True, exist_ok=True)
    emit({"type": "status", "message": f"Creating venv {key} and installing {len(reqs)} deps + pytest…"})
    started = time.perf_counter()
    try:
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True, capture_output=True,
                       timeout=120, env=safe_env())
        # The project's own requirements first, exactly as pinned. Blitz's helpers (pytest) come
        # second and only if missing, unpinned, so they never fight the project's pins.
        with tempfile.TemporaryDirectory(prefix="blitz-req-") as tmp:
            args = [str(python), "-m", "pip", "install", "-q", "--disable-pip-version-check"] + reqs
            for f in files:
                args += ["-r", str(_clean_requirements_file(f, Path(tmp)))]
            if len(args) > 6:
                remaining = INSTALL_TIMEOUT - (time.perf_counter() - started)
                res = subprocess.run(args, capture_output=True, text=True, timeout=max(30, remaining),
                                     env=safe_env(for_pip=True), cwd=tmp)
                if res.returncode != 0:
                    raise ProjectError(explain_install_failure((res.stdout or "") + (res.stderr or ""),
                                                              reqs, files, root))
        has_pytest = subprocess.run([str(python), "-c", "import pytest"], capture_output=True,
                                    env=safe_env()).returncode == 0
        if not has_pytest:
            remaining = INSTALL_TIMEOUT - (time.perf_counter() - started)
            res = subprocess.run([str(python), "-m", "pip", "install", "-q", "--disable-pip-version-check", "pytest"],
                                 capture_output=True, text=True, timeout=max(30, remaining), env=safe_env(for_pip=True))
            if res.returncode != 0:
                raise ProjectError(explain_install_failure((res.stdout or "") + (res.stderr or ""), reqs, files, root))
        # Also install the project itself (no deps) so tests that read its package metadata work.
        # Its code is still imported from the workspace copy on PYTHONPATH, which shadows this install.
        if any((Path(root) / n).exists() for n in ("pyproject.toml", "setup.py", "setup.cfg")):
            remaining = INSTALL_TIMEOUT - (time.perf_counter() - started)
            # build from a throwaway copy: pip writes *.egg-info / build/ next to the sources,
            # and Blitz must never change the user's project
            build_root = Path(tempfile.mkdtemp(prefix="blitz-meta-"))
            try:
                try:
                    _metadata_tree(root, build_root / "p")
                except OSError as tree_exc:
                    emit({"type": "status",
                          "message": f"Couldn't prepare the metadata build copy (continuing): {tree_exc}"})
                else:
                    meta = subprocess.run([str(python), "-m", "pip", "install", "-q", "--no-deps",
                                           "--disable-pip-version-check", str(build_root / "p")],
                                          capture_output=True, text=True, timeout=max(30, remaining),
                                          env=safe_env(for_pip=True))
                    if meta.returncode != 0:
                        emit({"type": "status", "message": "Couldn't install the project's own metadata (continuing)."})
            except subprocess.TimeoutExpired:
                emit({"type": "status", "message": "Installing the project's metadata timed out (continuing)."})
            finally:
                shutil.rmtree(build_root, ignore_errors=True)
    except subprocess.TimeoutExpired as exc:
        shutil.rmtree(venv, ignore_errors=True)
        raise ProjectError(f"Installing dependencies took longer than {INSTALL_TIMEOUT}s.") from exc
    except subprocess.CalledProcessError as exc:
        shutil.rmtree(venv, ignore_errors=True)
        raise ProjectError(f"Creating the venv failed: {exc.stderr[-500:] if exc.stderr else exc}") from exc
    except ProjectError:
        shutil.rmtree(venv, ignore_errors=True)
        raise
    marker.write_text(json.dumps({"requirements": reqs, "files": [f.name for f in files]}))
    emit({"type": "status", "message": f"Venv ready in {time.perf_counter() - started:.1f}s"})
    return str(python), key, False


# --- workspaces ------------------------------------------------------------------

_SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", "venv", ".tox", ".nox", "node_modules", "target",
              ".mypy_cache", ".ruff_cache"}
_SAFE_ENV_FILES = {".env.example", ".env.sample", ".env.template", ".env.dist"}


def is_secret_file(name):
    """Dotenv files hold keys (FIREWORKS_API_KEY, ...): never copy them where user code runs."""
    return (name == ".env" or name.startswith(".env.") or name.endswith(".env")) and name not in _SAFE_ENV_FILES


def _copy_tree(src, dst):
    def ignore(d, names):
        return [n for n in names if n in _SKIP_DIRS or is_secret_file(n)]
    shutil.copytree(src, dst, ignore=ignore, symlinks=True)


def _metadata_tree(root, dst):
    """The throwaway copy pip builds the project's metadata from. It also gets `.git`:
    version metadata often comes from git tags (setuptools-git-versioning, setuptools-scm,
    hatch-vcs), and without it the build silently falls back to a placeholder like 0.0.1."""
    _copy_tree(root, dst)
    if (Path(root) / ".git").is_dir():
        shutil.copytree(Path(root) / ".git", dst / ".git", symlinks=True)


def _site_packages(python):
    try:
        res = subprocess.run([python, "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
                             capture_output=True, text=True, timeout=30, env=safe_env())
    except (OSError, subprocess.TimeoutExpired):
        return None
    p = (res.stdout or "").strip()
    return Path(p) if res.returncode == 0 and p else None


def version_file_overlays(python, root, src_roots, site=None):
    """{relpath: text} for generated version modules (hatch-vcs / setuptools-scm write
    `<pkg>/_version.py` only into the built wheel). The workspace copy shadows the installed
    package on PYTHONPATH, so `from pkg._version import __version__` would fail there. These
    files are copied into every workspace copy at setup; the user's project is never touched."""
    site = Path(site) if site is not None else _site_packages(python)
    if site is None or not site.is_dir():
        return {}
    root = Path(root)
    out = {}
    for src_root in (["."] if not src_roots else list(src_roots)):
        for vf in site.glob("*/_version.py"):
            pkg_dir = root / src_root / vf.parent.name
            if (pkg_dir / "__init__.py").exists() and not (pkg_dir / "_version.py").exists():
                try:
                    rel = (pkg_dir / "_version.py").relative_to(root)
                except ValueError:
                    continue
                try:
                    out[str(rel).replace("\\", "/")] = vf.read_text(errors="replace")
                except OSError:
                    continue
    return out


class Workspaces:
    """A pool of identical project copies, one per parallel worker."""

    def __init__(self, root, n):
        self.tmp = Path(tempfile.mkdtemp(prefix="blitz-project-"))
        self.base = self.tmp / "base"
        _copy_tree(root, self.base)
        self.copies = queue.Queue()
        self.paths = []
        for i in range(n):
            p = self.tmp / f"w{i}"
            shutil.copytree(self.base, p, symlinks=True)
            self.paths.append(p)
            self.copies.put(p)

    @contextmanager
    def acquire(self):
        p = self.copies.get()
        try:
            yield p
        finally:
            self.copies.put(p)

    def write_everywhere(self, rel, text):
        for p in [self.base, *self.paths]:
            target = p / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)

    def cleanup(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


@contextmanager
def swapped(workspace, rel, new_text):
    """Temporarily replace one file inside a worker copy."""
    path = workspace / rel
    original = path.read_text(encoding="utf-8")
    path.write_text(new_text, encoding="utf-8")
    try:
        yield
    finally:
        path.write_text(original, encoding="utf-8")


# --- the project ---------------------------------------------------------------------

class Project:
    def __init__(self, root, include=None, max_files=DEFAULT_MAX_FILES,
                 max_mutants_per_file=DEFAULT_MAX_MUTANTS_PER_FILE, workers=None,
                 baseline_timeout=DEFAULT_BASELINE_TIMEOUT, diff_ref=None, emit=None):
        self.root = Path(root).resolve()
        self.emit = emit or (lambda ev: None)
        self.info = detect(self.root, include)
        if not self.info["tests"]:
            raise ProjectError("No test files found (looked for test_*.py / *_test.py).")
        self.diff = None
        if diff_ref is not None:
            lines, ref = changed_lines(self.root, None if diff_ref == "auto" else diff_ref)
            self.diff = {"ref": ref, "lines": {k: sorted(v) for k, v in lines.items()}}
            self.info["sources"] = [s for s in self.info["sources"] if s in lines]
        self.info["sources"] = self.info["sources"][:max_files]
        if not self.info["sources"]:
            raise ProjectError("No source files to mutate" + (" in the diff." if self.diff else "."))
        self.max_mutants_per_file = max_mutants_per_file
        self.workers = workers or max(2, min(8, os.cpu_count() or 4))
        self.baseline_timeout = baseline_timeout
        self.python = None
        self.ws = None
        self.test_imports = {}
        self.file_tests = {}       # source rel -> relevant test files
        self.file_timeout = {}     # source rel -> per-mutant pytest timeout
        self.file_baseline_s = {}  # source rel -> seconds for its relevant tests (clean)
        self.sources_text = {}
        self.mutants = []
        self.quarantined = []      # tests failing on the unmodified code (excluded from judging)

    # -- environment for subprocesses: PYTHONPATH = source roots of the workspace copy --
    def env(self, workspace):
        paths = [str((workspace / s).resolve()) for s in self.info["src_roots"]]
        return {"PYTHONPATH": os.pathsep.join(paths)}

    def _quarantine_args(self):
        """pytest args excluding the quarantined tests: `--deselect` for a test nodeid,
        `--ignore` for a whole file (a module whose collection itself fails)."""
        args = []
        for q in self.quarantined:
            args += (["--ignore", q] if "::" not in q else ["--deselect", q])
        return args

    def pytest(self, workspace, test_files, timeout, extra_args=()):
        if getattr(self, "sandbox_image", None):
            return self._pytest_sandboxed(workspace, test_files, timeout, extra_args)
        cmd = [self.python, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider",
               "-o", "addopts=", *self._quarantine_args(), "-x", *extra_args, *test_files]
        try:
            res = subprocess.run(cmd, cwd=workspace, capture_output=True, text=True, timeout=timeout,
                                 env=safe_env(self.env(workspace)))
        except subprocess.TimeoutExpired:
            return "timeout", "", None
        out = (res.stdout or "") + (res.stderr or "")
        passed = re.search(r"(\d+) passed", out)
        # 5 = no tests collected: treat as failure (nothing to judge)
        return ("pass" if res.returncode == 0 else "fail"), out, int(passed.group(1)) if passed else None

    def _pytest_sandboxed(self, workspace, test_files, timeout, extra_args=()):
        import shlex
        from blitz import sandbox
        pp = ":".join("/work" if s == "." else f"/work/{s}" for s in self.info["src_roots"])
        args = " ".join(shlex.quote(a) for a in ["-q", "--no-header", "-p", "no:cacheprovider", "-o", "addopts=",
                                                    *self._quarantine_args(), "-x", *extra_args, *test_files])
        rc, out = sandbox.run(self.sandbox_image, workspace, sandbox.COPY_IN + f"PYTHONPATH={pp} python -m pytest {args}",
                              timeout + 10)
        if rc is None:
            return "timeout", "", None
        passed = re.search(r"(\d+) passed", out)
        return ("pass" if rc == 0 else "fail"), out, int(passed.group(1)) if passed else None

    def _sandbox_requirements(self):
        reqs, files = dependency_spec(self.root)
        lines = list(reqs)
        for f in files:
            for raw in f.read_text(errors="replace").splitlines():
                line = raw.split("#", 1)[0].strip()
                if line and not line.startswith(("-", ".")):
                    lines.append(line)
        return sorted(set(lines))

    def _limit(self, deadline, default, what="the baseline"):
        """Timeout for the next step: `default`, capped by what is left of the end-to-end deadline."""
        if deadline is None:
            return default
        remaining = deadline - time.perf_counter()
        if remaining <= 0.05:
            raise BudgetExpired(f"The end-to-end budget ran out before {what} finished.")
        return max(1, min(default, remaining))

    def _left(self, deadline):
        return deadline is None or time.perf_counter() < deadline

    def setup(self, deadline=None):
        self.emit({"type": "project", "info": {**self.info, "diff": self.diff}})
        from blitz import sandbox
        self.sandbox_image = None
        if sandbox.active():
            # dependencies are installed in a Docker build, never on this machine
            reqs = self._sandbox_requirements()
            try:
                self.sandbox_image = sandbox.python_project_image(reqs, self.emit)
            except sandbox.SandboxError as exc:
                ver = project_python_version(self.root)
                if ver and ver != sandbox.DEFAULT_PYTHON:
                    self.emit({"type": "status", "message": f"Dependency install failed on Python "
                               f"{sandbox.DEFAULT_PYTHON}; retrying with the project's Python {ver}…"})
                    try:
                        self.sandbox_image = sandbox.python_project_image(reqs, self.emit, python_version=ver)
                    except sandbox.SandboxError as exc2:
                        raise ProjectError(explain_install_failure(exc2.output, reqs, (), self.root, ver)) from exc2
                else:
                    raise ProjectError(explain_install_failure(exc.output, reqs, (), self.root,
                                                               sandbox.DEFAULT_PYTHON)) from exc
            self.python, key, cached = None, self.sandbox_image, True
            self.emit({"type": "status", "message": f"🔒 Sandboxed: every test run in a throwaway container ({key})"})
        else:
            self.python, key, cached = ensure_venv(self.root, self.emit)
        self.ws = Workspaces(self.root, self.workers)
        if self.python:   # generated version modules (_version.py) live only in the built wheel
            overlays = version_file_overlays(self.python, self.root, self.info["src_roots"])
            if overlays:
                for rel, text in overlays.items():
                    self.ws.write_everywhere(rel, text)
                self.emit({"type": "status",
                           "message": f"Added {len(overlays)} generated version file(s) to the workspace copies "
                                      f"({', '.join(sorted(overlays))[:120]})"})
        self.emit({"type": "status", "message": f"Workspace ready: {self.workers} worker copies"})

        # baseline: the whole suite must pass, or (if at least one test passes) the already-failing
        # tests are quarantined — excluded from mutant judging — instead of aborting the run
        self.emit({"type": "status", "message": "Running the baseline test suite…"})
        t0 = time.perf_counter()
        limit = self._limit(deadline, self.baseline_timeout)
        status, out, passed = self.pytest(self.ws.base, self.info["tests"], limit)
        baseline_ms = int((time.perf_counter() - t0) * 1000)
        if status == "timeout" and deadline is not None and time.perf_counter() >= deadline:
            raise BudgetExpired("The end-to-end budget ran out during the baseline tests.")
        if status != "pass":
            status, out, passed, quarantined = self._quarantine_baseline(out, limit)
            if not quarantined:
                raise ProjectError(f"The project's tests don't pass before mutation (baseline {status}). "
                                   f"Fix them first.\n{out[-1500:]}")
            self.quarantined = quarantined
            baseline_ms = int((time.perf_counter() - t0) * 1000)
            self.emit({"type": "status", "message": f"{len(quarantined)} test(s) failed before Blitz ran — "
                           f"quarantined (excluded from judging): {', '.join(quarantined)[:400]}"})
        self.emit({"type": "baseline", "status": status, "ms": baseline_ms, "tests_passed": passed,
                   "venv": key, "venv_cached": cached, "quarantined": self.quarantined})
        self.baseline_ms = baseline_ms
        self.test_imports = {t: test_imports(self.ws.base / t) for t in self.info["tests"]}

    def _quarantine_baseline(self, orig_out, limit):
        """The baseline failed: find which tests already fail on the unmodified code (one run
        without -x). Returns (status, out, passed, quarantined). Quarantine is only allowed when
        at least one test passes; otherwise the caller aborts as before."""
        cmd = [self.python, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider",
               "-o", "addopts=", "--tb=no", "-ra", *self.info["tests"]]
        try:
            res = subprocess.run(cmd, cwd=self.ws.base, capture_output=True, text=True,
                                 timeout=limit, env=safe_env(self.env(self.ws.base)))
        except subprocess.TimeoutExpired:
            return "fail", orig_out, None, []
        out = (res.stdout or "") + (res.stderr or "")
        fails = sorted(set(re.findall(r"^(?:FAILED|ERROR)\s+(\S+?)(?=\s+-\s|\s*$)", out, re.M)))
        m = re.search(r"(\d+) passed", out)
        n_pass = int(m.group(1)) if m else 0
        if res.returncode != 0 and fails and n_pass >= 1:
            return "pass", out, n_pass, fails
        return "fail", out, n_pass or None, []

    def _with_security(self, text, muts, rel, language="python"):
        """Add 🛡 security mutants; sampling never drops them."""
        from blitz.security import add_security_mutants
        allm = add_security_mutants(text, muts, language, rel)
        sec = [m for m in allm if m.get("security")]
        rest = [m for m in allm if not m.get("security")]
        return sec, rest

    def _sample(self, muts):
        if len(muts) > self.max_mutants_per_file:  # spread the sample across the file
            step = len(muts) / self.max_mutants_per_file
            muts = [muts[int(i * step)] for i in range(self.max_mutants_per_file)]
        return muts

    def plan(self, smart=False, emit_calls=None, security=False, deadline=None, fast=False):
        """Generate mutants for every selected source file.

        Diff mode: only the changed lines. When the changed lines produce no mutants at all (e.g. a
        fix that only adds a new function or renames something), Blitz falls back to the whole
        changed files (`diff_fallback`) instead of giving up."""
        next_id = 0
        smart_jobs = []
        candidates = []

        def mutants_for(rel, mod, text, lines):
            try:
                muts, _ = generate_mutants(text, lines=lines)
            except SyntaxError:
                return None
            sec = []
            if security:
                sec, muts = self._with_security(text, muts, rel)
                if lines is not None:
                    sec = [m for m in sec if m["line"] in lines]
            return sorted(sec + self._sample(muts), key=lambda m: (m["line"], m["id"]))

        for rel in self.info["sources"]:
            text = (self.root / rel).read_text(encoding="utf-8", errors="replace")
            self.sources_text[rel] = text
            mod = module_name(rel, self.info["src_roots"])
            rel_tests = relevant_tests(
                mod, self.test_imports,
                lambda name: module_exists(self.root, self.info["src_roots"], name),
            ) or list(self.info["tests"])
            self.file_tests[rel] = rel_tests
            lines = set(self.diff["lines"].get(rel, [])) if self.diff else None
            candidates.append((rel, mod, text, lines))
            muts = mutants_for(rel, mod, text, lines)
            if muts is None:
                continue
            for m in muts:
                self.mutants.append({**m, "id": next_id, "file": rel, "module": mod})
                next_id += 1
            if smart and (muts or self.diff):   # in diff mode the AI also looks at the changed lines
                smart_jobs.append(rel)
        if smart and smart_jobs and ai.is_enabled():
            self.emit({"type": "status", "message": f"Asking Nexus for smart mutants in {len(smart_jobs)} file(s)…"})

            def one(rel):
                existing = {m["code"] for m in self.mutants if m["file"] == rel}

                def chat_fn(prompt, step):
                    extra = {}
                    if deadline is not None:   # smart mutants are optional: bound the call by the budget
                        remaining = deadline - time.perf_counter()
                        if remaining <= 2:
                            raise TimeoutError("budget expired")
                        # fast path: a huge file's smart-mutant call must not eat the budget
                        extra["timeout"] = max(5.0, min(20.0 if fast else 60.0, remaining))
                    reply, rec = ai.chat(prompt, f"smart mutants · {rel}", group="smart mutants", **extra)
                    if emit_calls:
                        emit_calls(rec)
                    return reply, rec
                try:
                    focus = self.diff["lines"].get(rel) if self.diff else None
                    extra, _, _err = generate_smart_mutants(self.sources_text[rel], chat_fn, 0, existing,
                                                            security=security, focus_lines=focus)
                except Exception:  # noqa: BLE001 - AI failure: no smart mutants for this file
                    extra = []
                if self.diff and not getattr(self, "diff_fallback", False):
                    lines = set(self.diff["lines"].get(rel, []))
                    extra = [m for m in extra if m["line"] in lines]
                return rel, extra

            with ThreadPoolExecutor(max_workers=8) as pool:
                for rel, extra in pool.map(one, smart_jobs):
                    mod = module_name(rel, self.info["src_roots"])
                    for m in extra:
                        self.mutants.append({**m, "id": next_id, "file": rel, "module": mod})
                        next_id += 1
        if self.diff and not self.mutants:
            # the changed lines produced no mutants (rule-based or AI): mutate the whole changed files
            self.diff_fallback = True
            self.emit({"type": "status", "message": "No mutants on the changed lines — falling back to the whole "
                                                    "changed files."})
            for rel, mod, text, _lines in candidates:
                try:   # sampled before generating (nearest the change first): big files stay fast
                    whole, _ = generate_mutants(text, limit=min(self.max_mutants_per_file, 10),
                                                near=self.diff["lines"].get(rel))
                except SyntaxError:
                    whole = []
                for m in whole:
                    self.mutants.append({**m, "id": next_id, "file": rel, "module": mod})
                    next_id += 1
        self._classify_noise()
        return self.mutants

    def _classify_noise(self):
        """Mark docstring/comment-only mutants as excluded: they cannot change behaviour, so
        they are not missed behaviour and stay out of the score."""
        for m in self.mutants:
            reason = classify_mutant(self.sources_text.get(m["file"], ""), m.get("code", ""))
            if reason:
                m["excluded"] = reason

    def file_baselines(self, deadline=None, fast=False):
        """Run each file's relevant tests once (clean) to get a per-mutant timeout.

        `fast` (PR fast path): skip those runs and estimate from the whole-suite baseline."""
        def one(rel):
            if fast or not self._left(deadline):   # out of time: estimate from the whole-suite baseline
                self.file_baseline_s[rel] = self.baseline_ms / 1000
                self.file_timeout[rel] = max(30, min(600, self.baseline_ms / 1000 * 5 + 10))
                return
            with self.ws.acquire() as w:
                t0 = time.perf_counter()
                status, _, _ = self.pytest(w, self.file_tests[rel],
                                           self._limit(deadline, self.baseline_timeout, "a file baseline"))
                ms = time.perf_counter() - t0
            if status != "pass":  # subset fails in isolation → use the whole suite
                self.file_tests[rel] = list(self.info["tests"])
                ms = self.baseline_ms / 1000
            self.file_baseline_s[rel] = ms
            self.file_timeout[rel] = max(30, min(600, ms * 5 + 10))
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            list(pool.map(one, [r for r in self.info["sources"] if any(m["file"] == r for m in self.mutants)]))

    def judge(self, mutant, extra_tests=None, deadline=None):
        """Run a mutant's relevant tests (+ optional extra test files) in a worker copy."""
        rel = mutant["file"]
        tests = list(self.file_tests[rel]) + list(extra_tests or [])
        timeout = self.file_timeout.get(rel, 60)
        if deadline is not None:   # don't let an in-flight judgment run far past the budget
            timeout = max(1, min(timeout, deadline - time.perf_counter() + 2))
        with self.ws.acquire() as w:
            with swapped(w, rel, mutant["code"]):
                status, _, _ = self.pytest(w, tests, timeout)
        return _STATUS_MAP[status]

    def run(self, budget_seconds=DEFAULT_BUDGET_SECONDS, deadline=None):
        """Judge every mutant in parallel; returns the summary (also emitted).

        `deadline` (perf_counter time) is the end-to-end budget: mutants not started by then are
        "skipped" (deferred), and the summary says so (`status: incomplete`)."""
        self.emit({"type": "start", "total": len(self.mutants), "mutants": [
            {k: m.get(k) for k in ("id", "line", "before", "after", "file", "smart", "why", "excluded")} for m in self.mutants]})
        started = time.perf_counter()
        hard = deadline if deadline is not None else started + budget_seconds
        judged = []
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            futures = {}
            for m in self.mutants:
                if m.get("excluded"):   # docstring/comment-only (or type-only) noise: not judged, not scored
                    jm = {**m, "status": "excluded"}
                    judged.append(jm)
                    self.emit({"type": "mutant", "mutant": {k: v for k, v in jm.items() if k != "code"}})
                    continue
                futures[pool.submit(self._judge_budgeted, m, started, budget_seconds, hard)] = m
            for fut in as_completed(futures):
                m = futures[fut]
                status = fut.result()
                jm = {**m, "status": status}
                judged.append(jm)
                self.emit({"type": "mutant", "mutant": {k: v for k, v in jm.items() if k != "code"}})
        # Parallel runs compete for CPU, so a slow suite can look like a hang. Re-run every
        # timeout alone with a 10x limit before believing it.
        timeouts = [m for m in judged if m["status"] == "timeout"]
        if timeouts and time.perf_counter() < hard:
            self.emit({"type": "status", "message": f"Confirming {len(timeouts)} timeout(s) one at a time…"})
            for jm in timeouts:
                if time.perf_counter() >= hard:
                    break
                limit = max(60, min(900, self.file_baseline_s.get(jm["file"], 30) * 10 + 30))
                with self.ws.acquire() as w, swapped(w, jm["file"], jm["code"]):
                    status, _, _ = self.pytest(w, self.file_tests[jm["file"]], limit)
                jm["status"] = _STATUS_MAP[status]
                if jm["status"] != "timeout":
                    self.emit({"type": "mutant", "mutant": {k: v for k, v in jm.items() if k != "code"}})
        ms = int((time.perf_counter() - started) * 1000)
        judged.sort(key=lambda m: m["id"])
        counted = [m for m in judged if m["status"] not in ("skipped", "uncompiled", "excluded")]
        caught = sum(1 for m in counted if m["status"] == "caught")
        by_file = {}
        for m in counted:
            f = by_file.setdefault(m["file"], {"total": 0, "caught": 0})
            f["total"] += 1
            f["caught"] += m["status"] == "caught"
        summary = {
            "score": round(caught / len(counted) * 100) if counted else 0,
            "total": len(counted), "caught": caught,
            "missed": sum(1 for m in counted if m["status"] == "missed"),
            "timeouts": sum(1 for m in counted if m["status"] == "timeout"),
            "uncompiled": sum(1 for m in judged if m["status"] == "uncompiled"),
            "excluded": {r: sum(1 for m in judged if m.get("excluded") == r)
                         for r in sorted({m.get("excluded") for m in judged if m.get("excluded")})},
            "excluded_total": sum(1 for m in judged if m.get("excluded")),
            "skipped": sum(1 for m in judged if m["status"] == "skipped"),
            "tested": len(counted),
            "deferred": sum(1 for m in judged if m["status"] == "skipped"),
            "budget_expired": any(m["status"] == "skipped" for m in judged),
            "status": "incomplete" if any(m["status"] == "skipped" for m in judged) else "completed",
            "smart": sum(1 for m in counted if m.get("smart")),
            "run_ms": ms, "by_file": by_file,
        }
        if any(m.get("security") for m in judged):
            from blitz.security import security_score
            sc, st, ss = security_score(judged)
            summary.update(security_caught=sc, security_total=st, security_score=ss)
        self.judged = judged
        self.last_run_summary = summary
        self.emit({"type": "done", **summary})
        return summary

    def _judge_budgeted(self, m, started, budget, hard=None):
        now = time.perf_counter()
        if now - started > budget or (hard is not None and now >= hard):
            return "skipped"
        return self.judge(m, deadline=hard)

    def cleanup(self):
        if self.ws:
            self.ws.cleanup()

    def target(self):
        """The fixer target for this project (JS projects return their own)."""
        return ProjectTarget(self)

    # -- verified tests → files in the project ------------------------------------------
    def test_dir(self):
        for cand in ("tests", "test", "testing"):
            if (self.root / cand).is_dir():
                return cand
        first = Path(self.info["tests"][0]).parent
        return str(first)

    def new_test_files(self, results):
        """{relpath: text} — verified winners grouped per mutated module, imports hoisted."""
        groups = {}
        for r in results:
            if r.get("verified") and r.get("test_code"):
                groups.setdefault(r.get("module") or "module", []).append(r["test_code"])
        files = {}
        for mod, codes in groups.items():
            rel = str(Path(self.test_dir()) / f"test_blitz_{mod.replace('.', '_')}.py")
            files[rel] = merge_test_sources(codes, f"Tests written by Blitz for `{mod}`.")
        return files

    def write_tests(self, results):
        written = []
        for rel, text in self.new_test_files(results).items():
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():  # append, keep what's there
                text = path.read_text() + "\n\n" + text.split('"""\n\n', 1)[-1]
            path.write_text(text)
            written.append(rel)
        return written


def merge_test_sources(codes, title):
    """Combine verified test snippets into one readable module.

    - top-level imports are deduped and hoisted,
    - imports inside a test that repeat a top-level import are dropped,
    - tests whose body is identical to an earlier one are skipped (the swarm often writes the
      same assertion for neighbouring mutants; identical code catches the same bugs).
    """
    parsed, imports = [], []
    for code in codes:
        try:
            tree = ast.parse(code)
        except SyntaxError:
            parsed.append((code, None))
            continue
        parsed.append((code, tree))
        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                line = ast.unparse(node)
                if line not in imports:
                    imports.append(line)
    top = set(imports)

    bodies, seen = [], set()
    for code, tree in parsed:
        if tree is None:
            bodies.append(code.strip())
            continue
        src = code.splitlines()
        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
            lines = src[start - 1:node.end_lineno]
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                drop = set()
                for stmt in node.body:
                    if isinstance(stmt, (ast.Import, ast.ImportFrom)) and ast.unparse(stmt) in top:
                        drop.update(range(stmt.lineno, stmt.end_lineno + 1))
                kept_stmts = [st for st in node.body
                              if not (isinstance(st, (ast.Import, ast.ImportFrom)) and ast.unparse(st) in top)]
                key = (ast.dump(node.args), tuple(ast.dump(d) for d in node.decorator_list),
                       tuple(ast.dump(st) for st in kept_stmts))
                if key in seen:
                    continue
                seen.add(key)
                if drop and kept_stmts:
                    kept = []
                    for i, l in enumerate(lines, start):
                        if i in drop or (not l.strip() and kept and kept[-1].rstrip().endswith(":")):
                            continue  # the import, or a blank line it leaves right after `def ...:`
                        kept.append(l)
                    lines = kept
            text = "\n".join(lines).strip("\n")
            if text.strip():
                bodies.append(text)
    header = (f'"""{title}\n\nEach test was verified: it passes on the current code and fails on the '
              'planted bug it targets.\n"""\n\n')
    imports.sort(key=lambda l: (not l.startswith("import "), l))
    top = ("\n".join(imports) + "\n\n\n") if imports else "\n"
    return header + top + "\n\n\n".join(bodies) + "\n"


class ProjectTarget:
    """fixer target for a real project (see fixer.py)."""

    kind = "project"
    MAX_SOURCE_LINES = 400

    def __init__(self, project):
        self.p = project

    def _excerpt(self, text, line, radius=80):
        lines = text.splitlines()
        if len(lines) <= self.MAX_SOURCE_LINES:
            return text
        head = [l for l in lines[:40] if l.startswith(("import ", "from "))]
        lo, hi = max(0, line - radius), min(len(lines), line + radius)
        return "\n".join(head + [f"# ... (excerpt: lines {lo + 1}-{hi}) ..."] + lines[lo:hi])

    def prompt_info(self, mutant):
        rel = mutant["file"]
        tests = self.p.file_tests.get(rel) or []
        test_text = ""
        if tests:
            t = (self.p.root / tests[0]).read_text(errors="replace").splitlines()
            test_text = "\n".join(t[:150]) + ("\n# ... (truncated)" if len(t) > 150 else "")
        return {
            "source": self._excerpt(self.p.sources_text[rel], mutant["line"]),
            "tests": test_text,
            "module": mutant["module"],
            "import_hint": f"imports what it needs from `{mutant['module']}` (e.g. `from {mutant['module']} import ...`)",
        }

    def _candidate_rel(self):
        return str(Path(self.p.test_dir()) / f"test_blitz_candidate_{uuid.uuid4().hex[:8]}.py")

    def verify(self, test_code, mutant):
        rel = self._candidate_rel()
        if getattr(self, "fast", False):
            # fast PR path: verify the candidate on its own test file only (passes on the original,
            # fails on the mutant) — seconds instead of re-running the whole existing suite twice.
            with self.p.ws.acquire() as w:
                path = w / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(test_code + "\n")
                try:
                    timeout = self._deadline_timeout(self.p.file_timeout.get(mutant["file"], 60))
                    if timeout <= 0:
                        return False, "Budget expired before verification."
                    from blitz import assertions
                    status, out, passed = self.p.pytest(w, [rel], timeout)
                    if status != "pass":
                        return False, ("The new test does not pass on the ORIGINAL code "
                                       f"(pytest status: {status}). pytest output:\n{out[-1200:].strip()}")
                    if (passed or 0) < 1:
                        return False, "No test ran on the ORIGINAL code (0 tests passed)."
                    timeout = self._deadline_timeout(timeout)
                    if timeout <= 0:
                        return False, "Budget expired before the mutant check."
                    with swapped(w, mutant["file"], mutant["code"]):
                        status_mut, out_mut, _ = self.p.pytest(w, [rel], timeout)
                    if status_mut != "fail":
                        return False, ("The new test still passes on the MUTANT code, so it does not catch the bug. "
                                       "Make sure it checks a value where the original and the mutated line behave "
                                       "differently.")
                    kind = assertions.classify_failure("python", out_mut)
                    if kind != "assertion":
                        return False, assertions.rejection("python", kind)
                    return True, ""
                finally:
                    path.unlink(missing_ok=True)
        with self.p.ws.acquire() as w:
            path = w / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(test_code + "\n")
            try:
                # Verify in the context the test will really run in: the relevant existing tests
                # first, then the candidate. Tests that share state (an in-memory DB, a module
                # global) can otherwise pass alone but stop catching the bug in the full suite.
                suite = list(self.p.file_tests.get(mutant["file"], [])) + [rel]
                timeout = self._deadline_timeout(self.p.file_timeout.get(mutant["file"], 60))
                from blitz import assertions
                status, out, passed = self.p.pytest(w, suite, timeout)
                if status != "pass":
                    return False, ("The new test does not pass on the ORIGINAL code when it runs after the "
                                   f"existing tests (pytest status: {status}). Tests may share state (e.g. an "
                                   f"in-memory database) — don't rely on data other tests change. pytest output:\n"
                                   f"{out[-1200:].strip()}")
                timeout = self._deadline_timeout(timeout)
                if timeout <= 0:
                    return False, "Budget expired before the mutant check."
                with swapped(w, mutant["file"], mutant["code"]):
                    status_mut, out_mut, _ = self.p.pytest(w, suite, timeout)
                if status_mut != "fail":
                    return False, ("The new test still passes on the MUTANT code when it runs after the existing "
                                   "tests, so it does not catch the bug. Make sure it checks a value where the "
                                   "original and the mutated line behave differently, and doesn't depend on state "
                                   "other tests change (set up its own data).")
                kind = assertions.classify_failure("python", out_mut)
                if kind != "assertion":
                    return False, assertions.rejection("python", kind)
                return True, ""
            finally:
                path.unlink(missing_ok=True)

    def verify_regression(self, test_code, targets):
        """Hybrid regression pass: the one-shot test must pass on the original code and fail on at
        least one mutant of the changed lines (the same two-way rule as a swarm test)."""
        rel = str(Path(self.p.test_dir()) / "test_blitz_regression_pass.py")
        timeout = self._deadline_timeout(self.p.file_timeout.get(targets[0]["file"], 60))
        if timeout <= 0:
            return False, "Budget expired before the regression check."
        with self.p.ws.acquire() as w:
            path = w / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(test_code + "\n")
            try:
                status, out, _ = self.p.pytest(w, [rel], timeout)
                if status != "pass":
                    return False, ("The regression test does not pass on the ORIGINAL code (pytest status: "
                                   f"{status}). Output:\n{out[-900:].strip()}")
                for m in targets[:12]:
                    t = self._deadline_timeout(timeout)
                    if t <= 0:
                        return False, "Budget expired before the mutant check."
                    with swapped(w, m["file"], m["code"]):
                        st, _, _ = self.p.pytest(w, [rel], t)
                    if st == "fail":
                        return True, ""
                return False, ("The regression test passes on the original code and on every mutant of the changed "
                               "lines, so it does not pin the changed behaviour.")
            finally:
                path.unlink(missing_ok=True)

    def _deadline_timeout(self, timeout):
        """Cap a pytest timeout so an in-flight verification stops at the end-to-end deadline."""
        dl = getattr(self, "deadline", None)
        if dl is None:
            return timeout
        return max(0, min(timeout, int(dl - time.perf_counter()) + 2))

    def combine(self, test_codes):
        return "\n\n\n".join(test_codes) + ("\n" if test_codes else "")

    def rescore(self, mutants, verified_results):
        files = self.p.new_test_files(verified_results)
        for rel, text in files.items():
            self.p.ws.write_everywhere(rel, text)
        try:
            dl = getattr(self, "deadline", None)
            with ThreadPoolExecutor(max_workers=self.p.workers) as pool:
                return list(pool.map(lambda m: self.p.judge(m, extra_tests=list(files), deadline=dl), mutants))
        finally:
            for rel in files:
                for w in [self.p.ws.base, *self.p.ws.paths]:
                    (w / rel).unlink(missing_ok=True)

    def compare(self, setup, call, mutant):
        if getattr(self.p, "sandbox_image", None):
            from blitz import sandbox
            from blitz.runner import eval_in_sandbox
            pp = ":".join("/work" if s == "." else f"/work/{s}" for s in self.p.info["src_roots"])
            with self.p.ws.acquire() as w:
                original = eval_in_sandbox(sandbox, self.p.sandbox_image, w, setup, call, env={"PYTHONPATH": pp})
                with swapped(w, mutant["file"], mutant["code"]):
                    mutated = eval_in_sandbox(sandbox, self.p.sandbox_image, w, setup, call, env={"PYTHONPATH": pp})
            if original is None or mutated is None:
                return None
            return original, mutated
        with self.p.ws.acquire() as w:
            env = self.p.env(w)
            original = eval_call(setup, call, cwd=w, python=self.p.python, env_extra=env)
            with swapped(w, mutant["file"], mutant["code"]):
                mutated = eval_call(setup, call, cwd=w, python=self.p.python, env_extra=env)
        if original is None or mutated is None:
            return None
        return original, mutated

    def module_names(self):
        names = set()
        for text in self.p.sources_text.values():
            try:
                tree = ast.parse(text)
            except SyntaxError:
                continue
            names |= {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))}
        return names


def open_project(path, **kwargs):
    """Project or JsProject, by what the folder contains (package.json + vitest/jest → JS)."""
    from blitz.js_project import JsProject, is_js_project
    from blitz.rust_project import RustProject, is_rust_project
    root = Path(path)
    if root.is_dir() and is_rust_project(root) and not any(_is_test_file(p) for p in _walk_py(root.resolve())):
        return RustProject(path, **kwargs)
    has_py_tests = any(_is_test_file(p) for p in _walk_py(root.resolve())) if root.is_dir() else False
    if is_js_project(root) and not has_py_tests:
        return JsProject(path, **kwargs)
    return Project(path, **kwargs)


def _empty_run(planned):
    return {"score": None, "total": 0, "caught": 0, "missed": 0, "timeouts": 0, "uncompiled": 0,
            "excluded": {}, "excluded_total": 0,
            "skipped": planned, "tested": 0, "deferred": planned, "budget_expired": True,
            "status": "incomplete", "smart": 0, "run_ms": 0, "by_file": {}}


def run_project(path, *, include=None, max_files=DEFAULT_MAX_FILES,
                max_mutants_per_file=DEFAULT_MAX_MUTANTS_PER_FILE, diff_ref=None, smart=False,
                fix=False, swarm=fixer.DEFAULT_SWARM, ultrafast=False, budget_seconds=DEFAULT_BUDGET_SECONDS,
                baseline_timeout=DEFAULT_BASELINE_TIMEOUT, emit=None, keep=False, only_lines=None,
                security=False, end_to_end_budget=None, fast=False, regression_pass=False, max_calls=None):
    """End-to-end project run. Returns {"project", "run", "fix", "calls"} (and the Project if keep).

    `only_lines`: {(relpath, line)}: fix only the missed mutants on these lines (editor integrations).
    `end_to_end_budget`: seconds for the whole run (setup, baseline, mutation, AI fix). When it runs
    out the result is marked `status: "incomplete"` with the tested and deferred counts and any
    verified tests already produced. `fast`: stop at the first verified candidate per bug and skip
    the equivalence checks (the PR fast path). `max_calls`: a fixed AI call budget for the whole run;
    the swarm gets what the smart-mutant step left and spreads it so every missed bug gets a call.
    """
    emit = emit or (lambda ev: None)
    calls = []

    def emit_call(rec):
        calls.append(rec)
        emit({"type": "ai_call", "call": rec})

    t0 = time.perf_counter()
    deadline = (t0 + end_to_end_budget) if end_to_end_budget else None
    if fast and max_mutants_per_file > 10:   # fast path: keep the mutant count bounded
        max_mutants_per_file = 10
    project = open_project(path, include=include, max_files=max_files, max_mutants_per_file=max_mutants_per_file,
                      baseline_timeout=baseline_timeout, diff_ref=diff_ref, emit=emit)
    budget_info = {"seconds": end_to_end_budget, "fast": bool(fast), "expired": False, "stage": None}
    planned = 0
    try:
        try:
            project.setup(deadline=deadline)
            t_plan = time.perf_counter()
            project.plan(smart=smart, emit_calls=emit_call, security=security, deadline=deadline, fast=fast)
            smart_ms = int((time.perf_counter() - t_plan) * 1000)
            planned = len(project.mutants)
            if not project.mutants:
                raise ProjectError("No mutants could be generated" + (" on the changed lines." if project.diff else "."))
            reg = None
            if regression_pass and fix and ai.is_enabled():
                # the hybrid fast path: the one-shot regression pass starts first and runs in the
                # background while the mutants are judged and the swarm writes tests
                from blitz import hybrid as _hybrid
                reg = {"result": None}

                def run_reg():
                    try:
                        reg["result"] = _hybrid.run_regression_pass(project, emit, deadline, emit_call)
                    except Exception as exc:  # noqa: BLE001 - the regression pass never breaks the run
                        emit({"type": "status", "message": f"Regression pass unavailable: {exc}"})
                reg["thread"] = threading.Thread(target=run_reg, daemon=True)
                reg["thread"].start()
            project.file_baselines(deadline=deadline, fast=fast)
            # fast path: judging gets at most ~55% of the end-to-end budget, so the swarm always
            # starts with time left even on a slow suite; unjudged mutants are deferred
            judge_deadline = deadline
            if fast and end_to_end_budget:
                # at most ~55% of the budget for judging, but always at least ~25% from now
                cap = t0 + 0.55 * end_to_end_budget
                floor = time.perf_counter() + 0.25 * end_to_end_budget
                judge_deadline = min(deadline, max(cap, floor)) if deadline else max(cap, floor)
            run_summary = project.run(budget_seconds, deadline=judge_deadline)
            run_summary["smart_ms"] = smart_ms if smart else None
            fix_summary = None
            if fix and run_summary["missed"] and ai.is_enabled() and project._left(deadline):
                ids = None
                if only_lines:
                    ids = {m["id"] for m in project.judged if m["status"] == "missed"
                           and (m["file"], m["line"]) in only_lines}
                fix_summary = (fix_project(project, swarm=swarm, ultrafast=ultrafast, emit=emit, mutant_ids=ids,
                                           deadline=deadline, fast=fast,
                                           max_calls=None if max_calls is None else max(0, max_calls - len(calls)))
                               if ids is None or ids else None)
                calls.extend(fix_summary.get("ai_calls", []))
            elif fix and run_summary["missed"] and ai.is_enabled() and deadline is not None:
                budget_info["expired"] = True
            if reg is not None:
                wait = max(0.0, deadline - time.perf_counter() + 3) if deadline is not None else 60
                reg["thread"].join(timeout=wait)
                reg_res = reg["result"]
                if reg_res is not None:
                    if fix_summary is None:
                        fix_summary = {"results": [], "new_test_files": {}, "new_tests_text": "",
                                       "score_before": run_summary["score"], "score_after": run_summary["score"],
                                       "swarm": None, "phases": {}, "ai_calls": [], "likely_equivalent": 0,
                                       "deferred": 0, "status": "completed", "first_verified_ms": None}
                    if reg_res.get("verified"):
                        fix_summary["results"].append(reg_res)
                        if fix_summary.get("first_verified_ms") is None or (reg_res.get("ms") or 0) < fix_summary["first_verified_ms"]:
                            fix_summary["first_verified_ms"] = reg_res.get("ms")
                    fix_summary["regression_pass"] = {"verified": bool(reg_res.get("verified")),
                                                      "detail": reg_res.get("detail"), "ms": reg_res.get("ms")}
                    from blitz.fixer import mark_duplicate_tests
                    for r in fix_summary["results"]:
                        r.pop("duplicate", None)
                    fix_summary["duplicates_removed"] = mark_duplicate_tests(fix_summary["results"])
                    fix_summary["new_test_files"] = project.new_test_files(fix_summary["results"])
                    fix_summary["new_tests_text"] = "\n\n".join(
                        f"# ---- {rel} ----\n{text}" for rel, text in fix_summary["new_test_files"].items())
                    if reg_res.get("verified") and not fix_summary.get("score_after"):
                        fix_summary["score_after"] = run_summary["score"]
        except BudgetExpired as exc:
            budget_info["expired"] = True
            budget_info["stage"] = "baseline"
            project.judged = []
            run_summary = _empty_run(planned)
            fix_summary = None
            emit({"type": "status", "message": f"⏱ {exc} Incomplete: 0 mutants tested, {planned} deferred."})
        expired = (deadline is not None and time.perf_counter() >= deadline) or \
            run_summary.get("budget_expired", False) or (fix_summary or {}).get("status") == "incomplete"
        budget_info["expired"] = bool(expired) or budget_info["expired"]
        status = "incomplete" if budget_info["expired"] else "completed"
        if status == "incomplete" and budget_info["stage"] is None:
            budget_info["stage"] = ("fix" if (fix_summary or {}).get("status") == "incomplete" else "mutation")
        out = {"project": {**project.info, "diff": project.diff, "baseline_ms": getattr(project, "baseline_ms", 0)},
               "run": run_summary, "fix": fix_summary, "calls": calls,
               "baseline_failures": list(getattr(project, "quarantined", []) or []),
               "mutants": [{k: v for k, v in m.items() if k != "code"} for m in project.judged],
               "status": status, "budget": budget_info, "diff_fallback": bool(getattr(project, "diff_fallback", False)),
               "deferred": {"mutants": run_summary.get("deferred", 0),
                            "bugs": (fix_summary or {}).get("deferred", 0),
                            "verified_tests": sum(1 for r in (fix_summary or {}).get("results", []) if r.get("verified"))},
               "first_verified_ms": (fix_summary or {}).get("first_verified_ms"),
               "total_ms": int((time.perf_counter() - t0) * 1000)}
        if keep:
            out["_project"] = project
        return out
    finally:
        if not keep:
            project.cleanup()


def fix_project(project, swarm=fixer.DEFAULT_SWARM, ultrafast=False, emit=None, mutant_ids=None,
                deadline=None, fast=False, regression_pass=False, max_calls=None):
    """Swarm-fix the missed mutants of a judged project; re-score over all mutants."""
    emit = emit or (lambda ev: None)
    # in plan order (ids follow the plan: nearest the changed lines first), not judging order
    missed = sorted((m for m in project.judged if m["status"] == "missed"
                     and (mutant_ids is None or m["id"] in mutant_ids)), key=lambda m: m["id"])
    if not missed:
        return None
    counted = [m for m in project.judged if m["status"] not in ("skipped", "uncompiled", "excluded")]
    score_before = round(sum(1 for m in counted if m["status"] == "caught") / len(counted) * 100)
    emit({"type": "fix_start", "missed": len(missed), "swarm": swarm})
    last = getattr(project, "last_run_summary", None)
    run_ms = last.get("run_ms") if last else None
    prompt = None
    if regression_pass and getattr(project, "language", "python") == "python" and missed:
        from blitz import hybrid
        first = missed[0]["file"]
        tests_text = "\n\n".join(
            f"# {rel}\n" + (project.root / rel).read_text(encoding="utf-8", errors="replace")
            for rel in project.file_tests.get(first, [])
            if str(rel).endswith(".py") and (project.root / rel).exists())[:6000]
        try:
            title = subprocess.run(["git", "-C", str(project.root), "log", "-1", "--format=%s"], capture_output=True,
                                   text=True, timeout=10, env=safe_env()).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            title = ""
        title = os.environ.get("BLITZ_PR_TITLE") or title or "(no title)"
        module = (first.removesuffix(".py").replace("/", "."))
        prompt = hybrid.regression_prompt(title, project.sources_text[first], tests_text, module)
    summary = fixer.fix_flow(project.target(), missed, counted, score_before,
                             swarm=swarm, ultrafast=ultrafast, emit=emit, deadline=deadline, fast=fast,
                             rescore_estimate_s=(run_ms / 1000) if (deadline is not None and run_ms) else None,
                             regression_pass=regression_pass, regression_prompt=prompt, max_calls=max_calls)
    summary["new_test_files"] = project.new_test_files(summary["results"])
    summary["new_tests_text"] = "\n\n".join(f"# ---- {rel} ----\n{text}"
                                            for rel, text in summary["new_test_files"].items())
    return summary
