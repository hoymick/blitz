"""Benchmark harness guards: hard per-arm timeouts and an atomic model-call allowance."""

import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "benchmarks"))
import smoke3 as S  # noqa: E402

from blitz import ai  # noqa: E402


def test_run_capped_kills_the_whole_process_group_at_the_timeout(tmp_path):
    marker = tmp_path / "child_alive"
    # the parent shell spawns a grandchild that would write the marker after 3 s
    cmd = ["sh", "-c", f"(sleep 3; touch {marker}) & sleep 30"]
    t0 = time.monotonic()
    rc, _ = S._run_capped(cmd, tmp_path, 1.5, {"PATH": "/usr/bin:/bin"})
    took = time.monotonic() - t0
    assert rc is None and took < 5                     # reported as a timeout, promptly
    time.sleep(3.5)
    assert not marker.exists()                         # the grandchild was killed too


def test_run_capped_refuses_to_start_without_time_left(tmp_path):
    assert S._run_capped(["sh", "-c", "echo hi"], tmp_path, 0.5, {"PATH": "/usr/bin:/bin"}) == (None, "")
    assert S._remaining(time.monotonic() - 1) == 0.0


def test_call_ledger_is_atomic_under_concurrency():
    ledger = S.CallLedger(6)
    ok, refused = [], []
    barrier = threading.Barrier(40)

    def worker():
        barrier.wait()
        try:
            ledger.reserve()
            ok.append(1)
        except S.CallBudgetExhausted:
            refused.append(1)
    threads = [threading.Thread(target=worker) for _ in range(40)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(ok) == 6 and ledger.dispatched == 6
    assert len(refused) == 34 and ledger.refused == 34


def test_call_guard_counts_every_dispatched_request_including_retries(monkeypatch):
    import openai

    class FakeCompletions:
        def __init__(self):
            self.n = 0

        def create(self, **kw):
            self.n += 1
            if self.n == 1:      # the first dispatch fails with a retryable error
                class _Req:     # the minimal request object openai's error class needs
                    method, url, headers = "POST", "https://api.fireworks.ai", {}
                raise openai.APIConnectionError(request=_Req())

            class R:
                model = "stub"
                usage = None
                choices = [type("C", (), {"message": type("M", (), {"content": "ok"})()})()]
            return R()

    fake = type("Client", (), {})()
    fake.chat = type("Chat", (), {})()
    fake.chat.completions = FakeCompletions()
    fake.with_options = lambda **kw: fake
    monkeypatch.setattr(ai, "_get_client", lambda: fake)
    monkeypatch.setattr(ai.time, "sleep", lambda s: None)
    ledger = S.CallLedger(6)
    monkeypatch.setattr(ai, "CALL_GUARD", ledger.reserve)
    reply, rec = ai.chat("hi", step="t")
    assert reply == "ok" and ledger.dispatched == 2          # the retry counted as a dispatched request
    small = S.CallLedger(1)
    fake.chat.completions.n = 0
    monkeypatch.setattr(ai, "CALL_GUARD", small.reserve)
    with pytest.raises(S.CallBudgetExhausted):               # the retry would exceed a 1-call allowance
        ai.chat("hi", step="t")
    assert small.dispatched == 1 and small.refused == 1


def test_frozen_call_allowances():
    # the four frozen allowances; the token-matched arm is limited by its token budget and only has
    # a call safety net
    assert {k: S.CALL_ALLOWANCE[k] for k in ("existing", "oneshot", "oneshot_matched", "blitz")} == \
        {"existing": 0, "oneshot": 1, "oneshot_matched": 6, "blitz": 6}
    assert S.CALL_ALLOWANCE["oneshot_token_matched"] == 40


def test_verdict_zero_tests_and_non_assertion_failures_are_not_catches():
    v = S._verdict({"buggy": ("fail", "", {"passed": 0, "failed": 1}, "assertion"),
                    "fixed": ("zero_tests", "", {"passed": 0, "failed": 0})})
    assert v["verdict"] == "zero_tests" and not v["catch"]
    v = S._verdict({"buggy": ("fail", "", {"passed": 0, "failed": 1}, "bug_crash"),
                    "fixed": ("pass", "", {"passed": 1, "failed": 0})})
    assert v["verdict"] == "bug_crash" and not v["catch"] and v["bug_crash"]
    v = S._verdict({"buggy": ("fail", "", {"passed": 0, "failed": 1}, "broken_test"),
                    "fixed": ("pass", "", {"passed": 1, "failed": 0})})
    assert v["verdict"] == "broken_test" and not v["catch"] and not v["bug_crash"]
    v = S._verdict({"buggy": ("fail", "", {"passed": 0, "failed": 1}, "assertion"),
                    "fixed": ("pass", "", {"passed": 1, "failed": 0})})
    assert v["verdict"] == "catch" and v["catch"]
    assert S._rs_kind("assertion `left == right` failed") == "assertion"
    assert S._rs_kind("attempt to subtract with overflow") == "panic"
    out = ("test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 16 filtered out\n"
           "test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 8 filtered out\n")
    assert S._rs_counts(out) == {"passed": 1, "failed": 0}   # counts are summed over every target


def test_crash_origin_splits_library_crashes_from_broken_tests():
    lib = "E       ValueError: Step for islice() must be positive\n\nmore_itertools/more.py:1234: ValueError\n"
    assert S._crash_origin("python", lib, "tests/test_x.py") == "bug_crash"
    missing = "E       AttributeError: 'WrappedError' object has no attribute 'full_trace'\nboltons/excutils.py:9: AttributeError\n"
    assert S._crash_origin("python", missing, "tests/test_x.py") == "broken_test"
    in_test = "E       FileNotFoundError: x\n\ntests/test_blitz_audit.py:12: FileNotFoundError\n"
    assert S._crash_origin("python", in_test, "tests/test_blitz_audit.py") == "broken_test"
    ts = "TypeError: Cannot destructure property 'strict' of 'undefined'\n ❯ src/parse.ts:41:10\n ❯ test/x.test.ts:5:3\n"
    assert S._crash_origin("typescript", ts, "test/x.test.ts") == "bug_crash"
    rs_lib = "thread 'x' panicked at src/sentence.rs:380:22:\nattempt to subtract with overflow"
    assert S._crash_origin("rust", rs_lib, "src/sentence.rs", 400) == "bug_crash"
    rs_test = "thread 'x' panicked at src/sentence.rs:405:9:\ncalled `Result::unwrap()` on an `Err` value"
    assert S._crash_origin("rust", rs_test, "src/sentence.rs", 400) == "broken_test"


def test_has_test_code_and_max_reply_tokens():
    """A reply with no test in it is not a test: empty/blank extractions are detected per language,
    and the budget arms' reply cap is configurable (round 2 froze 4096; the round-3 fix raised it
    because reasoning-model replies need ~13-18k completion tokens on the big plain prompts)."""
    from benchmarks import smoke3 as S
    assert S.has_test_code("python", "def test_x():\n    assert 1")
    assert not S.has_test_code("python", "\n") and not S.has_test_code("python", "thoughts only, no code")
    assert S.has_test_code("typescript", "it('works', () => {})")
    assert S.has_test_code("typescript", "test('works', () => {})")
    assert S.has_test_code("typescript", "describe('x', () => {})")
    assert not S.has_test_code("typescript", "\n") and not S.has_test_code("typescript", "const x = 1")
    assert S.has_test_code("rust", "#[test]\nfn blitz_x() {}")
    assert not S.has_test_code("rust", "\n")
    import os as _os
    from benchmarks import token_budget as TB
    led = TB.TokenLedger(100_000, max_output=S.max_reply_tokens())
    r = led.reserve("x" * 3000)          # ~1k prompt tokens
    assert r["max_tokens"] == S.max_reply_tokens()
    _os.environ["SMOKE3_MAX_REPLY_TOKENS"] = "4096"
    try:
        assert S.max_reply_tokens() == 4096
    finally:
        del _os.environ["SMOKE3_MAX_REPLY_TOKENS"]
