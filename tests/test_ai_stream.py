"""ai.chat streaming (local app's Nexus stats bar): time to first token + decode rate, and the
fallback to a plain request when streaming isn't accepted. No network: a fake client."""

import time
from types import SimpleNamespace

from blitz import ai


def _chunk(content=None, model="accounts/fireworks/models/deepseek-v4p1-flash-1214-ultrafast", usage=None):
    choices = [] if content is None else [SimpleNamespace(delta=SimpleNamespace(content=content, reasoning_content=None))]
    return SimpleNamespace(model=model, usage=usage, choices=choices)


class StreamingCompletions:
    def __init__(self):
        self.kwargs = None

    def create(self, **kw):
        self.kwargs = kw
        if not kw.get("stream"):
            raise AssertionError("expected a streaming request")

        def gen():
            time.sleep(0.05)                      # time to first token
            yield _chunk("REASON: x\n")
            time.sleep(0.05)
            yield _chunk("```python\ndef test_blitz_0():\n    assert 1\n```")
            yield _chunk(None, usage=SimpleNamespace(prompt_tokens=100, completion_tokens=40, total_tokens=140))
        return gen()


def _client(completions):
    return SimpleNamespace(chat=SimpleNamespace(completions=completions), with_options=lambda **k: None)


def test_streaming_records_ttft_and_decode_rate(monkeypatch):
    comp = StreamingCompletions()
    monkeypatch.setattr(ai, "_get_client", lambda: _client(comp))
    monkeypatch.setattr(ai, "STREAM", True)
    monkeypatch.setattr(ai, "_stream_ok", True)
    monkeypatch.setattr(ai, "TOKEN_GUARD", None)
    reply, rec = ai.chat("prompt", step="t")
    assert reply.startswith("REASON: x") and "def test_blitz_0" in reply
    assert comp.kwargs["stream_options"] == {"include_usage": True}
    assert rec["ttft_ms"] is not None and 40 <= rec["ttft_ms"] < rec["ms"]
    assert rec["decode_tps"] and rec["decode_tps"] > rec["tokens_per_second"]   # decode excludes time to first token
    assert rec["tokens"] == {"prompt": 100, "completion": 40, "total": 140}
    assert rec["model"].endswith("1214-ultrafast")


def test_falls_back_to_a_plain_request(monkeypatch):
    import openai

    class Plain:
        calls = 0

        def create(self, **kw):
            Plain.calls += 1
            if kw.get("stream"):
                import httpx2 as httpx
                req = httpx.Request("POST", "https://api.fireworks.ai/inference/v1/chat/completions")
                raise openai.BadRequestError("stream not supported", response=httpx.Response(400, request=req), body=None)
            return SimpleNamespace(model="m", usage=SimpleNamespace(prompt_tokens=1, completion_tokens=2, total_tokens=3),
                                   choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))])
    monkeypatch.setattr(ai, "_get_client", lambda: _client(Plain()))
    monkeypatch.setattr(ai, "STREAM", True)
    monkeypatch.setattr(ai, "_stream_ok", True)
    monkeypatch.setattr(ai, "TOKEN_GUARD", None)
    reply, rec = ai.chat("prompt", step="t")
    assert reply == "ok" and rec["ttft_ms"] is None and rec["decode_tps"] is None
    assert ai._stream_ok is False                 # plain requests from now on


def test_plain_by_default(monkeypatch):
    class Plain:
        def create(self, **kw):
            assert "stream" not in kw
            return SimpleNamespace(model="m", usage=SimpleNamespace(prompt_tokens=1, completion_tokens=2, total_tokens=3),
                                   choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))])
    monkeypatch.setattr(ai, "_get_client", lambda: _client(Plain()))
    monkeypatch.setattr(ai, "STREAM", False)
    monkeypatch.setattr(ai, "TOKEN_GUARD", None)
    assert ai.chat("p", step="t")[0] == "ok"
