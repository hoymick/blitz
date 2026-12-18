"""AI calls via Fireworks Nexus Auto (OpenAI-compatible API).

Every call goes through https://api.fireworks.ai/inference/v1. By default
the model is "auto" (Nexus picks per call); callers may request an explicit
model (e.g. the Ultra-fast router) and we fall back to "auto" automatically
if that model isn't available for this key. The response's `model` field
tells us which model actually answered.

Concurrency is capped globally (MAX_CONCURRENT) and 429/5xx/connection
errors are retried with exponential backoff.
"""

import os
import random
import re
import threading
import time

from dotenv import find_dotenv, load_dotenv

if os.environ.get("BLITZ_ENV_FILE"):  # explicit dotenv for the key (e.g. set in an agent's MCP config)
    load_dotenv(os.path.expanduser(os.environ["BLITZ_ENV_FILE"]))
load_dotenv(find_dotenv(usecwd=True))  # FIREWORKS_API_KEY from .env (cwd upwards)
# fallback for agents/CLI started in other projects: ~/.blitz/.env (never overrides the above)
load_dotenv(os.path.join(os.environ.get("BLITZ_HOME") or os.path.expanduser("~/.blitz"), ".env"))

BASE_URL = "https://api.fireworks.ai/inference/v1"
MODEL = "auto"
ULTRAFAST_MODEL = "accounts/fireworks/routers/deepseek-v4p1-flash-1017-ultrafast"
MISSING_KEY_MESSAGE = "Add FIREWORKS_API_KEY to .env to enable AI test writing"
MAX_CONCURRENT = 24
MAX_RETRIES = 4

_client = None
_client_lock = threading.Lock()
_semaphore = threading.BoundedSemaphore(MAX_CONCURRENT)
_unavailable_models = set()  # explicit models that errored for this key


def api_key():
    return (os.environ.get("FIREWORKS_API_KEY") or "").strip() or None


def is_enabled():
    return api_key() is not None


def _get_client():
    global _client
    with _client_lock:
        if _client is None:
            from openai import OpenAI

            _client = OpenAI(api_key=api_key(), base_url=BASE_URL, timeout=120.0, max_retries=0)
        return _client


class AIQuotaError(RuntimeError):
    """The account's usage cap/quota is exhausted: retrying now won't help."""


def _is_quota_error(exc):
    text = str(exc).lower()
    return any(k in text for k in ("usage cap", "quota", "credits", "billing"))


def _quota_message(exc):
    text = str(exc)
    m = re.search(r"resets? on ([^.]+?(?:AM|PM) UTC)", text)
    when = f" (resets {m.group(1)})" if m else ""
    return f"Fireworks usage cap reached{when} — AI calls are paused; mutation testing still works."


def _short(model):
    return model.rsplit("/", 1)[-1]


# Optional hook called before every dispatched request (including retries). Benchmarks set it to
# an atomic call-allowance ledger; it raises to refuse a request. None in normal use.
CALL_GUARD = None

# Optional token budget (benchmarks): an object with reserve(prompt) -> max_tokens (raises to
# refuse the call) and settle(prompt, reservation, prompt_tokens, completion_tokens). The reserved
# prompt estimate + max_tokens is held under a lock until the call returns, so parallel calls can't
# jointly overshoot; the API's max_tokens caps each reply. None in normal use.
TOKEN_GUARD = None

# usage-cap refusals seen by this process (benchmarks report them per arm, however the caller
# handled the error, so a capped run is never mistaken for a plain miss)
QUOTA_REFUSALS = 0

# Stream replies to measure time to first token (the local app's Nexus stats bar). Off by default
# (CLI, MCP, benchmarks keep the plain request); blitz.web turns it on. If the endpoint rejects a
# streaming request, Blitz falls back to the plain request for the rest of the process.
STREAM = False
_stream_ok = True


