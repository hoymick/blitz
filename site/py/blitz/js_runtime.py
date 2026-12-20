"""JavaScript / TypeScript support: Node runtime, mutants, snippet runner.

A shared toolchain lives in ~/.blitz/js-runtime (like the cached venvs): @babel/parser
for the helper (mutants, parsing, exports, breaking inputs) and Vitest for snippet mode.
It is installed once with npm on first use. User projects use their own node_modules.

Everything that runs user code gets `runner.safe_env()` (no API keys or tokens).
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from blitz.runner import safe_env

JS_TEST_TIMEOUT_SECONDS = 30          # vitest/jest start-up is ~1-2s; keep headroom
RUNTIME_PACKAGES = {"@babel/parser": "8.1.7", "vitest": "5.1.2"}
HELPER = Path(__file__).with_name("js") / "helper.mjs"
JS_EXTS = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")
_NPM_ENV_EXTRA = ("npm_config_registry", "NPM_CONFIG_REGISTRY", "npm_config_cache", "NPM_CONFIG_CACHE")

_lock = threading.Lock()
_ready = None


class JsError(RuntimeError):
    pass


def runtime_dir():
    return Path(os.environ.get("BLITZ_HOME") or Path.home() / ".blitz") / "js-runtime"


def node_available():
    return shutil.which("node") is not None and shutil.which("npm") is not None


def npm_env(extra=None):
    env = safe_env(extra, for_pip=True)  # proxies, certs (no credentials)
    for k in _NPM_ENV_EXTRA:
        if k in os.environ:
            env[k] = os.environ[k]
    env.update({"CI": "1", "FORCE_COLOR": "0", "NO_COLOR": "1", "npm_config_update_notifier": "false",
                "npm_config_fund": "false", "npm_config_audit": "false"})
    return env


def ensure_runtime(emit=None):
    """Install the shared toolchain once; copy the helper next to its node_modules."""
    global _ready
    with _lock:
        if _ready:
            return _ready
        if not node_available():
            raise JsError("JavaScript/TypeScript support needs Node.js 18+ and npm on PATH.")
        rt = runtime_dir()
        rt.mkdir(parents=True, exist_ok=True)
        pkg = {"private": True, "type": "module", "dependencies": RUNTIME_PACKAGES}
        want = json.dumps(pkg, indent=1, sort_keys=True)
        pkg_path = rt / "package.json"
        installed = all((rt / "node_modules" / name / "package.json").exists() for name in RUNTIME_PACKAGES)
        if not installed or not pkg_path.exists() or pkg_path.read_text() != want:
            if emit:
                emit({"type": "status", "message": "Installing the JS toolchain (@babel/parser, vitest) once…"})
            pkg_path.write_text(want)
            res = subprocess.run(["npm", "install", "--no-audit", "--no-fund", "--silent"], cwd=rt,
                                 capture_output=True, text=True, timeout=600, env=npm_env())
            if res.returncode != 0:
                raise JsError("npm install for the JS toolchain failed:\n" + (res.stderr or res.stdout)[-1500:])
        helper = rt / "helper.mjs"
        if not helper.exists() or helper.read_bytes() != HELPER.read_bytes():
            shutil.copyfile(HELPER, helper)
        _ready = rt
        return rt


def helper(cmd, **payload):
    rt = ensure_runtime()
    res = subprocess.run(["node", str(rt / "helper.mjs")], input=json.dumps({"cmd": cmd, **payload}),
                         capture_output=True, text=True, timeout=60, env=safe_env())
    try:
        out = json.loads(res.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise JsError(f"JS helper failed: {(res.stderr or res.stdout)[-500:]}") from exc
    if out.get("error") and cmd != "parse":   # `parse` reports syntax errors as data
        raise JsError(out["error"])
    return out


# --- language detection ----------------------------------------------------------------

def is_js_path(path):
    p = str(path).lower()
    return p.endswith(JS_EXTS) and not p.endswith(".d.ts")


def detect_language(code, tests=""):
    """'python', 'typescript', 'javascript' or 'rust' for a pasted snippet."""
    text = f"{code}\n{tests}"
    if re.search(r"\bfn\s+\w+\s*[\(<]|\blet\s+mut\b|\bimpl\s+\w|\bpub\s+fn\b|\buse\s+\w+::|#\[test\]|\b->\s*(?:Result|Option)<|\b(?:i32|u32|usize|f64)\b", text) \
            and not re.search(r"^\s*def \w+\(", text, re.M):
        return "rust"
    py = len(re.findall(r"^\s*(def |class \w+.*:\s*$|from \w[\w.]* import |import \w+\s*$|elif |@pytest)", text, re.M))
    js = len(re.findall(r"\b(function\b|const |let |=>|export |import .* from ['\"]|expect\(|describe\(|"
                        r"test\(['\"`]|it\(['\"`])", text))
    if js <= py:
        return "python"
    ts = re.search(r":\s*(number|string|boolean|void|unknown|any|Record<|Array<|\w+\[\])\b|\binterface \w+|"
                   r"\btype \w+\s*=|\bas const\b|<\w+>\(", text)
    return "typescript" if ts else "javascript"


def snippet_filename(lang):
    return "code_under_test.ts" if lang == "typescript" else "code_under_test.js"


def generate_mutants(code, filename):
    """Same mutant JSON as the Python engine: [{id, line, before, after, code}]."""
    try:
        return helper("mutants", code=code, filename=filename)["mutants"]
    except JsError as exc:
        raise SyntaxError(str(exc)) from exc


def parse_check(code, filename):
    """(ok, normalized_token_string_or_error)."""
    out = helper("parse", code=code, filename=filename)
    return out["ok"], out["normalized"] if out["ok"] else out["error"]


def classify_mutants(code, filename, codes):
    """Per mutant: "docstring-only" (comments/whitespace only), "type-only" (TypeScript type
    syntax only, erased at runtime) or None (changes runtime behaviour)."""
    return helper("classify", code=code, filename=filename, codes=list(codes))["labels"]


def normalize_many(codes, filename):
    return helper("normalize_many", codes=list(codes), filename=filename)["normalized"]


def security_candidates(code, filename):
    """Guard removals, Math.round -> Math.trunc and secret leaks (classified in blitz.security)."""
    try:
        return helper("security", code=code, filename=filename)["candidates"]
    except JsError:
        return []


def exported_names(code, filename):
    try:
        return set(helper("exports", code=code, filename=filename)["names"])
    except JsError:
        return set()


def import_sources(code, filename):
    try:
        return helper("imports", code=code, filename=filename)["sources"]
    except JsError:
        return []


def breaking_call(test_code, filename, names):
    try:
        out = helper("breaking", code=test_code, filename=filename, names=sorted(names))
    except JsError:
        return None
    return (out["setup"], out["call"], out["display"]) if out.get("call") else None


# --- running tests ---------------------------------------------------------------------

def vitest_cmd(vitest_entry, root, files, extra=(), own_runtime=True, bail=True):
    """`own_runtime`: Blitz's pinned Vitest 5 (caches off). A project's Vitest may be any version,
    so only long-stable flags are passed to it. `bail=False` runs every test file (baseline
    discovery: which files already fail on the unmodified code)."""
    flags = ["--reporter=dot", "--no-color"]
    if bail:
        flags += ["--bail=1"]
    if own_runtime:
        flags += ["--no-cache", "--no-fsModuleCache"]
    return ["node", str(vitest_entry), "run", "--root", str(root), *flags, *extra, *files]


def run_cmd(cmd, cwd, timeout, env_extra=None):
    """(status, output) with status pass | fail | timeout."""
    try:
        res = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                             env=safe_env({"CI": "1", "FORCE_COLOR": "0", "NO_COLOR": "1", **(env_extra or {})}))
    except subprocess.TimeoutExpired:
        return "timeout", ""
    return ("pass" if res.returncode == 0 else "fail"), (res.stdout or "") + (res.stderr or "")


def _snippet_dir(code, tests, lang):
    """Temp folder: ./code_under_test.{ts,js} + one file per test text (blitz_N.test.ts)."""
    rt = ensure_runtime()
    tmp = Path(tempfile.mkdtemp(prefix="blitz-js-"))
    (tmp / "node_modules").symlink_to(rt / "node_modules", target_is_directory=True)
    (tmp / "package.json").write_text('{"private": true, "type": "module"}\n')
    (tmp / snippet_filename(lang)).write_text(code)
    ext = ".ts" if lang == "typescript" else ".js"
    files = []
    for i, text in enumerate([tests] if isinstance(tests, str) else (tests or [])):
        name = f"blitz_{i}.test{ext}"
        (tmp / name).write_text(text)
        files.append(name)
    return rt, tmp, ext, files


def run_snippet_tests(code, tests, lang):
    """Vitest on a pasted module + tests (the module is ./code_under_test).

    `tests` is one test file's text or a list of them (each becomes its own file, so their
    imports never collide)."""
    rt, tmp, ext, files = _snippet_dir(code, tests, lang)
    try:
        sb = _sandboxed()
        if sb:
            rc, out = sb.run(sb.node_image(), tmp, sb.COPY_IN + _SANDBOX_LINK + " ".join(
                vitest_cmd("node_modules/vitest/vitest.mjs", "/work", files)), JS_TEST_TIMEOUT_SECONDS + 10)
            return ("timeout", "") if rc is None else (("pass" if rc == 0 else "fail"), out)
        return run_cmd(vitest_cmd(rt / "node_modules" / "vitest" / "vitest.mjs", tmp, files),
                       tmp, JS_TEST_TIMEOUT_SECONDS)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


_SANDBOX_LINK = "rm -f node_modules && ln -s /opt/blitz-js/node_modules node_modules && "


def _sandboxed():
    from blitz import sandbox
    return sandbox if sandbox.active() else None


def parse_sandbox_eval(out):
    for line in (out or "").splitlines():
        if line.startswith("BLITZ_EVAL="):
            try:
                return json.loads(line[len("BLITZ_EVAL="):])
            except json.JSONDecodeError:
                return None
    return None


# --- evaluating a call (breaking inputs, equivalence) --------------------------------------

_REPR = r"""
function __blitzRepr(v) {
  if (v === undefined) return "undefined";
  if (typeof v === "number") return Number.isNaN(v) ? "NaN" : String(v);
  if (typeof v === "bigint") return v + "n";
  if (typeof v === "function") return "[function]";
  if (v instanceof Map) return "Map(" + JSON.stringify([...v]) + ")";
  if (v instanceof Set) return "Set(" + JSON.stringify([...v]) + ")";
  try { return JSON.stringify(v); } catch (e) { return String(v); }
}
"""


def eval_test_source(setup, call, framework):
    """A one-test file that evaluates `call` and writes its repr to $BLITZ_EVAL_OUT."""
    head = 'import { test } from "vitest";\n' if framework == "vitest" else ""
    lines = setup.splitlines()
    imports = [l for l in lines if l.lstrip().startswith("import ")]
    rest = [l for l in lines if not l.lstrip().startswith("import ")]
    return (head + "\n".join(imports) + "\n" + _REPR + "\n"
            "test(\"blitz_eval\", async () => {\n"
            + "\n".join("  " + l for l in rest) + "\n"
            "  let __out;\n"
            f"  try {{ __out = __blitzRepr(await (async () => ({call}))()); }}\n"
            "  catch (e) { __out = \"throws \" + ((e && e.constructor && e.constructor.name) || \"Error\"); }\n"
            + ("  const __fs = require(\"fs\");\n" if framework == "jest" else
               "  const __fs = await import(\"node:fs\");\n") +
            "  __fs.writeFileSync(process.env.BLITZ_EVAL_OUT, JSON.stringify(String(__out).slice(0, 400)));\n"
            "});\n")


def read_eval_out(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError):
        return None


def eval_on_snippet(code, setup, call, lang):
    rt, tmp, ext, _ = _snippet_dir(code, None, lang)
    out_file = tmp / "eval.json"
    try:
        (tmp / f"blitz_eval.test{ext}").write_text(eval_test_source(setup, call, "vitest"))
        sb = _sandboxed()
        if sb:
            rc, out = sb.run(sb.node_image(), tmp, sb.COPY_IN + _SANDBOX_LINK + " ".join(
                vitest_cmd("node_modules/vitest/vitest.mjs", "/work", [f"blitz_eval.test{ext}"]))
                + "; echo; echo BLITZ_EVAL=$(cat /work/eval.json 2>/dev/null)",
                JS_TEST_TIMEOUT_SECONDS + 10, env={"BLITZ_EVAL_OUT": "/work/eval.json"})
            return None if rc is None else parse_sandbox_eval(out)
        run_cmd(vitest_cmd(rt / "node_modules" / "vitest" / "vitest.mjs", tmp, [f"blitz_eval.test{ext}"]),
                tmp, JS_TEST_TIMEOUT_SECONDS, {"BLITZ_EVAL_OUT": str(out_file)})
        return read_eval_out(out_file)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
