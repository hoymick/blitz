"""The Rust fixes from the miss diagnosis (docs/rust.md): no cargo or AI needed."""

from blitz import fixer, rust_lang
from blitz.rust_project import _compiler_errors, _passed


def test_passed_count_sums_every_test_binary():
    # the library has no unit tests of its own (first line "0 passed"), the tests are in tests/
    out = ("running 0 tests\ntest result: ok. 0 passed; 0 failed; 0 ignored\n\n"
           "running 12 tests\ntest result: ok. 12 passed; 0 failed; 0 ignored\n\n"
           "running 3 tests\ntest result: ok. 3 passed; 0 failed; 0 ignored\n")
    assert _passed(out) == 15
    assert _passed("test result: ok. 0 passed; 0 failed") == 0
    assert _passed("") is None


def test_compiler_errors_keep_errors_drop_warnings():
    out = ("warning: unused variable `x`\n --> src/a.rs:1:1\n\n"
           "error[E0308]: mismatched types\n --> src/a.rs:3:17\n  |\n3 | let x: u8 = \"no\";\n\n"
           "warning: 1 warning emitted\n")
    text = _compiler_errors(out)
    assert "error[E0308]: mismatched types" in text and "unused variable" not in text


def test_public_api_lists_pub_items_and_trait_impls():
    code = '''use core::str::FromStr;
pub struct Version { pub major: u64 }
struct Private;
impl Version {
    pub fn new(major: u64) -> Self { Version { major } }
    fn hidden(&self) {}
}
impl FromStr for Version {
    type Err = ();
    fn from_str(text: &str) -> Result<Self, Self::Err> { Err(()) }
}
#[cfg(test)]
mod tests { #[test] fn t() { assert!(true); } }
'''
    api = rust_lang.public_api(code)
    assert "pub struct Version" in api
    assert "impl Version { pub fn new(major: u64) -> Self }" in api
    assert "impl FromStr for Version { fn from_str(text: &str) -> Result<Self, Self::Err> }" in api
    assert "Private" not in api and "hidden" not in api and "fn t()" not in api
    tests = rust_lang.test_functions(code)
    assert [n for n, _ in tests] == ["t"]


def test_rust_prompt_carries_api_and_example():
    info = {"source": "pub fn f() -> u8 { 1 }", "tests": "// none", "import_hint": "calls it directly",
            "api": "pub fn f() -> u8", "example": "#[test]\nfn ex() { assert_eq!(f(), 1); }"}
    p = rust_lang.RUST.build_prompt(info, {"id": 3, "line": 1, "before": "1", "after": "2"})
    assert "The public API of this file" in p and "pub fn f() -> u8" in p
    assert "One existing test from this crate" in p and "fn ex()" in p
    # the snippet target has neither: the prompt is unchanged apart from the empty context
    p2 = rust_lang.RUST.build_prompt({k: info[k] for k in ("source", "tests", "import_hint")},
                                     {"id": 3, "line": 1, "before": "1", "after": "2"})
    assert "public API" not in p2 and "existing test from this crate" not in p2


class _Target:
    """A fake fix target: every candidate first fails to compile, then passes."""
    lang = rust_lang.RUST
    kind = "project"

    def __init__(self, compile_errors=1):
        self.left = compile_errors
        self.verified = []

    def prompt_info(self, m):
        return {"source": "pub fn f() -> u8 { 1 }", "tests": "", "import_hint": "x", "module": "m"}

    def verify(self, code, m):
        if self.left:
            self.left -= 1
            return False, "The new test does not compile on the ORIGINAL code. Compiler output:\nerror[E0425]"
        self.verified.append(m["id"])
        return True, ""


def _chat_factory(log):
    def chat(prompt, step, temperature=None, model=None):
        log.append(prompt)
        mid = int(step.split("#")[1].split()[0])
        return (f"REASON: r\nMATTERS: m\n\n```rust\n#[test]\nfn blitz_{mid}_x() {{\n    assert_eq!(f(), 1);\n}}\n```",
                {"model": "fake", "note": None, "ms": 5})
    return chat


def test_one_retry_with_the_compiler_error():
    log = []
    t = _Target(compile_errors=1)
    cand = fixer.run_lane(t, {"id": 7, "line": 1, "before": "1", "after": "2"}, 0, 3, _chat_factory(log))
    assert cand["verified"] and cand["calls"] == 2 and cand["compile_retried"]
    assert "error[E0425]" in log[1]                     # the retry carried the compiler's errors
    t2 = _Target(compile_errors=2)                      # only ONE retry
    cand2 = fixer.run_lane(t2, {"id": 8, "line": 1, "before": "1", "after": "2"}, 0, 3, _chat_factory([]))
    assert not cand2["verified"] and cand2["calls"] == 2 and len(cand2["rejections"]) == 2


def test_call_budget_spreads_lanes_over_every_missed_bug(monkeypatch):
    calls = []

    class T(_Target):
        def rescore(self, mutants, verified):
            return ["caught" if m["id"] in self.verified else m.get("status", "missed") for m in mutants]

        def combine(self, codes):
            return "\n".join(codes)

        def module_names(self):
            return set()

    monkeypatch.setattr(fixer.ai, "chat", lambda prompt, step, **k: (calls.append(step) or _chat_factory([])(prompt, step)))
    targets = [{"id": i, "line": i + 1, "before": "a", "after": "b", "status": "missed"} for i in range(5)]
    s = fixer.fix_flow(T(compile_errors=0), targets, targets, 0, swarm=3, fast=True, equivalence=False, max_calls=6)
    attempted = {r["id"] for r in s["results"] if r["attempts"]}
    assert attempted == {0, 1, 2, 3, 4}                 # 5 bugs, 6 calls: every bug gets a call
    assert len(calls) <= 6
    s2 = fixer.fix_flow(T(compile_errors=0), targets, targets, 0, swarm=3, fast=True, equivalence=False, max_calls=3)
    by_id = {r["id"]: r for r in s2["results"]}
    assert {i for i, r in by_id.items() if r["attempts"]} == {0, 1, 2}   # nearest-first, then deferred
    assert by_id[4]["deferred"] and "call budget" in by_id[4]["detail"]
