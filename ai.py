"""AI calls via Fireworks Nexus Auto (OpenAI-compatible API).

Nexus is used at runtime: every call goes through
https://api.fireworks.ai/inference/v1 with model "auto", and the response's
`model` field tells us which model Nexus actually picked.
"""

import os
import time

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()  # reads FIREWORKS_API_KEY from .env in the working directory

BASE_URL = "https://api.fireworks.ai/inference/v1"
MODEL = "auto"
MISSING_KEY_MESSAGE = "Add FIREWORKS_API_KEY to .env to enable AI test writing"

_client = None


def api_key():
    return (os.environ.get("FIREWORKS_API_KEY") or "").strip() or None


def is_enabled():
    return api_key() is not None


def _get_client():
    global _client
    if _client is None:
        _client = OpenAI(api_key=api_key(), base_url=BASE_URL, timeout=120.0)
    return _client


def chat(prompt, step):
    """Send one chat completion.

    Returns (reply_text, call_record) where call_record has the step name,
    the model Nexus used, duration in ms, and token usage.
    """
    started = time.perf_counter()
    response = _get_client().chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
    )
    ms = int((time.perf_counter() - started) * 1000)

    usage = getattr(response, "usage", None)
    prompt_tokens = getattr(usage, "prompt_tokens", None)
    completion_tokens = getattr(usage, "completion_tokens", None)
    tokens_per_second = None
    if completion_tokens and ms:
        tokens_per_second = round(completion_tokens / (ms / 1000), 1)
    record = {
        "step": step,
        "model": getattr(response, "model", MODEL),
        "ms": ms,
        "tokens": {
            "prompt": prompt_tokens,
            "completion": completion_tokens,
            "total": getattr(usage, "total_tokens", None),
        },
        "tokens_per_second": tokens_per_second,
    }
    return response.choices[0].message.content or "", record
