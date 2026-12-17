"""The Cloudflare demo-AI function (JS) is unit-tested with node: allow-list, caps, kill switch."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_demo_ai_function():
    if not (ROOT / "functions" / "api" / "_demo_data.json").exists():
        subprocess.run(["python", str(ROOT / "scripts" / "build_site.py")], check=False, cwd=ROOT)
    out = subprocess.run(["node", "tests/js/demo_ai.test.mjs"], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr + out.stdout
    assert "demo-ai function: ok" in out.stdout
