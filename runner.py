"""Run pytest against code + tests in a throwaway folder."""

import subprocess
import sys
import tempfile
from pathlib import Path

TEST_TIMEOUT_SECONDS = 10


def run_pytest(code, tests):
    """Run `tests` against `code`.

    Returns (status, output) where status is "pass", "fail" or "timeout".
    """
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
            )
        except subprocess.TimeoutExpired:
            return "timeout", ""
        output = (result.stdout or "") + (result.stderr or "")
        return ("pass" if result.returncode == 0 else "fail"), output
