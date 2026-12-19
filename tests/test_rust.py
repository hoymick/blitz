"""Rust support: tree-sitter mutants, snippet runner, project mode, swarm verification (AI stubbed)."""

import shutil
import textwrap

import pytest

from blitz import fixer, rust_lang
from blitz.examples import get_examples

pytestmark = pytest.mark.skipif(not rust_lang.available(), reason="cargo/rustc not installed")

RATE = '''pub struct TokenBucket {
    capacity: u32,
    tokens: u32,
    refill_per_sec: u32,
    last_refill: u64,
}

impl TokenBucket {
    pub fn new(capacity: u32, refill_per_sec: u32) -> Self {
        Self { capacity, tokens: capacity, refill_per_sec, last_refill: 0 }
    }

    pub fn refill(&mut self, now: u64) {
        let elapsed = now.saturating_sub(self.last_refill);
        let added = elapsed * self.refill_per_sec as u64;
        self.tokens = (self.tokens as u64 + added).min(self.capacity as u64) as u32;
        self.last_refill = now;
    }

    pub fn allow(&mut self, now: u64) -> bool {
        self.refill(now);
        if self.tokens == 0 {
            return false;
        }
        self.tokens -= 1;
        true
    }
}
'''

WEAK = '''#[test]
fn allows_up_to_capacity() {
    let mut b = TokenBucket::new(3, 1);
    assert!(b.allow(0));
    assert!(b.allow(0));
    assert!(b.allow(0));
}
'''


def test_engine_operators_and_skips():
    code = RATE + '''
#[cfg(test)]
mod tests {
    #[test]
    fn t() { assert!(true == false); }
}
'''
    ms = rust_lang.generate_mutants(code)
    changes = {m["after"].strip() for m in ms}
    pairs = {(m["before"].strip(), m["after"].strip()) for m in ms}
    assert ("self.tokens -= 1;", "self.tokens += 1;") in pairs                    # -= -> +=
    assert ("self.tokens -= 1;", "self.tokens -= 2;") in pairs                    # integer -1
    assert any(".max(self.capacity" in c for c in changes)                            # min -> max
    assert any("self.tokens as u64 - added" in c for c in changes)                    # + -> -
    assert any("if self.tokens != 0 {" in c for c in changes)                         # == -> !=
    test_line = code[:code.index("#[cfg(test)]")].count("\n") + 1
    assert max(m["line"] for m in ms) < test_line          # nothing inside #[cfg(test)] is mutated
    assert all(set(m) == {"id", "line", "before", "after", "code"} for m in ms)
    for m in ms:
        assert not rust_lang.parse(m["code"]).root_node.has_error
    assert rust_lang.normalize(RATE) == rust_lang.normalize(RATE + "\n// a comment\n")
    assert rust_lang.function_names(RATE) == {"new", "refill", "allow"}


def test_ok_err_swap_checked_and_macros_are_skipped():
    code = '''pub fn check(x: i64) -> Result<i64, &'static str> {
    if x < 0 {
        return Err("negative");
    }
    let y = x.checked_add(1);
    println!("value {}", x + 1);
    if let Some(v) = y { Ok(v) } else { Err("overflow") }
}
'''
    ms = rust_lang.generate_mutants(code)
    afters = [m["after"] for m in ms]
    assert any('return Ok("negative")' in a for a in afters)                 # Err -> Ok
    assert any("Some((x) + (1))" in a for a in afters)                        # checked_add -> plain op
    assert any("Err(v)" in a for a in afters)                                 # Ok -> Err
    assert not any("value {}\", x - 1" in a for a in afters)                  # macro token tree skipped
    assert any('if x <= 0' in a for a in afters) and any('if x < 1' in a for a in afters)
    assert any(a.strip().startswith("{} // check removed: if x < 0 {") for a in afters)   # `return Err(..)` guard removed


