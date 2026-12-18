"""The live demo's allowlisted TypeScript / Rust endpoint (local server + Cloudflare Pages Function)."""

import json
import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from blitz import web

ROOT = Path(__file__).resolve().parent.parent


def _client():
    return TestClient(web.app)


def test_live_run_accepts_only_an_allowlisted_example_id(monkeypatch):
    calls = []

    def fake_run(code, tests, smart=False, language="python", **_):
        calls.append((language, smart))
        return {"score": 52, "total": 23, "caught": 12, "missed": 11, "timeouts": 0, "run_ms": 100,
                "mutants": [{"id": 0, "line": 3, "before": "a", "after": "b", "status": "missed"}]}
    monkeypatch.setattr(web, "run_mutation", fake_run)
    c = _client()
    ok = c.post("/api/live-run", json={"example": "checkout"})
    assert ok.status_code == 200 and ok.json()["language"] == "typescript"
    assert ok.json()["run"]["score"] == 52 and ok.json()["mutants"][0]["status"] == "missed"
    assert calls == [("typescript", False)]                       # the real runner, no AI
    assert c.post("/api/live-run", json={"example": "ratelimit"}).json()["language"] == "rust"
    # no code, tests, paths or commands; only allowlisted ids
    assert c.post("/api/live-run", json={"example": "checkout", "code": "evil()"}).status_code == 400
    assert c.post("/api/live-run", json={"code": "def test_x(): pass"}).status_code == 400
    assert c.post("/api/live-run", json={"example": "vote"}).status_code == 400        # Python is in-browser only
    assert c.post("/api/live-run", json={"example": "../../etc/passwd"}).status_code == 400
    assert c.post("/api/live-run", json={"example": "checkout; rm -rf /"}).status_code == 400
    assert len(calls) == 2


def test_live_run_example_ids_match_the_bundled_examples():
    from blitz.examples import get_examples
    langs = {e["id"]: e.get("language") for e in get_examples()}
    for ex_id, lang in web.LIVE_RUN_ALLOWLIST.items():
        assert langs.get(ex_id) == lang, (ex_id, lang)


def test_pages_function_rejects_non_allowlisted_and_reports_the_host_blocker(tmp_path):
    if not shutil.which("node"):
        import pytest
        pytest.skip("node not installed")
    script = tmp_path / "check.mjs"
    fn = (ROOT / "functions" / "api" / "live-run.js").resolve().as_uri()
    script.write_text(f"""
import assert from "node:assert/strict";
import {{ onRequestPost, onRequestGet, ALLOWLIST }} from "{fn}";
const req = (body) => new Request("https://x/api/live-run", {{ method: "POST", headers: {{ "Content-Type": "application/json" }},
  body: JSON.stringify(body) }});
assert.deepEqual(Object.keys(ALLOWLIST).sort(), ["checkout", "ratelimit"]);
let r = await onRequestPost({{ request: req({{ example: "checkout", code: "x" }}) }});
assert.equal(r.status, 400);
r = await onRequestPost({{ request: req({{ example: "vote" }}) }});
assert.equal(r.status, 400);
r = await onRequestPost({{ request: req({{ example: "checkout" }}) }});
assert.equal(r.status, 503);
const d = await r.json();
assert.equal(d.blocker, true); assert.equal(d.language, "typescript"); assert.match(d.error, /cannot run TypeScript/);
r = await onRequestPost({{ request: req({{ example: "ratelimit" }}) }});
assert.equal((await r.json()).language, "rust");
const g = await (await onRequestGet()).json();
assert.deepEqual(g.examples.sort(), ["checkout", "ratelimit"]);
console.log("live-run function: ok");
""")
    out = subprocess.run(["node", str(script)], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr + out.stdout
    assert "live-run function: ok" in out.stdout
