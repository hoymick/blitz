"""The live demo's fast path: precomputed bundled-example results, service worker + landing
prefetch, and the proof-card / candidate hooks. Source + built-site checks; no browser, no network."""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_live_data_matches_the_recorded_rule_based_results():
    live = ROOT / "site" / "live-data" / "vote.json"
    rep = ROOT / "site" / "replays" / "vote.json"
    if not live.exists() or not rep.exists():
        pytest.skip("site not built")
    d = json.loads(live.read_text())
    r = json.loads(rep.read_text())
    recorded = {}
    for e in r["run"]:
        ev = e["event"]
        if ev["type"] == "mutant" and not ev["mutant"].get("smart"):
            recorded[ev["mutant"]["id"]] = ev["mutant"]["status"]
    assert d["mutants"] and d["total"] == len(d["mutants"])
    for m in d["mutants"]:
        assert m["status"] in ("caught", "missed", "timeout")
        assert m["code"] and m["before"] and m["after"]
        if m["id"] in recorded:
            assert m["status"] == recorded[m["id"]], f"mutant {m['id']} differs from the recorded run"
    assert d["score"] == round(d["caught"] / d["total"] * 100)
    # the demo's target example: 8 rule-based mutants, 4 missed (the ones the swarm writes tests for)
    if d["example"] == "vote":
        assert d["total"] == 8 and d["missed"] == 4


def test_mutant_cap_matches_between_build_and_browser():
    js = (ROOT_JS := ROOT / "site_src" / "live.js").read_text()
    py = (ROOT / "scripts" / "build_live_data.py").read_text()
    cap_js = int(re.search(r"const MAX_MUTANTS = (\d+);", js).group(1))
    cap_py = int(re.search(r"^MAX_MUTANTS = (\d+)", py, re.M).group(1))
    assert cap_js == cap_py == 40


def test_live_page_starts_the_swarm_without_waiting_for_python():
    js = (ROOT / "site_src" / "live.js").read_text()
    assert "bundledPrecomputed" in js and "precomputedRun" in js
    assert 'live-data/${encodeURIComponent(id)}.json' in js
    # demo mode does not ask local Python for the prompt (the server looks it up by example + mutant id)
    assert "const lp = useDemo ?" in js
    # candidates are shown before verification; verification returns both pytest outputs for the proof card
    assert 'emit({ type: "candidate"' in js
    assert 'emit({ type: "proof"' in js
    assert 'emit({ type: "score"' in js
    assert 'py("verify_detail"' in js
    assert "waiting for Python download" in js and "fast verifier (MicroPython) at work" in js
    assert "autoStart();" in js


def test_proof_card_and_candidate_are_in_the_app():
    html = (ROOT / "blitz" / "static" / "app.html").read_text()
    assert 'id="proof-card"' in html
    for needle in ("①", "②", "③", "Your tests missed this bug", "Blitz wrote this test", "Watch it catch the bug"):
        assert needle in html
    assert 'ev.type === "proof"' in html and 'ev.type === "candidate"' in html and 'ev.type === "score"' in html


def test_fast_verifier_wiring():
    js = (ROOT / "site_src" / "live.js").read_text()
    w = (ROOT / "site_src" / "fast-verify.js").read_text()
    html = (ROOT / "blitz" / "static" / "app.html").read_text()
    assert 'new Worker("fast-verify.js"' in js
    assert 'fastVerify(run.code, run.tests' in js            # verifies before Pyodide is ready
    assert 'res.runtime = "micropython"' in js and 'res.runtime = "pyodide"' in js
    assert "Re-verifying" in js                               # re-verification with the full engine
    assert 'import { loadMicroPython }' in w and "PYTEST_SHIM" in w and "BLITZ_RESULT" in w
    assert "MicroPython (fast verifier" in html and "Pyodide + pytest (full engine)" in html
    if (ROOT / "site" / "fast-verify.js").exists():
        assert (ROOT / "site" / "micropython" / "micropython.wasm").exists()
        assert 'fast-verify.js' in (ROOT / "site" / "live.js").read_text()


def test_service_worker_and_landing_prefetch():
    sw = (ROOT / "site_src" / "sw.js").read_text()
    pf = (ROOT / "site_src" / "prefetch.js").read_text()
    assert "cdn.jsdelivr.net" in sw and "caches.open" in sw and "clients.claim" in sw
    # the prefetch runs inside the worker (survives navigation), single-flight, with the real file names
    assert 'addEventListener("message"' in sw and "pyodide-lock.json" in sw and "warming" in sw
    assert "pyodide.asm.mjs" in sw and "pyodide.asm.js" not in sw.replace("pyodide.asm.mjs", "")
    assert 'dataset.page !== "landing"' in pf and 'type: "prefetch"' in pf
    if (ROOT / "site" / "index.html").exists():
        assert 'src="prefetch.js"' in (ROOT / "site" / "index.html").read_text()
        assert 'src="prefetch.js"' in (ROOT / "site" / "live.html").read_text()
        assert (ROOT / "site" / "sw.js").exists()


def test_verify_detail_returns_both_pytest_outputs(tmp_path):
    import sys
    sys.path.insert(0, str(ROOT / "site_src" / "py"))
    import blitz_live
    blitz_live.WORK = str(tmp_path)   # /work is Pyodide's virtual FS
    ok, fb, detail = blitz_live.verify_detail(
        "def f(x):\n    return x + 1\n",
        "from code_under_test import f\n\ndef test_ok():\n    assert f(1) == 2\n",
        "from code_under_test import f\n\ndef test_blitz_0():\n    assert f(2) == 3\n",
        "def f(x):\n    return x + 2\n",
    )
    assert ok and fb == ""
    assert detail["fixed"]["status"] == "pass" and detail["buggy"]["status"] == "fail"
    assert "AssertionError" in detail["buggy"]["output"]


