"""The Real bug pages (live.html?example=realbug and ?example=realbug-ts): the shipped in-browser
checks, run with node on the bundled real files. No API key, no AI.

- Python (boltons): the MicroPython harness, Blitz's saved test fails by assertion on the buggy
  commit and passes on the fixed one.
- TypeScript (ufo): the TypeScript-compiler + Vitest-shim harness with the same pinned compiler
  the browser loads (downloaded once; the node test prints SKIP if offline)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
node = pytest.mark.skipif(not shutil.which("node"), reason="node not installed")


@node
def test_realbug_python_fast_check():
    out = subprocess.run(["node", "tests/js/realbug.test.mjs"], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr + out.stdout
    assert "buggy fails by assertion, fixed passes" in out.stdout


@node
def test_realbug_typescript_check():
    out = subprocess.run(["node", "tests/js/ts_verify.test.mjs"], cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr + out.stdout
    if out.stdout.startswith("SKIP"):
        pytest.skip(out.stdout.strip())
    assert "fail by assertion on buggy, pass on fixed" in out.stdout


def test_realbug_ts_bundle_and_page():
    d = json.loads((ROOT / "blitz" / "static" / "realbug-ts.json").read_text())
    assert d["id"] == "ts-ufo-4d024df" and d["language"] == "typescript"
    assert d["buggy"] in d["buggy_url"] and d["fixed"] in d["fixed_url"]
    assert "src/query.ts" in d["files"]["buggy"] and "src/query.ts" in d["files"]["fixed"]
    assert d["files"]["buggy"]["src/query.ts"] != d["files"]["fixed"]["src/query.ts"]
    assert len(d["blitz_tests"]) >= 1 and all('from "vitest"' in t["code"] for t in d["blitz_tests"])
    rec = d["recorded"]
    assert rec["before"]["Blitz"] and rec["after"]["Blitz"]
    assert not any(v for k, v in rec["before"].items() if k != "Blitz")
    assert not any(v for k, v in rec["after"].items() if k != "Blitz")
    assert "Plain AI, same tokens as Blitz" not in rec["after"]          # not run: shown as "not run"
    assert "not run" in rec["notes"]["Plain AI, same tokens as Blitz"]
    js = (ROOT / "site_src" / "realbug-ts.js").read_text()
    for needle in ("token-matched arm was not run for this case", "Download test", "No verified finding — nothing to fix",
                   "FAILED (assertion)", "it is not real Vitest", "how it was chosen"):
        assert needle in js, needle
    w = (ROOT / "site_src" / "ts-verify.js").read_text()
    assert "typescript@5.9.3/lib/typescript.js" in w and "ts_verify_harness.js" in w
    b = (ROOT / "scripts" / "build_site.py").read_text()
    assert "realbug-ts.js" in b and "realbug-ts.json" in b and "example=realbug-ts" in b
    live = (ROOT / "site_src" / "live.js").read_text()
    assert "/^realbug/.test(" in live and '"realbug-ts"' in live   # no AI auto-start, no Python download


def test_ts_worker_has_its_own_csp():
    """The production CSP forbids eval on every page; the TypeScript worker (which evaluates the
    transpiled bundled files) needs its own policy, or the page shows errors instead of verdicts."""
    h = (ROOT / "site_src" / "_headers").read_text()
    block = h[h.index("/ts-verify.js"):]
    assert "! Content-Security-Policy" in block and "'unsafe-eval'" in block
    main = [l for l in h[:h.index("/ts-verify.js")].splitlines() if "Content-Security-Policy:" in l]
    assert main and all("'unsafe-eval'" not in l for l in main)      # pages keep the strict policy


def test_realbug_rs_is_recorded_and_labelled():
    d = json.loads((ROOT / "blitz" / "static" / "realbug-rs.json").read_text())
    assert d["id"] == "rs-semver-d92a4d8"
    b, f = d["recorded_runs"]["buggy"], d["recorded_runs"]["fixed"]
    assert b["status"] == "fail" and b["kind"] == "assertion" and "test result: FAILED" in b["output"]
    assert f["status"] == "pass" and "test result: ok. 1 passed" in f["output"]
    assert d["recorded"]["after"]["Blitz"] and not d["recorded"]["after"]["Plain AI, 6 calls"]
    js = (ROOT / "site_src" / "realbug-rs.js").read_text()
    assert "Recorded run — cargo can't run in the browser" in js and "Download test" in js
    assert "No verified finding — nothing to fix." in js and "plain AI with 6 calls caught this bug" in js


def test_typescript_and_rust_tabs_need_no_server():
    js = (ROOT / "site_src" / "live.js").read_text()
    assert "/api/live-run" not in js                     # no Blitz server behind the live page
    assert 'tsCall("run"' in js and "rustRecorded(" in js
    assert "Recorded run — cargo can't run in the browser" in js
    ld = (ROOT / "scripts" / "build_live_data.py").read_text()
    assert "build_typescript_example" in ld and "real Vitest" in ld


def test_agent_pr_demo():
    from blitz.examples import get_examples
    ex = next(e for e in get_examples() if e["id"] == "agent-pr")
    assert "All tests pass ✅ ready to merge" in ex["agent"]["message"] and "synthetic" in ex["agent"]["note"]
    js = (ROOT / "site_src" / "agentpr.js").read_text()
    assert "hole" in js and "proven test" in js and "blitz-fix-done" in js and "blitz-run-done" in js
    land = (ROOT / "blitz" / "static" / "landing.html").read_text()
    assert "Your coding agent says all tests pass." in land and "MCP tool" in land and "Claude Code hook" in land and "PR bot" in land
    assert (ROOT / "site" / "replays" / "agent-pr.json").exists()   # recorded fallback for a busy demo AI
