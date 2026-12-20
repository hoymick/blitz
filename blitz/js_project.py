"""Project mode for JavaScript / TypeScript repos (Vitest or Jest).

Same pipeline as Python project mode (blitz.project.Project), with these differences:
- detection: package.json; framework from dependencies/scripts; sources/tests by naming
- dependencies: the project's node_modules is installed once into a cache
  (~/.blitz/node_modules/<hash of package.json + lockfile>) and symlinked into every
  workspace copy (workspaces never copy node_modules or .env files)
- runner: the project's own vitest/jest binary, one process per mutant, safe env
- relevance: a test is relevant to a source if it imports it (relative imports, resolved)
- new tests live next to an existing relevant test, so relative imports match its style
"""

import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from blitz import ai, js_runtime
from blitz.lang import get_lang, merge_js_tests
from blitz.project import (DEFAULT_BASELINE_TIMEOUT, DEFAULT_MAX_FILES, DEFAULT_MAX_MUTANTS_PER_FILE, Project,
                           ProjectError, ProjectTarget, Workspaces, changed_lines, swapped)
from blitz.smart_mutants import generate_smart_mutants

SKIP_DIRS = {"node_modules", ".git", "dist", "build", "coverage", "out", ".next", ".nuxt", ".turbo",
             ".cache", "vendor", "__snapshots__", "fixtures", "__fixtures__", "examples", "docs", "bench",
             "benchmark", "benchmarks", "scripts", "types"}
TEST_MARKERS = (".test.", ".spec.")
JS_DIFF_PATTERNS = tuple(f"*{e}" for e in js_runtime.JS_EXTS)
RESOLVE_EXTS = ("", ".ts", ".tsx", ".mts", ".js", ".jsx", ".mjs", ".cjs", "/index.ts", "/index.tsx", "/index.js",
                "/index.mjs")


def node_modules_cache():
    return Path(os.environ.get("BLITZ_HOME") or Path.home() / ".blitz") / "node_modules"


def is_js_project(root):
    root = Path(root)
    if not (root / "package.json").exists():
        return False
    try:
        return detect_framework(root) is not None
    except ProjectError:
        return False