def test_nexus_stats_bar():
    html = (ROOT / "blitz" / "static" / "app.html").read_text()
    js = (ROOT / "site_src" / "live.js").read_text()
    fixer = (ROOT / "blitz" / "fixer.py").read_text()
    assert 'id="nexus-bar"' in html and "function renderNexusBar" in html
    for label in ("tokens", "time to 1st token, median", "decode speed, median", "est. cost",
                  "swarm wall-clock vs summed", "verify time", "served model(s)", "recorded run"):
        assert label in html, label
    assert "together vs" in html and "one-by-one" in html
    assert '"verify_time"' in html and '"verify_time"' in js and '"verify_time"' in fixer
    # ttft + decode rate come from streamed calls (browser key, demo edge function, local app)
    assert "stream_options: { include_usage: true }" in js and "ttft_ms" in js
    fn = (ROOT / "functions" / "api" / "demo-ai.js").read_text()
    assert "stream: true" in fn and "ttft_ms" in fn


def test_judge_fixes_wiring():
    js = (ROOT / "site_src" / "live.js").read_text()
    fv = (ROOT / "site_src" / "fast-verify.js").read_text()
    fn = (ROOT / "functions" / "api" / "demo-ai.js").read_text()
    html = (ROOT / "blitz" / "static" / "app.html").read_text()
    # live mutation judging with the fast verifier, precomputed only as a labelled fallback
    assert "liveJudge(ex, pre, gen);" in js and 'fastCall("run", [m.code, ex.tests]' in js
    assert 'fn === "run"' in fv
    assert "window.BlitzLiveJudge" in html and "judged live in your browser by the fast verifier" in html
    assert "precomputed result (deterministic, same engine)" in html and "${rtPre} shown" in html
    # duplicates removed in the live flow too
    assert 'py("duplicates"' in js and "duplicates_removed" in js and "same test as #" in html
    # the demo swarm asks for the Ultra-fast router first
    assert "deepseek-v4p1-flash-1214-ultrafast" in fn and "fallback_note" in fn


def test_realbug_bundle_and_page():
    import json
    d = json.loads((ROOT / "blitz" / "static" / "realbug.json").read_text())
    assert d["id"] == "boltons-76e92098de" and "Python-10" in d["set"]
    assert d["buggy"] in d["buggy_url"] and d["fixed"] in d["fixed_url"]
    assert set(d["files"]) == {"buggy", "fixed"}
    for v in ("buggy", "fixed"):
        assert 'class Table' in d["files"][v]["boltons/tableutils.py"] and 'Copyright (c) 2013, Mahmoud Hashemi' in d["files"][v]["boltons/tableutils.py"]
    assert "test_blitz_0_extend_no_headers_expands_width" in d["blitz_test"]["code"]
    # the selection rule: every baseline missed in both runs, Blitz caught in both
    rec = d["recorded"]
    assert rec["after"]["Blitz"] and rec["before"]["Blitz"]
    assert not any(v for k, v in rec["after"].items() if k != "Blitz")
    assert not any(v for k, v in rec["before"].items() if k != "Blitz")
    assert "Plain AI, 6 calls" in rec["after"] and "Plain AI, same tokens as Blitz" in rec["after"]
    js = (ROOT / "site_src" / "realbug.js").read_text()
    for needle in ("Download test", "Confirmed by pytest", "No verified finding — nothing to fix",
                   "fast check", "full pytest", "The verdict follows pytest", "how it was chosen"):
        assert needle.lower() in js.lower(), needle
    live = (ROOT / "site_src" / "live.js").read_text()
    assert '/^realbug/.test(' in live and "live.runFast" in live and "live.runPytest" in live
    b = (ROOT / "scripts" / "build_site.py").read_text()
    assert "realbug.js" in b and "realbug.json" in b


def test_proof_card_both_verdicts_and_consistent_score():
    html = (ROOT / "blitz" / "static" / "app.html").read_text()
    js = (ROOT / "site_src" / "live.js").read_text()
    fixer = (ROOT / "blitz" / "fixer.py").read_text()
    # proof card: both verdicts, pytest decides if they differ
    assert "fast check ${mk(P.fast)} · full pytest ${mk(P.pytest)}" in html
    assert "the verdict follows pytest" in html and 'emit({ type: "proof", ok: false' in js
    # score: one rounding rule (Python's round), provisional scores labelled, final from the re-score
    assert "const pyRound = " in js and "const pct = (a, b) => (b ? pyRound(" in js
    assert "provisional: true" in js and "so far</span>" in html
    assert "unique_tests" in js and "unique_tests" in fixer and "unique_test_bugs" in js
    assert "unique tests verified" in html and "more planted bug(s) caught" in html
    # AI replies labelled live or recorded
    assert "AI reply (recorded)" in html and "AI reply (live)" in html


def test_rerun_is_safe():
    """A second Run Blitz click supersedes the previous run (no stall at "AI test writing starts
    now"): the app ignores the old fix stream, live.js stops that swarm, and every bundled run
    chains its own AI test writing."""
    html = (ROOT / "blitz" / "static" / "app.html").read_text()
    js = (ROOT / "site_src" / "live.js").read_text()
    assert "runSeq++" in html and "window.BlitzCancel()" in html
    assert "const onFix = (ev) => { if (current()) onFixEvent(ev); };" in html
    assert "window.BlitzCancel = () =>" in js and "const alive = () => gen === live.gen;" in js
    assert "await Promise.race([swarmDone, cancelled()]);" in js
    assert "chainFix(gen)" in js and "if (gen !== live.gen) return;" in js
    # the progress line promises AI test writing only when it will actually start
    assert "AI test writing needs the demo AI or your own key" in js
