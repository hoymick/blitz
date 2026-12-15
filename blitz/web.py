"""Blitz web app: mutation-testing API, landing page and workspace UI."""

import ast
import json
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from blitz import ai
from blitz import fixer
from blitz import stats
from blitz.examples import get_examples
from blitz.mutator import generate_mutants
from blitz.runner import run_pytest
from blitz.smart_mutants import generate_smart_mutants

app = FastAPI(title="Blitz")

MAX_PARALLEL_MUTANTS = 8
MAX_INPUT_BYTES = 50 * 1024  # code + tests
MAX_MUTANTS = 60             # per run, AST + smart combined
ROOT = Path(__file__).resolve().parent

# run_pytest status -> mutant status
_STATUS_MAP = {"fail": "caught", "pass": "missed", "timeout": "timeout"}


class RunRequest(BaseModel):
    code: str
    tests: str
    smart: bool = False


class FixRequest(BaseModel):
    code: str
    tests: str
    mutants: list[dict]  # the missed mutants from the run
    score_before: int | None = None
    all_mutants: list[dict] | None = None  # full run list, for re-scoring
    swarm: int = 1            # lanes per missed mutant (UI default 5)
    ultrafast: bool = False   # request the Ultra-fast router for test writing
    equivalence: bool = True  # run equivalent-mutant detection


def _syntax_error(code, tests):
    """Validate input size and syntax; returns {"error": ...} or None."""
    size = len(code.encode("utf-8")) + len(tests.encode("utf-8"))
    if size > MAX_INPUT_BYTES:
        return {
            "error": f"Code + tests are {size // 1024} KB; Blitz accepts up "
            f"to {MAX_INPUT_BYTES // 1024} KB per run."
        }
    for label, text in (("code", code), ("tests", tests)):
        try:
            ast.parse(text)
        except SyntaxError as exc:
            return {
                "error": f"Your {label} {'is' if label == 'code' else 'are'} "
                f"not valid Python: {exc}"
            }
    return None


app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.get("/")
def landing():
    return FileResponse(ROOT / "static" / "landing.html")


@app.get("/app")
def workspace():
    return FileResponse(ROOT / "static" / "app.html")


@app.get("/api/stats")
def usage_stats():
    return stats.summary()


@app.get("/api/ai-status")
def ai_status():
    return {"enabled": ai.is_enabled(), "message": None if ai.is_enabled() else ai.MISSING_KEY_MESSAGE}


@app.get("/api/examples")
def examples():
    return {"examples": get_examples()}


# --- mutation run core ------------------------------------------------------

def run_mutation(code, tests, on_event=None, smart=False):
    """Full mutation run. Returns the summary dict (or {"error": ...}).

    `on_event` receives SSE-style event dicts; it is called from the
    calling thread and from worker threads.
    """
    emit = on_event or (lambda event: None)

    mutants, _ = generate_mutants(code)
    if not mutants:
        emit({"type": "error", "error": "No mutants could be generated from your code."})
        return {"error": "No mutants could be generated from your code."}
    capped = len(mutants) > MAX_MUTANTS
    mutants = mutants[:MAX_MUTANTS]

    original_status, _ = run_pytest(code, tests)
    if original_status == "timeout":
        error = ("Your tests timed out (over 10 seconds) on the original "
                 "code. Blitz only works when the tests pass.")
        emit({"type": "error", "error": error})
        return {"error": error}
    if original_status == "fail":
        error = ("Your tests fail on the original code. Fix the tests "
                 "first, then run Blitz again.")
        emit({"type": "error", "error": error})
        return {"error": error}

    if capped:
        emit({"type": "status",
              "message": f"Capped at {MAX_MUTANTS} mutants for this run."})

    if smart and ai.is_enabled() and len(mutants) < MAX_MUTANTS:
        emit({"type": "status", "message": "Asking Nexus for smart mutants…"})

        def chat_fn(prompt, step):
            reply, record = ai.chat(prompt, step, group="smart mutants")
            emit({"type": "ai_call", "call": record})
            return reply, record

        smart_started = time.perf_counter()
        try:
            extra, _, smart_error = generate_smart_mutants(
                code, chat_fn,
                start_id=len(mutants),
                existing_codes={m["code"] for m in mutants},
            )
            mutants.extend(extra[: MAX_MUTANTS - len(mutants)])
            if smart_error:
                emit({"type": "status", "message": smart_error})
            elif extra:
                emit({"type": "status",
                      "message": f"Nexus proposed {len(extra)} smart mutant(s)."})
        except Exception as exc:  # AI failure must not break the run
            emit({"type": "status", "message": f"Smart mutants unavailable: {exc}"})
        smart_ms = int((time.perf_counter() - smart_started) * 1000)
    else:
        smart_ms = None

    emit({
        "type": "start",
        "total": len(mutants),
        "mutants": [
            {
                "id": m["id"], "line": m["line"], "before": m["before"],
                "after": m["after"], "smart": m.get("smart", False),
                "why": m.get("why"),
            }
            for m in mutants
        ],
    })

    started = time.perf_counter()
    judged = []
    with ThreadPoolExecutor(max_workers=MAX_PARALLEL_MUTANTS) as pool:
        futures = {pool.submit(run_pytest, m["code"], tests): m for m in mutants}
        for future in as_completed(futures):
            mutant = futures[future]
            pytest_status, _ = future.result()
            judged_mutant = {**mutant, "status": _STATUS_MAP[pytest_status]}
            judged.append(judged_mutant)
            emit({"type": "mutant", "mutant": judged_mutant})
    ms = int((time.perf_counter() - started) * 1000)

    caught = sum(1 for m in judged if m["status"] == "caught")
    summary = {
        "score": round(caught / len(judged) * 100),
        "total": len(judged),
        "caught": caught,
        "missed": sum(1 for m in judged if m["status"] == "missed"),
        "timeouts": sum(1 for m in judged if m["status"] == "timeout"),
        "smart": sum(1 for m in judged if m.get("smart")),
        "mutants": judged,
        "run_ms": ms,
        "smart_ms": smart_ms,
    }
    try:
        stats.record_run(len(judged), ms)
    except OSError:
        pass  # stats are best-effort; never break a run
    emit({"type": "done", **{k: v for k, v in summary.items() if k != "mutants"}})
    return summary


