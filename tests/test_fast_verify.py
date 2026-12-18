"""The fast verifier's harness (MicroPython in WebAssembly) is unit-tested with node:
the same PYTEST_SHIM + DRIVER that ship in site_src/fast-verify.js run on the real
vendored wasm build. No network, no API key."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_fast_verify_harness():
    assert (ROOT / "site_src" / "vendor" / "micropython" / "micropython.mjs").exists()
    assert (ROOT / "site_src" / "vendor" / "micropython" / "micropython.wasm").exists()
    out = subprocess.run(["node", "tests/js/fast_verify.test.mjs"], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr + out.stdout
    assert "fast-verify harness: ok" in out.stdout
