"""AI-assisted fix flow: write missing tests for missed mutants.

The core flow (`_fix_flow`) drives everything: for each missed mutant (up
to 8 at a time) the model is asked for one new pytest test, which is then
verified against the original code and the mutant. Verified tests are
combined and all mutants re-run to compute the new score.

It is used two ways:
  - job-based (`start_fix_job` + `get_job`): the old JSON API polls a job.
  - streaming (`stream_fix`): the SSE endpoint emits events as they happen.

Callbacks (on_state, on_result, on_call) are invoked from worker threads.
"""

import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import ai
import stats
from mutator import generate_mutants
from runner import run_pytest

MAX_PARALLEL = 8

# run_pytest status -> mutant status
_STATUS_MAP = {"fail": "caught", "pass": "missed", "timeout": "timeout"}

_jobs = {}
_lock = threading.Lock()

_PROMPT_TEMPLATE = """You are helping improve a pytest test suite using mutation testing.

The module under test is imported as `code_under_test`. Here is its original source:

```python
{code}
```

Here are the existing tests:

```python
{tests}
```

A "mutant" is a copy of that module with exactly one small change. In this mutant, line {line} was changed:

- original line: {before}
- mutated line:  {after}

The existing tests have a gap: they still PASS against the mutant, so they cannot tell the original code apart from the mutated code.

Write ONE new pytest test function, named exactly `test_blitz_{id}`, that:
- imports from `code_under_test`
- PASSES when run against the original code above
- FAILS when run against the mutant (the same code, except line {line} reads `{after}` instead of `{before}`)

Also explain in one plain-English sentence why the existing tests missed this bug (e.g. "Your tests never check the exact boundary age of 18.").

Reply in exactly this format and nothing else:

REASON: <one plain-English sentence>

```python
<the single test function>
```"""

_RETRY_TEMPLATE = """

Your previous attempt failed verification:

{error}

Think about why it failed, then try again with a corrected test function."""


def build_prompt(code, tests, mutant):
    return _PROMPT_TEMPLATE.format(
        code=code.strip(),
        tests=tests.strip(),
        line=mutant["line"],
        before=mutant["before"].strip(),
        after=mutant["after"].strip(),
        id=mutant["id"],
    )


