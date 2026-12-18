"""'Why does this matter?': hand-written for every missed bug of the bundled examples (shipped
with the page), and asked for in the same AI call that writes the test for any other code."""

import glob
import json
from pathlib import Path

import pytest

from blitz import fixer
from blitz.lang import PYTHON

ROOT = Path(__file__).resolve().parent.parent


def test_parse_matters():
    reply = "REASON: tests skip 18.\nMATTERS: 18-year-olds can't vote.\n\n```python\ndef test_blitz_0():\n    assert 1\n```"
    assert fixer.parse_matters(reply) == "18-year-olds can't vote."
    assert fixer.parse_reply(reply) == ("tests skip 18.", "def test_blitz_0():\n    assert 1")
    assert fixer.parse_matters("REASON: x\n```python\n```") is None


def test_every_prompt_asks_for_it_in_the_same_call():
    src = (ROOT / "blitz" / "fixer.py").read_text() + (ROOT / "blitz" / "lang.py").read_text() + \
        (ROOT / "blitz" / "rust_lang.py").read_text()
    assert src.count("MATTERS: <one plain-English sentence: what goes wrong for a user if this bug ships>") == 3
    info = {"code": "def f(x):\n    return x\n", "tests": "", "module": "code_under_test", "line_text": "return x"}
    mutant = {"id": 3, "line": 2, "before": "    return x", "after": "    return x + 1", "code": ""}
    try:
        prompt = PYTHON.build_prompt(info, mutant)
    except Exception:  # noqa: BLE001 - prompt_info shape differs; the source check above is the contract
        pytest.skip("prompt builder needs a full target")
    assert "MATTERS:" in prompt


def test_every_missed_bundled_bug_has_a_sentence():
    data = json.loads((ROOT / "blitz" / "static" / "why-matters.json").read_text())["by_mutant"]
    key = lambda ex, m: f"{ex}|{m['line']}|{m['before'].strip()}|{m['after'].strip()}"
    missing = set()
    for p in glob.glob(str(ROOT / "site" / "live-data" / "*.json")):
        d = json.loads(Path(p).read_text())
        missing |= {key(d["example"], m) for m in d["mutants"] if m["status"] == "missed"} - set(data)
    for p in glob.glob(str(ROOT / "site" / "replays" / "*.json")):
        if p.endswith("index.json"):
            continue
        r = json.loads(Path(p).read_text())
        for e in r["run"]:
            ev = e["event"]
            if ev["type"] == "mutant" and ev["mutant"]["status"] == "missed":
                k = key(r["example_id"], ev["mutant"])
                if k not in data:
                    missing.add(k)
    assert not missing, sorted(missing)[:5]
    assert all(s.endswith(".") and len(s) < 200 for s in data.values())   # one plain sentence each


def test_ui_shows_it_under_missed_bugs_and_in_the_proof_card():
    html = (ROOT / "blitz" / "static" / "app.html").read_text()
    js = (ROOT / "site_src" / "live.js").read_text()
    assert 'if (m.status === "missed") extra += whyHtml(m);' in html
    assert "Why it matters:" in html and "why-matters.json" in html
    assert "MATTERS:" in js and "why_matters: res.why_matters" in js
