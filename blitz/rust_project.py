"""Rust project mode (Cargo crates): tree-sitter mutants, `cargo test` per mutant.

- Detection: Cargo.toml. A single crate, or a workspace (each file is mutated and tested in the
  member crate that owns it: `cargo test -p <crate>`).
- Baseline: the crate's tests must pass. That build warms the target dir, which is copied to
  every worker copy, so each mutant is an incremental rebuild.
- Mutants that don't compile get the status "uncompiled": reported separately, never counted.
- Swarm tests: `#[test] fn blitz_*()` functions are appended to the mutated module inside a
  `#[cfg(test)] mod blitz_tests { use super::*; ... }`, so unit tests reach private functions.
"""

import json
import os
import re
import shutil
import subprocess
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from blitz import ai, rust_lang
from blitz.project import (DEFAULT_BASELINE_TIMEOUT, DEFAULT_MAX_FILES, DEFAULT_MAX_MUTANTS_PER_FILE, Project,
                           ProjectError, ProjectTarget, Workspaces, changed_lines, match_include, swapped)
from blitz.rust_lang import RUST
from blitz.smart_mutants import generate_smart_mutants

RUST_TEST_TIMEOUT_SECONDS = 90
RUST_DIFF_PATTERNS = ("*.rs",)
_COMPILE_RX = re.compile(r"error\[E\d+\]|could not compile|error: expected|error: mismatched|error: cannot|error: no method|error: no field")


def is_rust_project(root):
    return (Path(root) / "Cargo.toml").exists()


def _cargo_env(workspace, extra=None):
    from blitz.runner import safe_env
    env = safe_env(extra)
    env.update({"CARGO_NET_OFFLINE": "true", "CARGO_TERM_COLOR": "never", "RUST_BACKTRACE": "0",
                "CARGO_TARGET_DIR": str(Path(workspace) / "target")})
    if os.environ.get("BLITZ_CARGO_JOBS"):        # bound Cargo concurrency (e.g. in parallel benchmarks)
        env["CARGO_BUILD_JOBS"] = os.environ["BLITZ_CARGO_JOBS"]
    return env


def crates_of(root):
    """{crate name: crate dir relative to root} for a crate or a workspace."""
    root = Path(root)
    top = tomllib.loads((root / "Cargo.toml").read_text(encoding="utf-8", errors="replace"))
    if "package" in top and top["package"].get("name"):
        return {top["package"]["name"]: Path(".")}
    out = {}
    for pattern in top.get("workspace", {}).get("members", []):
        for d in sorted(root.glob(pattern)):
            c = d / "Cargo.toml"
            if c.exists():
                try:
                    name = tomllib.loads(c.read_text()).get("package", {}).get("name")
                except tomllib.TOMLDecodeError:
                    name = None
                if name:
                    out[name] = d.relative_to(root)
    return out


def detect_rust(root, include=None):
    root = Path(root).resolve()
    try:
        crates = crates_of(root)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ProjectError(f"Can't read Cargo.toml: {exc}") from exc
    if not crates:
        raise ProjectError("No Cargo package found (a virtual workspace needs `members` with crates).")
    sources, tests = [], []
    for name, cdir in crates.items():
        base = root / cdir
        for p in sorted((base / "src").rglob("*.rs")) if (base / "src").is_dir() else []:
            rel = p.relative_to(root).as_posix()
            sources.append(rel)
            tests.append(rel)          # unit tests live in the crate's src files
        for p in sorted((base / "tests").rglob("*.rs")) if (base / "tests").is_dir() else []:
            tests.append(p.relative_to(root).as_posix())
    include_matches = None
    if include:
        include_matches = match_include(sources, include)
        wanted = {f for files in include_matches.values() for f in files}
        if not wanted:
            raise ProjectError(f"No source file matches {', '.join(include)}. Files Blitz can mutate here: "
                               + ", ".join(sources[:15]) + (" …" if len(sources) > 15 else ""))
        sources = [s for s in sources if s in wanted]
    return {
        "root": str(root), "language": "rust", "framework": "cargo test", "src_roots": ["."],
        "sources": sources, "tests": tests, "conftests": [], "configs": ["Cargo.toml"] + (
            ["Cargo.lock"] if (root / "Cargo.lock").exists() else []),
        "requirements": [], "testpaths": None, "include_matches": include_matches,
        "crates": {name: cdir.as_posix() for name, cdir in crates.items()},
    }