def _create(client, kwargs):
    """One completion. Returns (response-like object, ttft_ms or None)."""
    global _stream_ok
    if not (STREAM and _stream_ok):
        return client.chat.completions.create(**kwargs), None
    import openai
    from types import SimpleNamespace
    try:
        t0 = time.perf_counter()
        stream = client.chat.completions.create(**kwargs, stream=True, stream_options={"include_usage": True})
        parts, ttft, model, usage = [], None, None, None
        for chunk in stream:
            model = getattr(chunk, "model", None) or model
            if getattr(chunk, "usage", None):
                usage = chunk.usage
            for ch in getattr(chunk, "choices", None) or []:
                delta = getattr(ch, "delta", None)
                piece = getattr(delta, "content", None) if delta else None
                thinking = getattr(delta, "reasoning_content", None) if delta else None
                if (piece or thinking) and ttft is None:
                    ttft = int((time.perf_counter() - t0) * 1000)   # first generated token (incl. reasoning)
                if piece:
                    parts.append(piece)
        msg = SimpleNamespace(content="".join(parts))
        return SimpleNamespace(model=model, usage=usage, choices=[SimpleNamespace(message=msg)]), ttft
    except (openai.BadRequestError, TypeError):
        _stream_ok = False            # streaming not accepted here: plain requests from now on
        return client.chat.completions.create(**kwargs), None


def chat(prompt, step, temperature=None, model=None, group=None, timeout=None):
    """Send one chat completion. `timeout` (seconds) caps this call (no retry on a timeout).

    Returns (reply_text, call_record). The record has the step, group, the
    requested and actual model, duration in ms, token usage, output tok/s,
    temperature, and a `note` if we fell back to "auto".
    """
    import openai

    requested = model or MODEL
    note = None
    if requested != MODEL and requested in _unavailable_models:
        note = f"{_short(requested)} unavailable for this key → auto"
        requested = MODEL

    kwargs = {"model": requested, "messages": [{"role": "user", "content": prompt}]}
    attempt = 0
    guard = TOKEN_GUARD
    while True:
        kwargs["model"] = requested
        if temperature is not None:
            kwargs["temperature"] = temperature
        reservation = None
        try:
            if CALL_GUARD is not None:
                CALL_GUARD()     # benchmarks: reserve one slot of a frozen call allowance (retries count)
            if guard is not None:
                reservation = guard.reserve(prompt)      # raises when the budget can't fit this call
                kwargs["max_tokens"] = reservation["max_tokens"]
            try:
                with _semaphore:
                    started = time.perf_counter()
                    client = _get_client().with_options(timeout=timeout) if timeout else _get_client()
                    response, ttft_ms = _create(client, kwargs)
                    ms = int((time.perf_counter() - started) * 1000)
            except BaseException as exc:
                if reservation is not None:
                    # usage of a timed-out call is unknown: charge the whole reservation (never undercount);
                    # a refused / failed request released nothing to the model: free it
                    guard.abort(reservation, charge=isinstance(exc, openai.APITimeoutError))
                raise
            if guard is not None:
                u = getattr(response, "usage", None)
                guard.settle(prompt, reservation, getattr(u, "prompt_tokens", None), getattr(u, "completion_tokens", None))
            break
        except (openai.NotFoundError, openai.PermissionDeniedError, openai.BadRequestError):
            if requested != MODEL:  # explicit model not allowed → fall back to auto
                _unavailable_models.add(requested)
                note = f"{_short(requested)} unavailable for this key → auto"
                requested = MODEL
                continue
            raise
        except (openai.RateLimitError, openai.APIConnectionError, openai.APITimeoutError,
                openai.InternalServerError) as exc:
            if isinstance(exc, openai.RateLimitError) and _is_quota_error(exc):
                global QUOTA_REFUSALS
                QUOTA_REFUSALS += 1
                raise AIQuotaError(_quota_message(exc)) from exc
            if timeout is not None and isinstance(exc, openai.APITimeoutError):
                raise            # a deadline-bounded call is not retried
            attempt += 1
            if attempt > MAX_RETRIES:
                raise
            time.sleep(min(8.0, 0.6 * 2 ** (attempt - 1)) + random.uniform(0, 0.4))

    usage = getattr(response, "usage", None)
    completion_tokens = getattr(usage, "completion_tokens", None)
    record = {
        "step": step,
        "group": group or step,
        "requested_model": kwargs["model"],
        "model": getattr(response, "model", requested),
        "ms": ms,
        "tokens": {
            "prompt": getattr(usage, "prompt_tokens", None),
            "completion": completion_tokens,
            "total": getattr(usage, "total_tokens", None),
        },
        "tokens_per_second": round(completion_tokens / (ms / 1000), 1) if completion_tokens and ms else None,
        # streaming only: time to the first generated token, and the decode rate after it
        "ttft_ms": ttft_ms,
        "decode_tps": (round(completion_tokens / ((ms - ttft_ms) / 1000), 1)
                       if ttft_ms is not None and completion_tokens and ms > ttft_ms else None),
        "temperature": temperature,
        "note": note,
    }
    return response.choices[0].message.content or "", record