def parse_reply(text):
    """Extract (reason, test_code) from a model reply; strip markdown fences."""
    reason = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("reason:"):
            reason = stripped.split(":", 1)[1].strip()
            break
    match = re.search(r"```(?:python)?\s*\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    test_code = match.group(1).strip() if match else None
    return reason, test_code


def fix_mutant(code, tests, mutant, chat_fn, on_state=None):
    """Ask the AI for a test that catches `mutant`, then verify it.

    Up to 2 attempts; a failed first attempt is retried with the error
    output included. `on_state` ("writing" / "verifying") is called as the
    work progresses. Returns the per-mutant result dict.
    """
    mid = mutant["id"]
    started = time.perf_counter()
    result = {
        "id": mid,
        "line": mutant["line"],
        "before": mutant["before"],
        "after": mutant["after"],
        "verified": False,
        "test_code": None,
        "reason": None,
        "attempts": 0,
        "model_used": None,
        "ms": None,
        "detail": None,
    }
    prompt = build_prompt(code, tests, mutant)
    feedback = ""
    for attempt in (1, 2):
        result["attempts"] = attempt
        if on_state:
            on_state("writing")
        full_prompt = prompt + ("" if not feedback else _RETRY_TEMPLATE.format(error=feedback))
        try:
            reply, call = chat_fn(full_prompt, step=f"write test for mutant #{mid} (attempt {attempt})")
        except Exception as exc:  # network/API failure
            result["detail"] = f"AI call failed: {exc}"
            break
        result["model_used"] = call.get("model")
        reason, test_code = parse_reply(reply)
        result["test_code"] = test_code
        result["reason"] = reason
        if not test_code or f"def test_blitz_{mid}" not in test_code:
            feedback = (
                "Your reply did not include a fenced Python code block that "
                f"defines a function named `test_blitz_{mid}`."
            )
            continue

        if on_state:
            on_state("verifying")
        combined = tests.rstrip("\n") + "\n\n\n" + test_code + "\n"
        status_orig, output_orig = run_pytest(code, combined)
        if status_orig != "pass":
            feedback = (
                "The new test does not pass on the ORIGINAL code "
                f"(pytest status: {status_orig}). pytest output:\n"
                f"{(output_orig or '')[-1200:].strip()}"
            )
            continue
        status_mut, _ = run_pytest(mutant["code"], combined)
        if status_mut != "fail":
            feedback = (
                "The new test still passes on the MUTANT code, so it does not "
                "catch the bug. Make sure it checks a value where the original "
                "and the mutated line behave differently."
            )
            continue
        result["verified"] = True
        break
    result["ms"] = int((time.perf_counter() - started) * 1000)
    return result


def _judge_all(mutants, tests):
    """Run every mutant against `tests`; return the score as a percentage."""
    with ThreadPoolExecutor(max_workers=MAX_PARALLEL) as pool:
        statuses = list(
            pool.map(lambda m: _STATUS_MAP[run_pytest(m["code"], tests)[0]], mutants)
        )
    caught = statuses.count("caught")
    return round(caught / len(statuses) * 100) if statuses else 0


def _fix_flow(code, tests, mutant_dicts, score_before=None, all_mutants=None,
              on_state=None, on_result=None, on_call=None):
    """Drive the whole fix flow; returns the summary dict.

    `mutant_dicts` are the missed mutants (need id, line, before, after and
    the mutated `code` for smart/AI mutants). `all_mutants` is the full
    mutant list from the run (used to re-score; AST mutants are
    regenerated server-side, smart ones carry their own code).
    """
    started = time.perf_counter()
    # AST mutants are regenerated server-side (deterministic); others
    # (e.g. smart mutants) must carry their own code.
    ast_mutants, _ = generate_mutants(code)
    by_id = {m["id"]: m for m in ast_mutants}
    targets = []
    for d in mutant_dicts:
        mid = d.get("id")
        if isinstance(mid, int) and mid in by_id:
            targets.append(by_id[mid])
        elif d.get("code"):
            targets.append(d)
    if not targets:
        raise ValueError("None of the missed mutants match the current code.")

    if score_before is None:
        score_before = _judge_all(ast_mutants, tests)

    # The mutant list every mutant is re-judged against after the fix.
    if all_mutants:
        judging_pool = []
        for m in all_mutants:
            mid = m.get("id")
            if isinstance(mid, int) and mid in by_id:
                judging_pool.append(by_id[mid])
            elif m.get("code"):
                judging_pool.append(m)
        if not judging_pool:
            judging_pool = ast_mutants
    else:
        judging_pool = ast_mutants + [d for d in mutant_dicts if d.get("code") and not (
            isinstance(d.get("id"), int) and d["id"] in by_id)]

    call_lock = threading.Lock()

    def chat_fn(prompt, step):
        reply, record = ai.chat(prompt, step)
        with call_lock:
            if on_call:
                on_call(record)
        return reply, record

    def work(mutant):
        def state(s, mid=mutant["id"]):
            if on_state:
                on_state(mid, s)

        result = fix_mutant(code, tests, mutant, chat_fn, on_state=state)
        if on_result:
            on_result(result)
        return result

    with ThreadPoolExecutor(max_workers=MAX_PARALLEL) as pool:
        results = list(pool.map(work, targets))

    verified = [r for r in results if r["verified"]]
    try:
        stats.record_fix(len(verified))
    except OSError:
        pass  # best-effort
    if verified:
        new_tests_text = (
            tests.rstrip("\n")
            + "\n\n\n"
            + "\n\n\n".join(r["test_code"] for r in verified)
            + "\n"
        )
        score_after = _judge_all(judging_pool, new_tests_text)
    else:
        new_tests_text = tests
        score_after = score_before

    return {
        "results": results,
        "new_tests_text": new_tests_text,
        "score_before": score_before,
        "score_after": score_after,
        "total_ms": int((time.perf_counter() - started) * 1000),
    }


# --- job-based API (old JSON endpoints) -----------------------------------

def start_fix_job(code, tests, mutants, score_before=None, all_mutants=None):
    """Start a background fix job; returns the job id.

    `mutants` is a list of mutant dicts (or plain ids) — the missed ones.
    """
    mutant_dicts = [m if isinstance(m, dict) else {"id": m} for m in mutants]
    missed_ids = [m["id"] for m in mutant_dicts if isinstance(m.get("id"), int)]
    job_id = uuid.uuid4().hex[:12]
    job = {
        "id": job_id,
        "done": False,
        "error": None,
        # mutant id (as string) -> "queued" | "writing" | "verifying" | "verified" | "failed"
        "states": {str(i): "queued" for i in missed_ids},
        "results": [],
        "ai_calls": [],
        "score_before": score_before,
        "score_after": None,
        "new_tests_text": None,
        "total_ms": None,
    }
    with _lock:
        _jobs[job_id] = job
    thread = threading.Thread(
        target=_run_job, args=(job, code, tests, mutant_dicts, all_mutants), daemon=True
    )
    thread.start()
    return job_id


def _run_job(job, code, tests, mutant_dicts, all_mutants):
    try:

        def on_state(mid, state):
            with _lock:
                job["states"][str(mid)] = state

        def on_result(result):
            with _lock:
                job["states"][str(result["id"])] = "verified" if result["verified"] else "failed"
                job["results"].append(result)

        def on_call(record):
            with _lock:
                job["ai_calls"].append(record)

        summary = _fix_flow(code, tests, mutant_dicts, job["score_before"],
                            all_mutants=all_mutants,
                            on_state=on_state, on_result=on_result, on_call=on_call)
        with _lock:
            job.update(summary)
            job["results"] = summary["results"]
    except Exception as exc:
        job["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        job["done"] = True


def get_job(job_id):
    with _lock:
        return _jobs.get(job_id)


# --- streaming API (SSE endpoint) -------------------------------------------

def stream_fix(code, tests, mutant_dicts, score_before=None, all_mutants=None, emit=None):
    """Run the fix flow, calling emit(event_dict) as things happen."""
    emit = emit or (lambda event: None)
    ai_calls = []

    def on_call(record):
        ai_calls.append(record)
        emit({"type": "ai_call", "call": record})

    def on_state(mid, state):
        emit({"type": "state", "id": mid, "state": state})

    def on_result(result):
        emit({"type": "result", "result": result})

    emit({"type": "start", "missed": len(mutant_dicts), "score_before": score_before})
    try:
        summary = _fix_flow(code, tests, mutant_dicts, score_before,
                            all_mutants=all_mutants,
                            on_state=on_state, on_result=on_result, on_call=on_call)
    except Exception as exc:
        emit({"type": "error", "error": f"{type(exc).__name__}: {exc}"})
        return
    emit({"type": "done", **summary, "ai_calls": ai_calls})
