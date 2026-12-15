"""Run pytest (or small Python snippets) against code in a throwaway folder.

All user-code subprocesses get a *whitelisted* environment, so secrets such
as FIREWORKS_API_KEY or GITHUB_TOKEN never reach code under test.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TEST_TIMEOUT_SECONDS = 10

# Only these variables are passed to user code. Everything else (API keys,
# tokens, cloud credentials, ...) is dropped.
_ENV_WHITELIST = {
    "PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "LANGUAGE", "TERM",
    "TMPDIR", "TEMP", "TMP", "TZ", "SYSTEMROOT", "COMSPEC", "WINDIR",
    "PYTHONHASHSEED", "PYTHONIOENCODING", "PYTHONUTF8",
}
_ENV_PREFIX_WHITELIST = ("LC_",)
# pip (venv setup) additionally needs proxy/index settings — never credentials.
_PIP_EXTRA = {"HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy",
              "no_proxy", "PIP_INDEX_URL", "PIP_EXTRA_INDEX_URL", "PIP_TRUSTED_HOST",
              "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "PIP_CACHE_DIR"}


def safe_env(extra=None, for_pip=False):
    """A minimal environment for user-code subprocesses (no secrets)."""
    allowed = _ENV_WHITELIST | (_PIP_EXTRA if for_pip else set())
    env = {
        k: v for k, v in os.environ.items()
        if k in allowed or k.startswith(_ENV_PREFIX_WHITELIST)
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if extra:
        env.update(extra)
    return env


SANDBOX_OVERHEAD_SECONDS = 10   # container start/stop on top of the test timeout


def _sandboxed():
    from blitz import sandbox
    return sandbox if sandbox.active() else None


def run_pytest(code, tests):
    """Run `tests` against `code`.

    Returns (status, output) where status is "pass", "fail" or "timeout".
    Runs in a throwaway Docker container when the sandbox is active.
    """
    sb = _sandboxed()
    if sb:
        with tempfile.TemporaryDirectory(prefix="blitz-") as tmp:
            (Path(tmp) / "code_under_test.py").write_text(code)
            (Path(tmp) / "test_code.py").write_text(tests)
            rc, out = sb.run(sb.python_image(), tmp,
                             sb.COPY_IN + "python -m pytest test_code.py -q --no-header -p no:cacheprovider",
                             TEST_TIMEOUT_SECONDS + SANDBOX_OVERHEAD_SECONDS)
        if rc is None:
            return "timeout", ""
        return ("pass" if rc == 0 else "fail"), out
    with tempfile.TemporaryDirectory(prefix="blitz-") as tmp:
        folder = Path(tmp)
        (folder / "code_under_test.py").write_text(code)
        (folder / "test_code.py").write_text(tests)
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "test_code.py",
                    "-q",
                    "--no-header",
                    "-p",
                    "no:cacheprovider",
                ],
                cwd=folder,
                capture_output=True,
                text=True,
                timeout=TEST_TIMEOUT_SECONDS,
                env=safe_env(),
            )
        except subprocess.TimeoutExpired:
            return "timeout", ""
        output = (result.stdout or "") + (result.stderr or "")
        return ("pass" if result.returncode == 0 else "fail"), output


# --- evaluate an expression against a module (breaking inputs, equivalence) ---

_EVAL_SCRIPT = r'''
import json, sys
setup = json.loads(sys.argv[1]); call = json.loads(sys.argv[2])
ns = {}
try:
    exec(compile(setup, "<setup>", "exec"), ns)
    out = repr(eval(compile(call, "<call>", "eval"), ns))
except BaseException as exc:  # noqa: BLE001 - report any failure as a value
    out = "raises " + type(exc).__name__
print("BLITZ_RESULT=" + json.dumps(out[:400]))
'''


def eval_call(setup, call, cwd, python=None, env_extra=None, timeout=TEST_TIMEOUT_SECONDS):
    """Run `setup` then evaluate `call` in a subprocess; returns repr text or None."""
    try:
        result = subprocess.run(
            [python or sys.executable, "-c", _EVAL_SCRIPT, json.dumps(setup), json.dumps(call)],
            cwd=cwd, capture_output=True, text=True, timeout=timeout,
            env=safe_env(env_extra),
        )
    except subprocess.TimeoutExpired:
        return "times out"
    for line in (result.stdout or "").splitlines():
        if line.startswith("BLITZ_RESULT="):
            return json.loads(line[len("BLITZ_RESULT="):])
    return None


def _parse_eval(output):
    for line in (output or "").splitlines():
        if line.startswith("BLITZ_RESULT="):
            return json.loads(line[len("BLITZ_RESULT="):])
    return None


def eval_in_sandbox(sb, image, src_dir, setup, call, prelude="", timeout=TEST_TIMEOUT_SECONDS, env=None):
    """Evaluate `call` inside a container; src_dir is copied to /work first."""
    import shutil
    script_dir = Path(tempfile.mkdtemp(prefix="blitz-evalscript-"))
    try:
        (script_dir / "core.py").write_text(_EVAL_SCRIPT)
        (script_dir / "args.json").write_text(json.dumps([setup, call]))
        (script_dir / "run.py").write_text(
            "import json, sys\n"
            "setup, call = json.load(open('/blitz-eval/args.json'))\n"
            "sys.argv = ['eval', json.dumps(setup), json.dumps(call)]\n"
            "exec(compile(open('/blitz-eval/core.py').read(), 'core', 'exec'))\n")
        rc, out = sb.run(image, src_dir, sb.COPY_IN + prelude + "python /blitz-eval/run.py",
                         timeout + SANDBOX_OVERHEAD_SECONDS, env={"PYTHONPATH": "/work", **(env or {})},
                         extra_mounts=[(str(script_dir), "/blitz-eval")])
        return "times out" if rc is None else _parse_eval(out)
    finally:
        shutil.rmtree(script_dir, ignore_errors=True)


def eval_call_on_code(code, setup, call):
    """Evaluate against a single-module snippet (module name: code_under_test)."""
    with tempfile.TemporaryDirectory(prefix="blitz-eval-") as tmp:
        (Path(tmp) / "code_under_test.py").write_text(code)
        sb = _sandboxed()
        if sb:
            return eval_in_sandbox(sb, sb.python_image(), tmp, setup, call)
        return eval_call(setup, call, cwd=tmp)