def detect_framework(root):
    try:
        pkg = json.loads((Path(root) / "package.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProjectError(f"Can't read package.json: {exc}") from exc
    deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
    script = str((pkg.get("scripts") or {}).get("test", ""))
    if "vitest" in deps or "vitest" in script:
        return "vitest"
    if "jest" in deps or "jest" in script or "ts-jest" in deps:
        return "jest"
    return None


def typecheck_enabled(root):
    """True when the project's own test run actually type-checks its TypeScript.

    Vitest: `typecheck.enabled: true` in vite/vitest config AND either an explicit typecheck
    `include` or a type-test file (vitest's default include is `*.test-d.*` / `*.spec-d.*`) —
    enabling typecheck without any type tests evaluates nothing. Jest: ts-jest type-checks the
    files it compiles. Only then can a type-only mutant be caught, so only then is it judged."""
    root = Path(root)
    try:
        if detect_framework(root) == "jest":
            pkg = (root / "package.json").read_text(encoding="utf-8", errors="replace") if (root / "package.json").exists() else ""
            confs = "".join(p.read_text(encoding="utf-8", errors="replace")
                            for p in root.glob("jest.config.*") if p.is_file())
            return "ts-jest" in pkg or "ts-jest" in confs
        for pat in ("vite.config.*", "vitest.config.*", "vitest.workspace.*"):
            for p in root.glob(pat):
                if not p.is_file():
                    continue
                text = p.read_text(encoding="utf-8", errors="replace")
                block = re.search(r"typecheck\s*:\s*\{([^}]*)\}", text, re.S)
                enabled = (block is not None and re.search(r"enabled\s*:\s*true", block.group(1))) \
                    or re.search(r"typecheck\s*:\s*true\b", text)
                if not enabled:
                    continue
                if block is not None and re.search(r"include\s*:", block.group(1)):
                    return True
                if any(re.search(r"(test|spec)-d\.(ts|tsx|mts|cts)$", f.name) for f in _walk_js(root)):
                    return True
    except OSError:
        return False
    return False


def _is_test(rel):
    name = rel.name
    return any(m in name for m in TEST_MARKERS) or "__tests__" in rel.parts


def _walk_js(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for f in filenames:
            p = Path(dirpath, f)
            if js_runtime.is_js_path(f):
                yield p.relative_to(root)


def detect_js(root, include=None):
    root = Path(root).resolve()
    framework = detect_framework(root)
    if framework is None:
        raise ProjectError("No Vitest or Jest found in package.json (dependencies or the test script).")
    files = list(_walk_js(root))
    tests = [p for p in files if _is_test(p)]
    sources = [p for p in files if not _is_test(p) and ".config." not in p.name
               and not p.name.startswith(("vite.", "vitest.", "jest.", "eslint", "prettier", "rollup", "webpack",
                                          "babel.", "tsup", "karma"))]
    if (root / "src").is_dir():
        sources = [p for p in sources if p.parts[0] == "src"] or sources
    elif (root / "lib").is_dir():
        sources = [p for p in sources if p.parts[0] == "lib"] or sources
    include_matches = None
    if include:
        from blitz.project import match_include
        include_matches = match_include([str(p) for p in sources], include)
        wanted = {f for files in include_matches.values() for f in files}
        if not wanted:
            raise ProjectError(f"No source file matches {', '.join(include)}. Files Blitz can mutate here: "
                               + ", ".join(str(p) for p in sources[:15]) + (" …" if len(sources) > 15 else ""))
        sources = [p for p in sources if str(p) in wanted]
    return {
        "root": str(root), "language": "javascript", "framework": framework,
        "src_roots": ["."], "sources": [str(p) for p in sorted(sources)], "tests": [str(p) for p in sorted(tests)],
        "conftests": [], "configs": [n for n in ("package.json", "tsconfig.json", "vitest.config.ts",
                                                   "vitest.config.js", "vite.config.ts", "jest.config.js",
                                                   "jest.config.ts", "babel.config.js") if (root / n).exists()],
        "requirements": [], "testpaths": None, "include_matches": include_matches,
    }


LOCKFILES = ("package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml")


def install_command(root):
    """(command, lockfile or None): the project's own package manager, pinned by its lockfile."""
    root = Path(root)
    lock = next((n for n in LOCKFILES if (root / n).exists()), None)
    try:
        declared = str(json.loads((root / "package.json").read_text(encoding="utf-8")).get("packageManager") or "")
    except (OSError, json.JSONDecodeError):
        declared = ""
    pinned = declared.split("+", 1)[0]          # e.g. "pnpm@10.33.2" (drop the integrity hash)
    if lock in ("package-lock.json", "npm-shrinkwrap.json"):
        return ["npm", "ci", "--no-audit", "--no-fund", "--loglevel=error"], lock
    if lock == "yarn.lock":
        head = (root / lock).read_text(encoding="utf-8", errors="replace")[:400]
        if "yarn lockfile v1" in head:
            return ["corepack", "yarn@1.22.22", "install", "--frozen-lockfile", "--non-interactive",
                    "--ignore-engines", "--silent"], lock
        return ["corepack", pinned if pinned.startswith("yarn@") else "yarn", "install", "--immutable"], lock
    if lock == "pnpm-lock.yaml":
        return ["corepack", pinned if pinned.startswith("pnpm@") else "pnpm", "install", "--frozen-lockfile",
                "--config.node-linker=hoisted"], lock
    return ["npm", "install", "--no-audit", "--no-fund", "--loglevel=error"], None


def ensure_node_modules(root, emit):
    """Install the project's dependencies once into a cache keyed by package.json + lockfile."""
    root = Path(root)
    cmd, lock = install_command(root)
    h = hashlib.sha256((root / "package.json").read_bytes())
    if lock:
        h.update((root / lock).read_bytes())
    key = h.hexdigest()[:16]
    target = node_modules_cache() / key
    marker = target / ".blitz-ok"
    if marker.exists():
        emit({"type": "status", "message": f"Reusing cached node_modules {key}"})
        return target / "node_modules", key, True
    if not js_runtime.node_available():
        raise ProjectError("This is a JavaScript/TypeScript project: install Node.js 18+ and npm.")
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    shutil.copyfile(root / "package.json", target / "package.json")
    for extra in (lock, ".npmrc", ".yarnrc", ".yarnrc.yml", "pnpm-workspace.yaml"):
        if extra and (root / extra).is_file():
            shutil.copyfile(root / extra, target / extra)
    emit({"type": "status", "message": f"Installing dependencies with {cmd[0] if cmd[0] != 'corepack' else cmd[1]} "
                                       f"({lock or 'no lockfile'}) into cache {key} (once)…"})
    started = time.perf_counter()
    env = js_runtime.npm_env({"COREPACK_ENABLE_DOWNLOAD_PROMPT": "0", "YARN_NODE_LINKER": "node-modules",
                              "YARN_ENABLE_IMMUTABLE_INSTALLS": "true"})
    try:
        res = subprocess.run(cmd, cwd=target, capture_output=True, text=True, timeout=900, env=env)
    except subprocess.TimeoutExpired as exc:
        shutil.rmtree(target, ignore_errors=True)
        raise ProjectError("Installing dependencies took longer than 900s.") from exc
    if res.returncode != 0 or not (target / "node_modules").is_dir():
        shutil.rmtree(target, ignore_errors=True)
        raise ProjectError(f"{' '.join(cmd[:3])} failed:\n" + (res.stderr or res.stdout)[-1500:])
    marker.write_text("ok")
    emit({"type": "status", "message": f"node_modules ready in {time.perf_counter() - started:.1f}s"})
    return target / "node_modules", key, False


class JsProject(Project):
    language = "javascript"

    def __init__(self, root, include=None, max_files=DEFAULT_MAX_FILES,
                 max_mutants_per_file=DEFAULT_MAX_MUTANTS_PER_FILE, workers=None,
                 baseline_timeout=DEFAULT_BASELINE_TIMEOUT, diff_ref=None, emit=None):
        self.root = Path(root).resolve()
        self.emit = emit or (lambda ev: None)
        self.info = detect_js(self.root, include)
        self.framework = self.info["framework"]
        if not self.info["tests"]:
            raise ProjectError("No test files found (looked for *.test.* / *.spec.* / __tests__/).")
        self.diff = None
        if diff_ref is not None:
            lines, ref = changed_lines(self.root, None if diff_ref == "auto" else diff_ref, JS_DIFF_PATTERNS)
            self.diff = {"ref": ref, "lines": {k: sorted(v) for k, v in lines.items()}}
            self.info["sources"] = [s for s in self.info["sources"] if s in lines]
        self.info["sources"] = self.info["sources"][:max_files]
        if not self.info["sources"]:
            raise ProjectError("No source files to mutate" + (" in the diff." if self.diff else "."))
        self.max_mutants_per_file = max_mutants_per_file
        self.workers = workers or max(2, min(6, os.cpu_count() or 4))
        self.baseline_timeout = baseline_timeout
        self.python = None
        self.ws = None
        self.test_imports = {}
        self.file_tests = {}
        self.file_timeout = {}
        self.file_baseline_s = {}
        self.sources_text = {}
        self.mutants = []
        self.quarantined = []      # test FILES failing on the unmodified code (excluded from judging)
        self.test_home = {}        # source rel -> (dir for new tests, test file extension)

    # -- language of a file -------------------------------------------------------------
    @staticmethod
    def lang_name(rel):
        return "typescript" if str(rel).lower().endswith((".ts", ".tsx", ".mts", ".cts")) else "javascript"

    def lang_for(self, rel):
        return get_lang(self.lang_name(rel), self.framework)

    # -- running the project's test runner ---------------------------------------------------
    def env(self, workspace):
        return {"CI": "1", "FORCE_COLOR": "0", "NO_COLOR": "1", "NODE_ENV": "test"}

    def runner_cmd(self, workspace, files):
        if self.framework == "vitest":
            entry = workspace / "node_modules" / "vitest" / "vitest.mjs"
            return js_runtime.vitest_cmd(entry, workspace, files, own_runtime=False)
        entry = workspace / "node_modules" / "jest" / "bin" / "jest.js"
        return ["node", str(entry), "--ci", "--bail", "--silent", "--no-cache", "--watchman=false",
                *(["--runTestsByPath", *files] if files else [])]

    def _sandbox_script(self, test_files, tail=""):
        import shlex
        from blitz import sandbox
        cmd = " ".join(shlex.quote(c) for c in self.runner_cmd(Path("/work"), list(test_files)))
        return sandbox.COPY_IN + "rm -f node_modules && ln -s /deps/node_modules node_modules && " + cmd + tail

    def pytest(self, workspace, test_files, timeout, extra_args=()):
        """(status, output, passed) — named `pytest` so the shared pipeline can call it."""
        if getattr(self, "sandbox_image", None):
            from blitz import sandbox
            rc, out = sandbox.run(self.sandbox_image, workspace, self._sandbox_script(test_files), timeout + 10,
                                  env=self.env(workspace))
            status = "timeout" if rc is None else ("pass" if rc == 0 else "fail")
        else:
            status, out = js_runtime.run_cmd(self.runner_cmd(workspace, list(test_files)), workspace, timeout,
                                             self.env(workspace))
        import re
        m = re.search(r"Tests\s+(\d+) passed", out) or re.search(r"Tests:\s+(\d+) passed", out)
        return status, out, int(m.group(1)) if m else None

    run_tests = pytest

    def setup(self, deadline=None):
        self.emit({"type": "project", "info": {**self.info, "diff": self.diff}})
        from blitz import sandbox
        self.sandbox_image = None
        if sandbox.active():
            cmd, lock = install_command(self.root)
            self.sandbox_image = sandbox.node_project_image(self.root, cmd, lock, self.emit)
            nm, key, cached = None, self.sandbox_image, True
            self.emit({"type": "status", "message": f"🔒 Sandboxed: every test run in a throwaway container ({key})"})
        else:
            nm, key, cached = ensure_node_modules(self.root, self.emit)
        self.ws = Workspaces(self.root, self.workers)
        for w in [self.ws.base, *self.ws.paths]:
            link = w / "node_modules"
            if nm is not None and not link.exists():
                link.symlink_to(nm, target_is_directory=True)
        self.emit({"type": "status", "message": f"Workspace ready: {self.workers} worker copies"})
        self.emit({"type": "status", "message": f"Running the baseline test suite ({self.framework})…"})
        t0 = time.perf_counter()
        limit = self._limit(deadline, self.baseline_timeout)
        # baseline: the whole suite must pass, or (if at least one test passes) the test files that
        # already fail on the unmodified code are quarantined — excluded from mutant judging —
        # instead of aborting the run
        status, out, passed = self.pytest(self.ws.base, [], limit)
        self.baseline_ms = int((time.perf_counter() - t0) * 1000)
        if status == "timeout" and deadline is not None and time.perf_counter() >= deadline:
            from blitz.project import BudgetExpired
            raise BudgetExpired("The end-to-end budget ran out during the baseline tests.")
        if status != "pass":
            status, out, passed, quarantined = self._quarantine_baseline(limit)
            if not quarantined:
                raise ProjectError(f"The project's tests don't pass before mutation (baseline {status}). "
                                   f"Fix them first.\n{out[-1500:]}")
            self.quarantined = quarantined
            qset = set(quarantined)
            self.info["tests"] = [t for t in self.info["tests"] if t not in qset]
            self.baseline_ms = int((time.perf_counter() - t0) * 1000)
            self.emit({"type": "status", "message": f"{len(quarantined)} test file(s) failed before Blitz "
                           f"ran — quarantined (excluded from judging): {', '.join(quarantined)[:400]}"})
        self.emit({"type": "baseline", "status": status, "ms": self.baseline_ms, "tests_passed": passed,
                   "venv": key, "venv_cached": cached, "quarantined": self.quarantined})
        self.test_imports = {t: self._resolved_imports(t) for t in self.info["tests"]}

    def _quarantine_baseline(self, limit):
        """The baseline failed: run the whole suite once without --bail to list every failing
        test FILE (vitest/jest report `FAIL <file>`; a single test can't be excluded across
        runner versions, so the whole file is quarantined). Returns (status, out, passed,
        failing_files). Quarantine is only allowed when at least one test passes and at least
        one test file remains; otherwise the caller aborts as before. Not available in sandbox
        mode (the raw command differs): the run aborts as before."""
        if getattr(self, "sandbox_image", None):
            return "fail", "", None, []
        if self.framework == "vitest":
            entry = self.ws.base / "node_modules" / "vitest" / "vitest.mjs"
            cmd = js_runtime.vitest_cmd(entry, self.ws.base, [], own_runtime=False, bail=False)
        else:
            entry = self.ws.base / "node_modules" / "jest" / "bin" / "jest.js"
            cmd = ["node", str(entry), "--ci", "--silent", "--no-cache", "--watchman=false"]
        status, out = js_runtime.run_cmd(cmd, self.ws.base, limit, self.env(self.ws.base))
        if status == "timeout":
            return "fail", out, None, []
        fails = []
        for tok in re.findall(r"^\s*FAIL\s+(\S+)", out, re.M):
            tok = tok.replace("\\", "/")
            for t in self.info["tests"]:
                if (t == tok or t.endswith("/" + tok)) and t not in fails:
                    fails.append(t)
        m = re.search(r"Tests\s+[^\n]*?(\d+)\s+passed", out)
        n_pass = int(m.group(1)) if m else 0
        remaining = [t for t in self.info["tests"] if t not in set(fails)]
        if status != "pass" and fails and n_pass >= 1 and remaining:
            return "pass", out, n_pass, fails
        return "fail", out, n_pass or None, []

    def _resolve(self, from_rel, spec):
        if not spec.startswith("."):
            return None
        base = (self.root / Path(from_rel).parent / spec).resolve()
        for ext in RESOLVE_EXTS:
            cand = Path(str(base) + ext)
            if cand.is_file():
                try:
                    return str(cand.relative_to(self.root))
                except ValueError:
                    return None
        # TS ESM style: import "./x.js" that is really ./x.ts
        if base.suffix in (".js", ".mjs", ".cjs"):
            for ext in (".ts", ".tsx", ".mts", ".cts"):
                cand = base.with_suffix(ext)
                if cand.is_file():
                    return str(cand.relative_to(self.root))
        return None

    def _resolved_imports(self, rel):
        text = (self.root / rel).read_text(encoding="utf-8", errors="replace")
        return {r for r in (self._resolve(rel, s) for s in js_runtime.import_sources(text, rel)) if r}

    def _relevant(self, rel):
        direct = [t for t, imps in self.test_imports.items() if rel in imps]
        if direct:
            return sorted(direct)
        # one level of indirection: tests importing a module that imports `rel`
        importers = set()
        for src in self.info["sources"]:
            if src != rel and rel in self._resolved_imports(src):
                importers.add(src)
        return sorted(t for t, imps in self.test_imports.items() if imps & importers)

    def plan(self, smart=False, emit_calls=None, security=False, deadline=None, fast=False):
        next_id = 0
        smart_jobs = []
        for rel in self.info["sources"]:
            text = (self.root / rel).read_text(encoding="utf-8", errors="replace")
            self.sources_text[rel] = text
            rel_tests = self._relevant(rel) or list(self.info["tests"])
            self.file_tests[rel] = rel_tests
            first = Path(rel_tests[0])
            ext = ".ts" if self.lang_name(rel) == "typescript" or first.suffix in (".ts", ".tsx") else ".js"
            self.test_home[rel] = (str(first.parent), ext)
            try:
                muts = js_runtime.generate_mutants(text, rel)
            except SyntaxError:
                continue
            sec = []
            if security:
                sec, muts = self._with_security(text, muts, rel, self.lang_name(rel))
            all_muts, all_sec = muts, sec
            if self.diff:
                lines = set(self.diff["lines"].get(rel, []))
                muts = [m for m in muts if m["line"] in lines]
                sec = [m for m in sec if m["line"] in lines]
            muts = sorted(sec + self._sample(muts), key=lambda m: (m["line"], m["id"]))
            self._whole = getattr(self, "_whole", {})
            self._whole[rel] = sorted(all_sec + self._sample(all_muts), key=lambda m: (m["line"], m["id"]))
            for m in muts:
                self.mutants.append({**m, "id": next_id, "file": rel, "module": rel})
                next_id += 1
            if smart and (muts or self.diff):
                smart_jobs.append(rel)
        if smart and smart_jobs and ai.is_enabled():
            self.emit({"type": "status", "message": f"Asking Nexus for smart mutants in {len(smart_jobs)} file(s)…"})

            def one(rel):
                existing = set(js_runtime.normalize_many(
                    [m["code"] for m in self.mutants if m["file"] == rel], rel))

                def chat_fn(prompt, step):
                    extra = {}
                    if deadline is not None:
                        remaining = deadline - time.perf_counter()
                        if remaining <= 2:
                            raise TimeoutError("budget expired")
                        extra["timeout"] = max(5.0, min(20.0 if fast else 60.0, remaining))
                    reply, rec = ai.chat(prompt, f"smart mutants · {rel}", group="smart mutants", **extra)
                    if emit_calls:
                        emit_calls(rec)
                    return reply, rec
                try:
                    focus = self.diff["lines"].get(rel) if self.diff else None
                    extra, _, _err = generate_smart_mutants(self.sources_text[rel], chat_fn, 0, existing,
                                                            lang=self.lang_for(rel), security=security,
                                                            focus_lines=focus)
                except Exception:  # noqa: BLE001
                    extra = []
                if self.diff and not getattr(self, "diff_fallback", False):
                    lines = set(self.diff["lines"].get(rel, []))
                    extra = [m for m in extra if m["line"] in lines]
                return rel, extra

            with ThreadPoolExecutor(max_workers=8) as pool:
                for rel, extra in pool.map(one, smart_jobs):
                    for m in extra:
                        self.mutants.append({**m, "id": next_id, "file": rel, "module": rel})
                        next_id += 1
        if self.diff and not self.mutants:
            # the changed lines produced no mutants (rule-based or AI): mutate the whole changed files
            self.diff_fallback = True
            self.emit({"type": "status", "message": "No mutants on the changed lines — falling back to the whole "
                                                    "changed files."})
            for rel, muts in getattr(self, "_whole", {}).items():
                for m in muts:
                    self.mutants.append({**m, "id": next_id, "file": rel, "module": rel})
                    next_id += 1
        self._classify_noise()
        return self.mutants

    def _classify_noise(self):
        """Mark comment-only mutants (and TypeScript type-only mutants, unless the project's test
        run type-checks) as excluded: they cannot change runtime behaviour, so they are not
        missed behaviour and are kept out of the score."""
        typecheck = typecheck_enabled(self.root)
        by_file = {}
        for m in self.mutants:
            by_file.setdefault(m["file"], []).append(m)
        for rel, ms in by_file.items():
            try:
                labels = js_runtime.classify_mutants(self.sources_text[rel], rel, [m["code"] for m in ms])
            except js_runtime.JsError:
                continue
            for m, label in zip(ms, labels):
                if label == "type-only" and typecheck:
                    continue
                if label in ("docstring-only", "type-only"):
                    m["excluded"] = label

    # -- verified tests → files ------------------------------------------------------------
    def import_spec(self, rel):
        """How a test in this source's test home imports it (relative, no extension)."""
        home, _ = self.test_home[rel]
        spec = os.path.relpath(self.root / rel, self.root / home)
        spec = os.path.splitext(spec)[0].replace(os.sep, "/")
        return spec if spec.startswith(".") else "./" + spec

    def candidate_rel(self, rel):
        home, ext = self.test_home[rel]
        return str(Path(home) / f"blitz_candidate_{uuid.uuid4().hex[:8]}.test{ext}")

    def test_dir(self):
        return str(Path(self.info["tests"][0]).parent)

    def new_test_files(self, results):
        groups = {}
        for r in results:
            if r.get("verified") and r.get("test_code"):
                groups.setdefault(r.get("file") or r.get("module"), []).append(r["test_code"])
        files = {}
        for rel, codes in groups.items():
            home, ext = self.test_home.get(rel, (self.test_dir(), ".ts"))
            stem = Path(rel).stem
            out = str(Path(home) / f"blitz_{stem}.test{ext}")
            files[out] = merge_js_tests(codes, f"// Tests written by Blitz for {rel}.\n// Each test was verified: "
                                               "it passes on the current code and fails on the planted bug it targets.")
        return files

    def write_tests(self, results):
        written = []
        for rel, text in self.new_test_files(results).items():
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                text = merge_js_tests([path.read_text(), text])
            path.write_text(text)
            written.append(rel)
        return written

    def target(self):
        return JsProjectTarget(self)


class JsProjectTarget(ProjectTarget):
    """fixer target for a JS/TS project."""

    def lang_for(self, mutant):
        return self.p.lang_for(mutant["file"])

    def prompt_info(self, mutant):
        rel = mutant["file"]
        tests = self.p.file_tests.get(rel) or []
        test_text = ""
        if tests:
            t = (self.p.root / tests[0]).read_text(errors="replace").splitlines()
            test_text = "\n".join(t[:150]) + ("\n// ... (truncated)" if len(t) > 150 else "")
        spec = self.p.import_spec(rel)
        fw = self.p.framework
        fw_hint = ('`import { test, expect } from "vitest";`' if fw == "vitest" else
                   "the same Jest style as the existing tests (globals or `@jest/globals`)")
        return {
            "source": self._excerpt(self.p.sources_text[rel], mutant["line"]),
            "tests": test_text,
            "module": spec,
            "import_hint": f'imports what it needs from "{spec}" (exactly that path) and uses {fw_hint}',
        }

    def verify(self, test_code, mutant):
        rel = self.p.candidate_rel(mutant["file"])
        with self.p.ws.acquire() as w:
            path = w / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(test_code + "\n")
            try:
                timeout = max(js_runtime.JS_TEST_TIMEOUT_SECONDS, self.p.file_timeout.get(mutant["file"], 60))
                status, out, passed = self.p.pytest(w, [rel], timeout)
                if status != "pass":
                    return False, ("The new test does not pass on the ORIGINAL code "
                                   f"({self.p.framework} status: {status}). Output:\n{out[-1200:].strip()}")
                from blitz import assertions
                if (passed or 0) < 1:
                    return False, "No test ran on the ORIGINAL code (0 tests passed)."
                with swapped(w, mutant["file"], mutant["code"]):
                    status_mut, out_mut, _ = self.p.pytest(w, [rel], timeout)
                if status_mut != "fail":
                    return False, ("The new test still passes on the MUTANT code, so it does not catch the bug. "
                                   "Make sure it checks a value where the original and the mutated line behave "
                                   "differently.")
                kind = assertions.classify_failure("typescript", out_mut)
                if kind != "assertion":
                    return False, assertions.rejection("typescript", kind)
                return True, ""
            finally:
                path.unlink(missing_ok=True)

    def combine(self, test_codes):
        return merge_js_tests(test_codes) if test_codes else ""

    def compare(self, setup, call, mutant):
        rel = self.p.candidate_rel(mutant["file"]).replace("blitz_candidate_", "blitz_eval_")
        source = js_runtime.eval_test_source(setup, call, self.p.framework)
        results = []
        with self.p.ws.acquire() as w:
            path = w / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source)
            out_file = w / f".blitz_eval_{uuid.uuid4().hex[:8]}.json"
            try:
                if getattr(self.p, "sandbox_image", None):
                    from blitz import sandbox
                    for code in (None, mutant["code"]):
                        def once():
                            rc, out = sandbox.run(
                                self.p.sandbox_image, w,
                                self.p._sandbox_script([rel], "; echo; echo BLITZ_EVAL=$(cat /work/eval.json 2>/dev/null)"),
                                js_runtime.JS_TEST_TIMEOUT_SECONDS + 10,
                                env={**self.p.env(w), "BLITZ_EVAL_OUT": "/work/eval.json"})
                            return None if rc is None else js_runtime.parse_sandbox_eval(out)
                        if code is None:
                            results.append(once())
                        else:
                            with swapped(w, mutant["file"], code):
                                results.append(once())
                    code = "done"
                for code in ((None, mutant["code"]) if not getattr(self.p, "sandbox_image", None) else ()):
                    out_file.unlink(missing_ok=True)
                    cmd = self.p.runner_cmd(w, [rel])
                    if code is None:
                        js_runtime.run_cmd(cmd, w, js_runtime.JS_TEST_TIMEOUT_SECONDS,
                                           {**self.p.env(w), "BLITZ_EVAL_OUT": str(out_file)})
                    else:
                        with swapped(w, mutant["file"], code):
                            js_runtime.run_cmd(cmd, w, js_runtime.JS_TEST_TIMEOUT_SECONDS,
                                               {**self.p.env(w), "BLITZ_EVAL_OUT": str(out_file)})
                    results.append(js_runtime.read_eval_out(out_file))
            finally:
                path.unlink(missing_ok=True)
                out_file.unlink(missing_ok=True)
        if None in results:
            return None
        return results[0], results[1]

    def module_names(self):
        names = set()
        for rel, text in self.p.sources_text.items():
            names |= js_runtime.exported_names(text, rel)
        return names