class RustProject(Project):
    language = "rust"

    def __init__(self, root, include=None, max_files=DEFAULT_MAX_FILES,
                 max_mutants_per_file=DEFAULT_MAX_MUTANTS_PER_FILE, workers=None,
                 baseline_timeout=DEFAULT_BASELINE_TIMEOUT, diff_ref=None, emit=None):
        self.root = Path(root).resolve()
        self.emit = emit or (lambda ev: None)
        self.info = detect_rust(self.root, include)
        self.crates = self.info["crates"]
        if not self.info["tests"]:
            raise ProjectError("No Rust source or test files found (looked for src/**/*.rs and tests/**/*.rs).")
        self.diff = None
        if diff_ref is not None:
            lines, ref = changed_lines(self.root, None if diff_ref == "auto" else diff_ref, RUST_DIFF_PATTERNS)
            self.diff = {"ref": ref, "lines": {k: sorted(v) for k, v in lines.items()}}
            self.info["sources"] = [s for s in self.info["sources"] if s in lines]
        self.info["sources"] = self.info["sources"][:max_files]
        if not self.info["sources"]:
            raise ProjectError("No source files to mutate" + (" in the diff." if self.diff else "."))
        self.max_mutants_per_file = max_mutants_per_file
        self.workers = workers or max(2, min(4, os.cpu_count() or 2))   # cargo builds are CPU-heavy
        self.baseline_timeout = baseline_timeout
        self.python = None
        self.ws = None
        self.test_imports = {}
        self.file_tests = {}       # source rel -> [crate]
        self.file_timeout = {}
        self.file_baseline_s = {}
        self.sources_text = {}
        self.mutants = []

    def crate_for(self, rel):
        """The member crate that owns `rel` (longest matching crate dir)."""
        best = None
        for name, cdir in self.crates.items():
            prefix = "" if cdir in (".", "") else cdir.rstrip("/") + "/"
            if rel.startswith(prefix) and (best is None or len(prefix) > best[1]):
                best = (name, len(prefix))
        return best[0] if best else next(iter(self.crates))

    def env(self, workspace):
        return _cargo_env(workspace)

    def pytest(self, workspace, test_files, timeout, extra_args=()):
        crate = test_files[0] if test_files else next(iter(self.crates))
        if getattr(self, "sandbox_image", None):
            from blitz import sandbox
            args = " ".join(extra_args)
            script = ("cp -r /src/. /work/ && cp -r /deps/target /work/target && cd /work && "
                      f"CARGO_TARGET_DIR=/work/target cargo test --quiet --offline --lib --tests -p {crate} {args}")
            rc, out = sandbox.run(self.sandbox_image, workspace, script, timeout + 10,
                                  env={"CARGO_NET_OFFLINE": "true"}, tmpfs_mb=sandbox.RUST_TMPFS_MB)
            if rc is None:
                return "timeout", "", None
            m = re.search(r"(\d+) passed", out)
            passed = int(m.group(1)) if m else None
            if rc == 0:
                return ("pass" if passed else "zero_tests"), out, passed
            if _COMPILE_RX.search(out):
                return "compile_error", out, passed
            return "fail", out, passed
        # --lib --tests: unit + integration tests only. Doc-tests are not mutation-judging targets
        # and took 13.2 s of every 15 s test run on unicode-segmentation.
        cmd = ["cargo", "test", "--quiet", "--offline", "--lib", "--tests", "-p", crate, *extra_args]
        try:
            res = subprocess.run(cmd, cwd=workspace, capture_output=True, text=True, timeout=timeout,
                                 env=_cargo_env(workspace))
        except subprocess.TimeoutExpired:
            return "timeout", "", None
        out = (res.stdout or "") + (res.stderr or "")
        m = re.search(r"(\d+) passed", out)
        passed = int(m.group(1)) if m else None
        if res.returncode == 0:
            if not passed:            # nothing ran (e.g. a filter that matched no test): not a pass
                return "zero_tests", out, passed
            return "pass", out, passed
        if _COMPILE_RX.search(out):
            return "compile_error", out, passed
        return "fail", out, passed

    def setup(self, deadline=None):
        self.emit({"type": "project", "info": {**self.info, "diff": self.diff}})
        from blitz import sandbox
        self.sandbox_image = None
        if sandbox.active():
            self.sandbox_image = sandbox.rust_project_image(self.root, self.emit)
            self.ws = Workspaces(self.root, self.workers)
            self.emit({"type": "status", "message": f"🔒 Sandboxed: every cargo test run in a throwaway container ({self.sandbox_image})"})
            self.emit({"type": "status", "message": "Running the baseline tests (cargo test, sandbox)…"})
            t0 = time.perf_counter()
            crate = self.crate_for(self.info["sources"][0])
            limit = self._limit(deadline, self.baseline_timeout)
            status, out, passed = self.pytest(self.ws.base, [crate], limit)
            self.baseline_ms = int((time.perf_counter() - t0) * 1000)
            if status == "timeout" and deadline is not None and time.perf_counter() >= deadline:
                from blitz.project import BudgetExpired
                raise BudgetExpired("The end-to-end budget ran out during the baseline tests.")
            if status != "pass":
                raise ProjectError(f"The project's tests don't pass before mutation (baseline {status}). "
                                   f"Fix them first.\n{out[-1500:]}")
            self.emit({"type": "baseline", "status": status, "ms": self.baseline_ms, "tests_passed": passed,
                       "venv": self.sandbox_image, "venv_cached": True})
            return
        if not rust_lang.available():
            raise ProjectError("Rust support needs `cargo` and `rustc` on PATH (install with rustup: https://rustup.rs).")
        self.ws = Workspaces(self.root, self.workers)
        # reuse a warm build of the project (its own target/) as the starting point: a
        # copy-on-write clone where the filesystem supports it, so the baseline is incremental
        src_target = self.root / "target"
        if src_target.is_dir() and not (self.ws.base / "target").exists():
            r = subprocess.run(["cp", "-cR", str(src_target), str(self.ws.base / "target")], capture_output=True)
            if r.returncode != 0:
                shutil.rmtree(self.ws.base / "target", ignore_errors=True)
        self.emit({"type": "status", "message": f"Workspace ready: {self.workers} worker copies"})
        self.emit({"type": "status", "message": "Building and running the baseline tests (cargo test)…"})
        t0 = time.perf_counter()
        # the first build may need the network to fetch crates; mutant runs are --offline
        crate = self.crate_for(self.info["sources"][0])
        try:
            res = subprocess.run(["cargo", "test", "--quiet", "--lib", "--tests", "-p", crate], cwd=self.ws.base, capture_output=True,
                                 text=True, timeout=self._limit(deadline, self.baseline_timeout),
                                 env={**_cargo_env(self.ws.base), "CARGO_NET_OFFLINE": "false"})
            status = "pass" if res.returncode == 0 else "fail"
            out = (res.stdout or "") + (res.stderr or "")
        except subprocess.TimeoutExpired:
            status, out = "timeout", ""
        self.baseline_ms = int((time.perf_counter() - t0) * 1000)
        if status != "pass":
            raise ProjectError(f"The project's tests don't pass before mutation (baseline {status}). "
                               f"Fix them first.\n{out[-1500:]}")
        m = re.search(r"(\d+) passed", out)
        # warm every worker copy with the built target dir: each mutant is then an incremental rebuild
        for w in self.ws.paths:
            target = w / "target"
            if target.exists():
                shutil.rmtree(target, ignore_errors=True)
            if (self.ws.base / "target").exists():
                r = subprocess.run(["cp", "-cR", str(self.ws.base / "target"), str(target)], capture_output=True)
                if r.returncode != 0:          # no copy-on-write clone here: a plain copy
                    shutil.rmtree(target, ignore_errors=True)
                    shutil.copytree(self.ws.base / "target", target)
        self.emit({"type": "baseline", "status": status, "ms": self.baseline_ms,
                   "tests_passed": int(m.group(1)) if m else None, "venv": "cargo", "venv_cached": False})

    def _sample(self, muts):
        if len(muts) > self.max_mutants_per_file:
            step = len(muts) / self.max_mutants_per_file
            muts = [muts[int(i * step)] for i in range(self.max_mutants_per_file)]
        return muts

    def plan(self, smart=False, emit_calls=None, security=False, deadline=None, fast=False):
        """Fast mode (small call budget): no smart-mutant generation — every AI call goes to writing
        tests — and the mutant pool is small and made of the mutants nearest the changed lines."""
        if fast:
            smart = False
        cap = min(self.max_mutants_per_file, 6) if fast else self.max_mutants_per_file

        def nearest(muts, lines):
            """The `cap` mutants closest to the changed lines (ties: lower line, lower id)."""
            def dist(m):
                return min(abs(m["line"] - ln) for ln in lines) if lines else 0
            return sorted(muts, key=lambda m: (dist(m), m["line"], m["id"]))[:cap]

        next_id = 0
        smart_jobs = []
        for rel in self.info["sources"]:
            text = (self.root / rel).read_text(encoding="utf-8", errors="replace")
            self.sources_text[rel] = text
            crate = self.crate_for(rel)
            self.file_tests[rel] = [crate]
            try:
                muts = rust_lang.generate_mutants(text)
            except SyntaxError:
                continue
            whole = self._sample(muts)
            if self.diff:
                lines = set(self.diff["lines"].get(rel, []))
                on_lines = [m for m in muts if m["line"] in lines]
                muts = nearest(on_lines, lines) if fast else self._sample(on_lines)
            else:
                muts = self._sample(muts)
            self._whole = getattr(self, "_whole", {})
            self._whole[rel] = whole
            for m in muts:
                self.mutants.append({**m, "id": next_id, "file": rel, "module": crate})
                next_id += 1
            if smart and (muts or self.diff):
                smart_jobs.append(rel)
        if smart and smart_jobs and ai.is_enabled():
            self.emit({"type": "status", "message": f"Asking Nexus for smart mutants in {len(smart_jobs)} file(s)…"})

            def one(rel):
                existing = set()
                for m in self.mutants:
                    if m["file"] == rel:
                        try:
                            existing.add(rust_lang.normalize(m["code"]))
                        except SyntaxError:
                            pass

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
                focus = self.diff["lines"].get(rel) if self.diff else None
                try:
                    extra, _, _err = generate_smart_mutants(self.sources_text[rel], chat_fn, 0, existing,
                                                            lang=RUST, focus_lines=focus)
                except Exception:  # noqa: BLE001
                    extra = []
                if self.diff and not getattr(self, "diff_fallback", False):
                    lines = set(self.diff["lines"].get(rel, []))
                    extra = [m for m in extra if m["line"] in lines]
                return rel, extra

            with ThreadPoolExecutor(max_workers=8) as pool:
                for rel, extra in pool.map(one, smart_jobs):
                    crate = self.crate_for(rel)
                    for m in extra:
                        self.mutants.append({**m, "id": next_id, "file": rel, "module": crate})
                        next_id += 1
        if self.diff and not self.mutants:
            # the changed lines produced no mutants: mutate the whole changed files, nearest the
            # changed lines first (in fast mode: only the nearest few)
            self.diff_fallback = True
            self.emit({"type": "status", "message": "No mutants on the changed lines — falling back to the whole "
                                                    "changed files."})
            for rel, muts in getattr(self, "_whole", {}).items():
                crate = self.crate_for(rel)
                if fast:
                    lines = set(self.diff["lines"].get(rel, []))
                    allm = rust_lang.generate_mutants(self.sources_text[rel])
                    muts = nearest(allm, lines)
                for m in muts:
                    self.mutants.append({**m, "id": next_id, "file": rel, "module": crate})
                    next_id += 1
        return self.mutants

    # -- verified tests: a #[cfg(test)] mod blitz_tests appended to the module -----------------------
    def test_block(self, codes):
        body = "\n\n".join(c.strip("\n") for c in codes if c and c.strip())
        indented = "\n".join("    " + l if l.strip() else l for l in body.splitlines())
        return f"#[cfg(test)]\nmod blitz_tests {{\n    use super::*;\n\n{indented}\n}}\n"

    def new_test_files(self, results):
        """{source rel: test block to append to that module}."""
        groups = {}
        for r in results:
            if r.get("verified") and r.get("test_code"):
                groups.setdefault(r.get("file") or r.get("module"), []).append(r["test_code"])
        return {rel: self.test_block(codes) for rel, codes in groups.items()}

    def write_tests(self, results):
        written = []
        for rel, block in self.new_test_files(results).items():
            path = self.root / rel
            existing = path.read_text() if path.exists() else ""
            if "mod blitz_tests {" in existing:     # replace an earlier Blitz block
                existing = existing[:existing.index("#[cfg(test)]\nmod blitz_tests {")].rstrip("\n") + "\n"
            path.write_text(existing.rstrip("\n") + "\n\n" + block)
            written.append(rel)
        return written

    def target(self):
        return RustProjectTarget(self)