def test_guard_removal_covers_every_early_exit():
    """`if` / `if let` without `else` whose block ends in return / break / continue is removed
    (the check never fires); a block that does real work is not."""
    code = '''pub fn scan(xs: &[i64]) -> Option<i64> {
    let mut total = 0;
    for &x in xs {
        if x == 0 {
            continue;
        }
        if let Some(9) = Some(x) {
            break;
        }
        if x < 0 {
            return Some(total);
        }
        if x > 100 {
            total += 100;
        }
        total += x;
    }
    Some(total)
}
'''
    ms = rust_lang.generate_mutants(code)
    removed = [m["after"].strip() for m in ms if "check removed" in m["after"]]
    assert any("if x == 0 {" in a for a in removed)            # continue
    assert any("if let Some(9) = Some(x) {" in a for a in removed)   # if let ... break
    assert any("if x < 0 {" in a for a in removed)             # return Some(..)
    assert not any("if x > 100 {" in a for a in removed)       # does work, no early exit: kept
    for m in ms:                                               # every removal still parses
        if "check removed" in m["after"]:
            assert not rust_lang.parse(m["code"]).root_node.has_error


def test_runner_judges_and_drops_compile_errors():
    assert rust_lang.run_snippet_tests(RATE, WEAK)[0] == "pass"
    ms = rust_lang.generate_mutants(RATE)
    statuses = {m["after"].strip(): rust_lang.run_snippet_tests(m["code"], WEAK)[0] for m in ms}
    assert statuses["return true;"] == "pass"          # missed by the weak tests
    assert statuses["self.tokens += 1;"] == "pass"
    # a mutant that can't compile (Err swap in a fn returning Result<_, &str> is fine; use a type break)
    bad = RATE.replace("let elapsed = now.saturating_sub(self.last_refill);",
                       "let elapsed: String = now.saturating_sub(self.last_refill);")
    assert rust_lang.run_snippet_tests(bad, WEAK)[0] == "compile_error"


def test_eval_and_breaking_candidates():
    assert rust_lang.eval_snippet(RATE, WEAK, "TokenBucket::new(2, 1).allow(0)") == "true"
    test = '''#[test]
fn blitz_5_empty() {
    let mut b = TokenBucket::new(1, 0);
    assert!(b.allow(0));
    assert!(!b.allow(0));
}
'''
    calls = rust_lang.extract_calls(test, {"allow", "new", "refill"})
    assert calls[0][1] == "b.allow(0)" and calls[1][1] == "b.allow(0)" and "let mut b" in calls[1][0]
    ms = rust_lang.generate_mutants(RATE)
    deny = next(m for m in ms if m["after"].strip() == "return true;")
    target = rust_lang.RustSnippetTarget(RATE, WEAK)
    # the first call returns true on both; the second one distinguishes original from mutant
    assert target.compare(calls[0][0], calls[0][1], deny) == ("true", "true")
    assert target.compare(calls[1][0], calls[1][1], deny) == ("false", "true")


def test_fix_flow_on_rust_snippet(monkeypatch):
    ms = rust_lang.generate_mutants(RATE)
    target_m = next(m for m in ms if m["after"].strip() == "return true;")

    def fake_chat(prompt, step, temperature=None, model=None, group=None):
        assert "Rust" in prompt and "blitz_" in prompt
        mid = target_m["id"]
        return (f'REASON: nobody checks that an empty bucket refuses.\n```rust\n#[test]\n'
                f'fn blitz_{mid}_empty_bucket_denies() {{\n    let mut b = TokenBucket::new(1, 0);\n'
                f'    assert!(b.allow(0));\n    assert!(!b.allow(0));\n}}\n```\n',
                {"step": step, "model": "stub", "ms": 1, "tokens": {}})

    monkeypatch.setattr(fixer.ai, "chat", fake_chat)
    summary = fixer.stream_fix(RATE, WEAK, [{"id": target_m["id"]}], None, all_mutants=ms, swarm=1,
                               equivalence=False, language="rust")
    [res] = summary["results"]
    assert res["verified"]
    assert res["breaking"] == {"call": "b.allow(0)", "original": "false", "mutant": "true"}
    assert summary["score_after"] > summary["score_before"]
    assert "fn blitz_" in summary["new_tests_text"] and "empty_bucket_denies" in summary["new_tests_text"]


def test_web_run_and_detect():
    from blitz.web import _syntax_error, resolve_language, run_mutation
    ex = next(e for e in get_examples() if e["id"] == "ratelimit")
    assert resolve_language(ex["code"], ex["tests"]) == "rust"
    assert _syntax_error(ex["code"], ex["tests"], "rust") is None
    assert "not valid Rust" in _syntax_error("fn broken( {", ex["tests"], "rust")["error"]
    r = run_mutation(ex["code"], ex["tests"], language="rust")
    assert r["language"] == "rust" and r["total"] >= 8 and 0 < r["score"] < 100 and "uncompiled" in r
    assert any(m.get("status") == "missed" for m in r["mutants"])