# --- old JSON endpoints (kept working) --------------------------------------

@app.post("/api/run")
def run(request: RunRequest):
    error = _syntax_error(request.code, request.tests)
    if error:
        return error
    return run_mutation(request.code, request.tests, smart=request.smart)


@app.post("/api/fix")
def fix(request: FixRequest):
    if not ai.is_enabled():
        return {"error": ai.MISSING_KEY_MESSAGE}
    error = _syntax_error(request.code, request.tests)
    if error:
        return error

    mutant_dicts = [m for m in request.mutants if isinstance(m.get("id"), int)]
    if not mutant_dicts:
        return {"error": "No missed mutants were provided."}

    job_id = fixer.start_fix_job(
        request.code, request.tests, mutant_dicts,
        request.score_before, all_mutants=request.all_mutants, swarm=request.swarm,
    )
    return {"job_id": job_id}


@app.get("/api/fix/{job_id}")
def fix_status(job_id: str):
    job = fixer.get_job(job_id)
    if job is None:
        return {"error": "Unknown fix job."}
    return job


# --- SSE streaming endpoints -------------------------------------------------

def _sse_stream(worker):
    """Run `worker(emit)` on a thread; yield its events as SSE data lines."""
    events: queue.Queue = queue.Queue()

    def emit(event):
        events.put(event)

    def run_worker():
        try:
            worker(emit)
        except Exception as exc:  # keep the stream alive on surprises
            emit({"type": "error", "error": f"{type(exc).__name__}: {exc}"})
        finally:
            events.put(None)

    threading.Thread(target=run_worker, daemon=True).start()

    def generate():
        while True:
            event = events.get()
            if event is None:
                break
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/run/stream")
def run_stream(request: RunRequest):
    error = _syntax_error(request.code, request.tests)
    if error:
        error["type"] = "error"
        return _sse_stream(lambda emit: emit(error))
    return _sse_stream(
        lambda emit: run_mutation(request.code, request.tests, on_event=emit, smart=request.smart)
    )


@app.post("/api/fix/stream")
def fix_stream(request: FixRequest):
    if not ai.is_enabled():
        message = {"type": "error", "error": ai.MISSING_KEY_MESSAGE}
        return _sse_stream(lambda emit: emit(message))
    error = _syntax_error(request.code, request.tests)
    if error:
        error["type"] = "error"
        return _sse_stream(lambda emit: emit({**error, "type": "error"}))

    mutant_dicts = [m for m in request.mutants if isinstance(m.get("id"), int)]
    if not mutant_dicts:
        message = {"type": "error", "error": "No missed mutants were provided."}
        return _sse_stream(lambda emit: emit(message))

    def worker(emit):
        fixer.stream_fix(
            request.code, request.tests, mutant_dicts,
            request.score_before, all_mutants=request.all_mutants, emit=emit,
            swarm=request.swarm, ultrafast=request.ultrafast, equivalence=request.equivalence,
        )

    return _sse_stream(worker)