class RustProjectTarget(ProjectTarget):
    """fixer target for a Rust crate."""

    lang = RUST

    def __init__(self, project):
        super().__init__(project)

    def prompt_info(self, mutant):
        rel = mutant["file"]
        text = self.p.sources_text[rel]
        existing = ""
        m = re.search(r"#\[cfg\(test\)\][\s\S]*$", text)
        if m:
            existing = m.group(0)
        return {
            "source": self._excerpt(text, mutant["line"]),
            "tests": existing or "// no unit tests in this file yet",
            "module": mutant["module"],
            "import_hint": ("calls the module's functions directly (the candidate is placed in "
                            "`mod blitz_candidate { use super::*; ... }` at the end of the same file)"),
        }

    def _candidate_source(self, original, test_code):
        return original.rstrip("\n") + "\n\n" + rust_lang.wrap_tests(test_code, "blitz_candidate")

    def verify(self, test_code, mutant):
        name = rust_lang.extract_test_name(test_code)
        if not name:
            return False, "The reply has no `#[test] fn ...` function."
        rel, crate = mutant["file"], mutant["module"]
        original = self.p.sources_text[rel]
        base_timeout = max(RUST_TEST_TIMEOUT_SECONDS, self.p.file_timeout.get(rel, 60))

        def left():
            return self._deadline_timeout(base_timeout)

        timeout = left()
        if timeout <= 0:
            return False, "Timeout: budget expired before verifying the candidate."
        with self.p.ws.acquire() as w:
            path = w / rel
            try:
                path.write_text(self._candidate_source(original, test_code))
                status, out, _ = self.p.pytest(w, [crate], timeout,
                                               extra_args=[f"blitz_candidate::{name}"])
                if status == "compile_error":
                    return False, ("The new test does not compile on the ORIGINAL code. Compiler output:\n"
                                   + out[-1200:].strip())
                if status == "zero_tests":
                    return False, "The selected test did not run on the ORIGINAL code (0 tests executed)."
                if status == "timeout":
                    return False, "Timeout: cargo test timed out while checking the ORIGINAL code."
                if status != "pass":
                    return False, ("The new test does not pass on the ORIGINAL code (cargo test status: "
                                   f"{status}). Output:\n{out[-1200:].strip()}")
                timeout = left()
                if timeout <= 0:
                    return False, "Timeout: budget expired before checking the mutant."
                path.write_text(self._candidate_source(mutant["code"], test_code))
                status_mut, out_mut, _ = self.p.pytest(w, [crate], timeout,
                                                       extra_args=[f"blitz_candidate::{name}"])
                if status_mut == "compile_error":
                    return False, "The new test compiles on the original but not on the mutant."
                if status_mut == "zero_tests":
                    return False, "The selected test did not run on the MUTANT code (0 tests executed)."
                if status_mut == "timeout":
                    return False, "Timeout: cargo test timed out while checking the mutant."
                if status_mut != "fail":
                    return False, ("The new test still passes on the MUTANT code, so it does not catch the bug. "
                                   "Make sure it checks a value where the original and the mutated line behave "
                                   "differently.")
                from blitz import assertions
                kind = assertions.classify_failure("rust", out_mut)
                if kind != "assertion":
                    return False, assertions.rejection("rust", kind)
                return True, ""
            finally:
                path.write_text(original)

    def combine(self, test_codes):
        return self.p.test_block(test_codes) if test_codes else ""

    def rescore(self, mutants, verified_results):
        blocks = self.p.new_test_files(verified_results)
        out = []
        for m in mutants:
            block = blocks.get(m["file"], "")
            out.append(self.p.judge({**m, "code": m["code"] + ("\n\n" + block if block else "")}))
        return out

    def _eval(self, w, rel, crate, source, call, timeout, setup=""):
        timeout = self._deadline_timeout(timeout)
        if timeout <= 0:
            return None
        setup_lines = "\n".join("        " + l for l in (setup or "").splitlines() if l.strip())
        module = ("#[cfg(test)]\nmod blitz_eval {\n    use super::*;\n    #[test]\n    fn blitz_eval_run() {\n"
                  + (setup_lines + "\n" if setup_lines else "")
                  + f"        let v = {{ {call} }};\n        println!(\"BLITZ_RESULT={{:?}}\", v);\n    }}\n}}\n")
        path = w / rel
        original = path.read_text()
        try:
            path.write_text(source.rstrip("\n") + "\n\n" + module)
            status, out, _ = self.p.pytest(w, [crate], timeout,
                                           extra_args=["blitz_eval::blitz_eval_run", "--", "--nocapture"])
        finally:
            path.write_text(original)
        if status == "timeout":
            return "times out"
        mm = re.search(r"BLITZ_RESULT=(.*)", out)
        if mm:
            return mm.group(1).strip()[:400]
        if status == "compile_error":
            return None
        return "panics"

    def compare(self, setup, call, mutant):
        rel, crate = mutant["file"], mutant["module"]
        timeout = max(RUST_TEST_TIMEOUT_SECONDS, self.p.file_timeout.get(rel, 60))
        with self.p.ws.acquire() as w:
            original = self._eval(w, rel, crate, self.p.sources_text[rel], call, timeout, setup)
            mutated = self._eval(w, rel, crate, mutant["code"], call, timeout, setup)
        if original is None or mutated is None:
            return None
        return original, mutated

    def module_names(self):
        names = set()
        for text in self.p.sources_text.values():
            try:
                names |= rust_lang.function_names(text)
            except Exception:  # noqa: BLE001
                continue
        return names