@pytest.fixture()
def rsproj(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "Cargo.toml").write_text('[package]\nname = "ratelimit"\nversion = "0.1.0"\nedition = "2021"\n')
    (tmp_path / "src" / "lib.rs").write_text(RATE + "\n#[cfg(test)]\nmod tests {\n    use super::*;\n"
                                             "    #[test]\n    fn weak() {\n        let mut b = TokenBucket::new(3, 1);\n"
                                             "        assert!(b.allow(0));\n    }\n}\n")
    return tmp_path


def test_project_mode_detect_run_and_fix(rsproj, monkeypatch):
    from blitz.project import fix_project, open_project
    from blitz.rust_project import RustProject
    p = open_project(rsproj)
    assert isinstance(p, RustProject) and p.crate_for("src/lib.rs") == "ratelimit"
    try:
        p.setup()
        p.plan()
        p.file_baselines()
        summary = p.run()
        assert summary["total"] >= 8 and summary["caught"] >= 1 and summary["uncompiled"] >= 0
        boundary = next(m for m in p.judged if m["status"] == "missed" and m["after"].strip() == "return true;")

        def fake_chat(prompt, step, temperature=None, model=None, group=None):
            assert "mod blitz_candidate" in prompt or "use super::*" in prompt
            return (f'REASON: empty bucket never tested.\n```rust\n#[test]\n'
                    f'fn blitz_{boundary["id"]}_empty() {{\n    let mut b = TokenBucket::new(1, 0);\n'
                    f'    assert!(b.allow(0));\n    assert!(!b.allow(0));\n}}\n```\n',
                    {"step": step, "model": "stub", "ms": 1, "tokens": {}})

        monkeypatch.setattr(fixer.ai, "chat", fake_chat)
        fx = fix_project(p, swarm=1, mutant_ids={boundary["id"]})
        [res] = fx["results"]
        assert res["verified"] and res["breaking"]["call"] == "b.allow(0)"
        assert fx["score_after"] > fx["score_before"]
        written = p.write_tests(fx["results"])
        assert written == ["src/lib.rs"] and "mod blitz_tests {" in (rsproj / "src" / "lib.rs").read_text()
    finally:
        p.cleanup()


def test_cargo_run_with_no_matching_test_is_zero_tests_not_pass(rsproj):
    from blitz.project import open_project
    p = open_project(rsproj)
    try:
        p.setup()
        with p.ws.acquire() as w:
            status, out, passed = p.pytest(w, ["ratelimit"], 60, extra_args=["no_such_test_name_xyz"])
        assert status == "zero_tests" and passed in (0, None)
    finally:
        p.cleanup()


def test_fast_plan_spends_no_call_on_smart_mutants_and_keeps_the_nearest(rsproj, monkeypatch):
    """Small call budget (fast mode): no smart-mutant generation, at most 6 mutants per file, all
    on the changed lines, nearest first."""
    import subprocess

    from blitz import ai
    from blitz.rust_project import RustProject
    subprocess.run(["git", "init", "-q"], cwd=rsproj, check=True)
    subprocess.run(["git", "add", "-A"], cwd=rsproj, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "base"], cwd=rsproj, check=True)
    lib = rsproj / "src" / "lib.rs"
    text = lib.read_text()
    changed = [i + 1 for i, l in enumerate(text.splitlines()) if ">=" in l or "<" in l or "+" in l][:3]
    assert changed
    lines = text.splitlines()
    for n in changed:
        lines[n - 1] += "  // changed"
    lib.write_text("\n".join(lines) + "\n")
    calls = []
    monkeypatch.setattr(ai, "is_enabled", lambda: True)
    monkeypatch.setattr(ai, "chat", lambda *a, **k: calls.append(1) or ("", {}))
    p = RustProject(rsproj, diff_ref="HEAD")
    p.plan(smart=True, fast=True)
    assert calls == []                                   # no smart-mutant call in fast mode
    assert 0 < len(p.mutants) <= 6
    assert all(m["line"] in changed for m in p.mutants)
