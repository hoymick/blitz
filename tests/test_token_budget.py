"""The enforced token budget used by the fair "what the swarm adds" comparison
(benchmarks/token_budget.py + blitz.ai.TOKEN_GUARD). No network: a fake OpenAI client."""

import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "benchmarks"))

from token_budget import MAX_OUTPUT, MIN_OUTPUT, TokenBudgetExhausted, TokenLedger  # noqa: E402


def test_reserve_caps_max_tokens_to_what_is_left():
    led = TokenLedger(10_000)
    r = led.reserve("x" * 3000)                    # ~1,066 prompt tokens estimated
    assert r["max_tokens"] == MAX_OUTPUT
    led.settle("x" * 3000, r, 1000, 500)
    assert led.used == 1500 and led.held == 0
    # near the end of the budget, max_tokens shrinks to the room left
    led2 = TokenLedger(2_000)
    r2 = led2.reserve("y" * 300)
    assert r2["prompt_est"] + r2["max_tokens"] <= 2_000
    assert r2["max_tokens"] < MAX_OUTPUT


def test_refuses_when_a_reply_cannot_fit():
    led = TokenLedger(1_000)
    with pytest.raises(TokenBudgetExhausted):
        led.reserve("z" * 3000)                    # the prompt alone is over the budget
    assert led.refused == 1 and led.calls == 0
    led = TokenLedger(MIN_OUTPUT + 100)
    with pytest.raises(TokenBudgetExhausted):
        led.reserve("z" * 600)                     # ~226 prompt tokens: < MIN_OUTPUT left for the reply


def test_parallel_reservations_never_exceed_the_budget():
    led = TokenLedger(50_000)
    peaks, errors = [], []

    def worker():
        try:
            r = led.reserve("p" * 9000)
        except TokenBudgetExhausted:
            return
        with led.lock:
            peaks.append(led.used + led.held)
        # the model honours max_tokens: a reply is at most what was reserved
        led.settle("p" * 9000, r, 3000, r["max_tokens"])
    ts = [threading.Thread(target=worker) for _ in range(40)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors
    assert max(peaks) <= 50_000
    assert led.used <= 50_000 and led.overshoot == 0 and led.held == 0
    assert led.refused > 0                          # the budget, not the thread count, stopped it


def test_abort_releases_and_timeout_charges():
    led = TokenLedger(20_000)
    r = led.reserve("a" * 300)
    led.abort(r)
    assert led.held == 0 and led.used == 0
    r = led.reserve("a" * 300)
    led.abort(r, charge=True)                       # timed out: usage unknown -> charge it all
    assert led.used == r["hold"]


def test_ratio_learning_makes_estimates_conservative():
    led = TokenLedger(100_000)
    r = led.reserve("q" * 3000)
    led.settle("q" * 3000, r, 1500, 10)             # the real tokenizer: 0.5 tokens / char
    assert led.estimate("q" * 3000) >= 1500


def test_ai_chat_sends_max_tokens_and_settles(monkeypatch):
    from blitz import ai
    seen = {}

    class FakeCompletions:
        def create(self, **kw):
            seen.update(kw)
            return SimpleNamespace(model="m", usage=SimpleNamespace(prompt_tokens=40, completion_tokens=7, total_tokens=47),
                                   choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))])

    class FakeClient:
        chat = SimpleNamespace(completions=FakeCompletions())

        def with_options(self, **kw):
            return self
    monkeypatch.setattr(ai, "_get_client", lambda: FakeClient())
    led = TokenLedger(5_000)
    monkeypatch.setattr(ai, "TOKEN_GUARD", led)
    reply, rec = ai.chat("hello " * 20, step="t")
    assert reply == "ok"
    assert 0 < seen["max_tokens"] <= MAX_OUTPUT
    assert led.used == 47 and led.held == 0
    # refused before any request is sent
    led2 = TokenLedger(100)
    monkeypatch.setattr(ai, "TOKEN_GUARD", led2)
    seen.clear()
    with pytest.raises(TokenBudgetExhausted):
        ai.chat("hello " * 20, step="t")
    assert seen == {}
