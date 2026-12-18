"""Blitz web app: mutation-testing API, landing page and workspace UI."""

import ast
import json
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import shutil

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import os

from blitz import ai, fixer, js_runtime, project, repo_mode, sandbox, stats
from blitz.examples import get_examples
from blitz.lang import get_lang
from blitz.mutator import generate_mutants
from blitz.runner import run_pytest
from blitz.smart_mutants import generate_smart_mutants

app = FastAPI(title="Blitz")


@app.on_event("startup")
def _stream_for_stats():
    # the served app streams replies so the Nexus stats bar can show time to first token;
    # BLITZ_STREAM=0 turns it off (tests set it via conftest)
    ai.STREAM = os.environ.get("BLITZ_STREAM", "1") != "0"

# The web server sandboxes test runs automatically when Docker is available
# (BLITZ_SANDBOX=off|docker|auto, default auto). Without Docker the UI shows "not sandboxed".
try:
    sandbox.configure(os.environ.get("BLITZ_SANDBOX", "auto"))
except (sandbox.SandboxError, ValueError):
    sandbox.configure("auto")

MAX_PARALLEL_MUTANTS = 8
MAX_INPUT_BYTES = 50 * 1024  # code + tests
MAX_MUTANTS = 60             # per run, AST + smart combined
ROOT = Path(__file__).resolve().parent

# run_pytest status -> mutant status
_STATUS_MAP = {"fail": "caught", "pass": "missed", "timeout": "timeout", "compile_error": "uncompiled"}


class RunRequest(BaseModel):
    code: str
    tests: str
    smart: bool = False
    language: str | None = None   # python | typescript | javascript (auto-detected if missing)
    security: bool = False        # 🛡 add security mutants + a separate Security score


class FixRequest(BaseModel):
    code: str
    tests: str
    mutants: list[dict]  # the missed mutants from the run
    score_before: int | None = None
    all_mutants: list[dict] | None = None  # full run list, for re-scoring
    swarm: int = 1            # lanes per missed mutant (UI default 5)
    ultrafast: bool = False   # request the Ultra-fast router for test writing
    equivalence: bool = True  # run equivalent-mutant detection
    language: str | None = None
    security: bool = False


LANGUAGES = ("python", "typescript", "javascript", "rust")


def resolve_language(code, tests, language=None):
    if language in LANGUAGES:
        return language
    return js_runtime.detect_language(code, tests)


def _syntax_error(code, tests, language="python"):
    """Validate input size and syntax; returns {"error": ...} or None."""
    size = len(code.encode("utf-8")) + len(tests.encode("utf-8"))
    if size > MAX_INPUT_BYTES:
        return {
            "error": f"Code + tests are {size // 1024} KB; Blitz accepts up "
            f"to {MAX_INPUT_BYTES // 1024} KB per run."
        }
    if language == "rust":
        from blitz import rust_lang
        if not rust_lang.available():
            return {"error": "Rust needs cargo and rustc on the server (install with rustup: https://rustup.rs)."}
        for label, text in (("code", code), ("tests", tests)):
            tree = rust_lang.parse(text)
            if tree.root_node.has_error:
                return {"error": f"Your {label} {'is' if label == 'code' else 'are'} not valid Rust."}
        return None
    if language != "python":
        if not js_runtime.node_available():
            return {"error": "TypeScript/JavaScript needs Node.js 18+ and npm on the server."}
        name = "TypeScript" if language == "typescript" else "JavaScript"
        for label, text in (("code", code), ("tests", tests)):
            try:
                ok, err = js_runtime.parse_check(text, js_runtime.snippet_filename(language))
            except js_runtime.JsError as exc:
                return {"error": str(exc)}
            if not ok:
                return {"error": f"Your {label} {'is' if label == 'code' else 'are'} not valid {name}: {err}"}
        return None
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


@app.get("/api/sandbox")
def sandbox_status():
    return sandbox.status()


@app.get("/api/examples")
def examples():
    return {"examples": get_examples()}


# --- mutation run core ------------------------------------------------------

def _has_err(code):
    from blitz import rust_lang
    return rust_lang.parse(code).root_node.has_error


def run_mutation(code, tests, on_event=None, smart=False, language="python", security=False):
    """Full mutation run. Returns the summary dict (or {"error": ...}).

    `on_event` receives SSE-style event dicts; it is called from the
    calling thread and from worker threads.
    """
    emit = on_event or (lambda event: None)
    is_py = language == "python"
    lang = get_lang(language)
    if is_py:
        mutants, _ = generate_mutants(code)
        run_tests, parallel, limit_s = run_pytest, MAX_PARALLEL_MUTANTS, 10
    elif language == "rust":
        from blitz import rust_lang
        mutants = rust_lang.generate_mutants(code)

        def run_tests(c, t):
            return rust_lang.run_snippet_tests(c, t)
        parallel, limit_s = 4, rust_lang.RUST_TEST_TIMEOUT_SECONDS
    else:
        mutants = js_runtime.generate_mutants(code, js_runtime.snippet_filename(language))

        def run_tests(c, t):
            return js_runtime.run_snippet_tests(c, t, language)
        parallel, limit_s = 6, js_runtime.JS_TEST_TIMEOUT_SECONDS
    emit({"type": "language", "language": language})
    if not mutants:
        emit({"type": "error", "error": "No mutants could be generated from your code."})
        return {"error": "No mutants could be generated from your code."}
    if security:
        from blitz.security import add_security_mutants
        mutants = add_security_mutants(code, mutants, language)
    capped = len(mutants) > MAX_MUTANTS
    if capped:  # never drop the security mutants
        keep = [m for m in mutants if m.get("security")]
        rest = [m for m in mutants if not m.get("security")][: max(0, MAX_MUTANTS - len(keep))]
        mutants = sorted(keep + rest, key=lambda m: m["id"])

    original_status, original_out = run_tests(code, tests)
    if original_status == "timeout":
        error = (f"Your tests timed out (over {limit_s} seconds) on the original "
                 "code. Blitz only works when the tests pass.")
        emit({"type": "error", "error": error})
        return {"error": error}
    if original_status == "fail":
        error = ("Your tests fail on the original code. Fix the tests "
                 "first, then run Blitz again.")
        if not is_py:
            error += "\n" + (original_out or "")[-800:]
        emit({"type": "error", "error": error})
        return {"error": error}

    if capped:
        emit({"type": "status",
              "message": f"Capped at {MAX_MUTANTS} mutants for this run."})

    # Judge the rule-based mutants right away and stream them, while Nexus proposes smart
    # mutants in parallel; those are added to the run (an "add" event) and judged as they arrive.
    smart_box = {"extra": [], "ms": None}
    smart_thread = None
    if smart and ai.is_enabled() and len(mutants) < MAX_MUTANTS:
        emit({"type": "status", "message": "Asking Nexus for smart mutants (judging the others meanwhile)…"})

        def chat_fn(prompt, step):
            reply, record = ai.chat(prompt, step, group="smart mutants")
            emit({"type": "ai_call", "call": record})
            return reply, record

        if is_py:
            existing = {m["code"] for m in mutants}
        elif language == "rust":
            from blitz import rust_lang
            existing = {n for n in (rust_lang.normalize(m["code"]) if not _has_err(m["code"]) else None for m in mutants) if n}
        else:
            existing = set(js_runtime.normalize_many([m["code"] for m in mutants],
                                                     js_runtime.snippet_filename(language)))
        start_id = max(m["id"] for m in mutants) + 1
        room = MAX_MUTANTS - len(mutants)

        def smart_job():
            t0 = time.perf_counter()
            try:
                extra, _, smart_error = generate_smart_mutants(
                    code, chat_fn, start_id=start_id, existing_codes=existing, lang=lang, security=security)
                smart_box["extra"] = extra[:room]
                if smart_error:
                    emit({"type": "status", "message": smart_error})
                elif extra:
                    emit({"type": "status", "message": f"Nexus proposed {len(extra)} smart mutant(s)."})
            except Exception as exc:  # AI failure must not break the run
                emit({"type": "status", "message": f"Smart mutants unavailable: {exc}"})
            smart_box["ms"] = int((time.perf_counter() - t0) * 1000)

        smart_thread = threading.Thread(target=smart_job, daemon=True)
        smart_thread.start()

    def public(m):
        return {"id": m["id"], "line": m["line"], "before": m["before"], "after": m["after"],
                "smart": m.get("smart", False), "why": m.get("why"), "security": m.get("security", False),
                "kind": m.get("kind"), "impact": m.get("impact")}

    emit({"type": "start", "total": len(mutants), "mutants": [public(m) for m in mutants]})

    started = time.perf_counter()
    judged = []
    judged_lock = threading.Lock()

    def judge(m):
        pytest_status, _ = run_tests(m["code"], tests)
        jm = {**m, "status": _STATUS_MAP[pytest_status]}
        with judged_lock:
            judged.append(jm)
        emit({"type": "mutant", "mutant": jm})

    with ThreadPoolExecutor(max_workers=parallel) as pool:
        futures = [pool.submit(judge, m) for m in mutants]
        if smart_thread is not None:
            smart_thread.join()
            extra = smart_box["extra"]
            if extra:
                mutants.extend(extra)
                emit({"type": "add", "total": len(mutants), "mutants": [public(m) for m in extra]})
                futures += [pool.submit(judge, m) for m in extra]
        for f in futures:
            f.result()
    ms = int((time.perf_counter() - started) * 1000)
    smart_ms = smart_box["ms"]
    judged.sort(key=lambda m: m["id"])

    counted = [m for m in judged if m["status"] != "uncompiled"]   # didn't compile: not counted
    caught = sum(1 for m in counted if m["status"] == "caught")
    summary = {
        "score": round(caught / len(counted) * 100) if counted else 0,
        "total": len(counted),
        "caught": caught,
        "missed": sum(1 for m in counted if m["status"] == "missed"),
        "timeouts": sum(1 for m in counted if m["status"] == "timeout"),
        "uncompiled": len(judged) - len(counted),
        "smart": sum(1 for m in judged if m.get("smart")),
        "mutants": judged,
        "run_ms": ms,
        "smart_ms": smart_ms,
        "language": language,
    }
    if security:
        from blitz.security import security_score
        sc, st, ss = security_score(judged)
        summary.update(security_caught=sc, security_total=st, security_score=ss)
    try:
        stats.record_run(len(judged), ms)
    except OSError:
        pass  # stats are best-effort; never break a run
    emit({"type": "done", **{k: v for k, v in summary.items() if k != "mutants"}})
    return summary


# --- old JSON endpoints (kept working) --------------------------------------

@app.post("/api/run")
def run(request: RunRequest):
    language = resolve_language(request.code, request.tests, request.language)
    error = _syntax_error(request.code, request.tests, language)
    if error:
        return error
    return run_mutation(request.code, request.tests, smart=request.smart, language=language,
                        security=request.security)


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


# --- live demo: bundled TypeScript / Rust examples, allowlisted by id only --------------------
LIVE_RUN_ALLOWLIST = {"checkout": "typescript", "ratelimit": "rust"}   # example id -> language
LIVE_RUN_TIMEOUT_SECONDS = 120


@app.post("/api/live-run")
async def live_run(request: Request):
    """Run one bundled TypeScript or Rust example for the live demo (site/live.html).

    Accepts only `{"example": "<id>"}` with an id from LIVE_RUN_ALLOWLIST: no code, no tests, no
    paths, no commands. Python runs in the browser (Pyodide) and is not served here."""
    from fastapi.responses import JSONResponse
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        return JSONResponse({"error": "Expected JSON: {\"example\": \"<id>\"}."}, status_code=400)
    if not isinstance(body, dict) or set(body) != {"example"} or not isinstance(body["example"], str):
        return JSONResponse({"error": "The live demo accepts only {\"example\": \"<id>\"} — no code, tests, "
                                      "paths or commands."}, status_code=400)
    example_id = body["example"]
    language = LIVE_RUN_ALLOWLIST.get(example_id)
    if language is None:
        return JSONResponse({"error": f"Not an allowlisted example. Allowed: {', '.join(sorted(LIVE_RUN_ALLOWLIST))}."},
                            status_code=400)
    example = next((e for e in get_examples() if e["id"] == example_id), None)
    if example is None or example.get("language") != language:
        return JSONResponse({"error": "The example is not available."}, status_code=404)
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        summary = await run_in_threadpool(lambda: pool.submit(run_mutation, example["code"], example["tests"],
                                                               smart=False, language=language).result(timeout=LIVE_RUN_TIMEOUT_SECONDS))
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"error": f"The {language} run failed or timed out: {type(exc).__name__}: {exc}"},
                            status_code=504)
    finally:
        pool.shutdown(wait=False)
    if not isinstance(summary, dict) or summary.get("error"):
        return JSONResponse({"error": (summary or {}).get("error", "The run failed.")}, status_code=500)
    return {"language": language, "example": example_id,
            "run": {k: v for k, v in summary.items() if k != "mutants"},
            "mutants": summary.get("mutants", [])}


@app.post("/api/run/stream")
def run_stream(request: RunRequest):
    language = resolve_language(request.code, request.tests, request.language)
    error = _syntax_error(request.code, request.tests, language)
    if error:
        error["type"] = "error"
        return _sse_stream(lambda emit: emit(error))
    return _sse_stream(
        lambda emit: run_mutation(request.code, request.tests, on_event=emit, smart=request.smart,
                                  language=language, security=request.security)
    )


@app.post("/api/fix/stream")
def fix_stream(request: FixRequest):
    if not ai.is_enabled():
        message = {"type": "error", "error": ai.MISSING_KEY_MESSAGE}
        return _sse_stream(lambda emit: emit(message))
    language = resolve_language(request.code, request.tests, request.language)
    error = _syntax_error(request.code, request.tests, language)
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
            language=language, security=request.security,
        )

    return _sse_stream(worker)


@app.post("/api/race/stream")
def race_stream(request: FixRequest):
    """⚔️ Race: the swarm (parallel, Nexus Auto) vs one agent making one call at a time."""
    if not ai.is_enabled():
        message = {"type": "error", "error": ai.MISSING_KEY_MESSAGE}
        return _sse_stream(lambda emit: emit(message))
    language = resolve_language(request.code, request.tests, request.language)
    error = _syntax_error(request.code, request.tests, language)
    if error:
        return _sse_stream(lambda emit: emit({**error, "type": "error"}))
    mutant_dicts = [m for m in request.mutants if isinstance(m.get("id"), int)]
    if not mutant_dicts:
        return _sse_stream(lambda emit: emit({"type": "error", "error": "No missed mutants were provided."}))

    def worker(emit):
        fixer.stream_race(request.code, request.tests, mutant_dicts, request.score_before,
                          all_mutants=request.all_mutants, emit=emit,
                          swarm=max(2, request.swarm or fixer.DEFAULT_SWARM), language=language,
                          security=request.security)

    return _sse_stream(worker)


# --- project (repo) mode ---------------------------------------------------------

class ProjectRunRequest(BaseModel):
    security: bool = False
    url: str | None = None
    branch: str | None = None
    subfolder: str | None = None
    upload_id: str | None = None
    smart: bool = False
    max_files: int = 10
    max_mutants: int = 15
    include: list[str] | None = None


class ProjectFixRequest(BaseModel):
    session_id: str
    mutants: list[int] | None = None   # ids of missed mutants to fix (default: all missed)
    swarm: int = fixer.DEFAULT_SWARM
    ultrafast: bool = False


@app.post("/api/project/upload")
async def project_upload(file: UploadFile = File(...)):
    try:
        upload_id = await run_in_threadpool(repo_mode.save_upload, file.file, file.filename)
    except repo_mode.RepoError as exc:
        return {"error": str(exc)}
    return {"upload_id": upload_id}


@app.post("/api/project/stream")
def project_stream(request: ProjectRunRequest):
    def worker(emit):
        tmp = None
        project_obj = None
        try:
            if request.upload_id:
                emit({"type": "status", "message": "Unpacking the upload…"})
                tmp, root = repo_mode.take_upload(request.upload_id, request.subfolder)
            elif request.url:
                emit({"type": "status", "message": f"Cloning {request.url} (shallow)…"})
                t0 = time.perf_counter()
                tmp, root = repo_mode.clone(request.url, request.branch, request.subfolder)
                emit({"type": "status", "message": f"Cloned in {time.perf_counter() - t0:.1f}s"})
            else:
                emit({"type": "error", "error": "Give a GitHub repo URL or upload a .zip."})
                return

            def emit_call(rec):
                emit({"type": "ai_call", "call": rec})

            project_obj = project.open_project(root, include=request.include,
                                          max_files=max(1, min(request.max_files, 20)),
                                          max_mutants_per_file=max(1, min(request.max_mutants, 40)),
                                          emit=emit)
            project_obj.setup()
            t_plan = time.perf_counter()
            project_obj.plan(smart=request.smart and ai.is_enabled(), emit_calls=emit_call,
                             security=request.security)
            smart_ms = int((time.perf_counter() - t_plan) * 1000) if request.smart else None
            if not project_obj.mutants:
                raise project.ProjectError("No mutants could be generated from the selected files.")
            project_obj.file_baselines()
            # run() emits start / mutant / done; tag done with the session id
            session_id = repo_mode.put_session(project_obj, tmp)
            tmp, project_obj_kept = None, project_obj
            project_obj = None

            def tagging_emit(ev):
                if ev["type"] == "done":
                    ev = {**ev, "session_id": session_id, "smart_ms": smart_ms}
                emit(ev)

            project_obj_kept.emit = tagging_emit
            project_obj_kept.run()
            try:
                stats.record_run(len(project_obj_kept.judged), 0)
            except OSError:
                pass
        except (repo_mode.RepoError, project.ProjectError) as exc:
            emit({"type": "error", "error": str(exc)})
        finally:
            if project_obj is not None:
                project_obj.cleanup()
            if tmp is not None:
                shutil.rmtree(tmp, ignore_errors=True)

    return _sse_stream(worker)


@app.post("/api/project/fix/stream")
def project_fix_stream(request: ProjectFixRequest):
    if not ai.is_enabled():
        message = {"type": "error", "error": ai.MISSING_KEY_MESSAGE}
        return _sse_stream(lambda emit: emit(message))
    session = repo_mode.get_session(request.session_id)
    if not session:
        message = {"type": "error", "error": "This project session expired — run it again."}
        return _sse_stream(lambda emit: emit(message))

    def worker(emit):
        session["busy"] = True
        try:
            proj = session["project"]
            proj.emit = emit
            summary = project.fix_project(proj, swarm=request.swarm, ultrafast=request.ultrafast, emit=emit,
                                          mutant_ids=set(request.mutants) if request.mutants else None)
            if summary is None:
                emit({"type": "error", "error": "No missed mutants to fix."})
            else:
                emit({"type": "done", **summary})
        except Exception as exc:  # noqa: BLE001
            emit({"type": "error", "error": f"{type(exc).__name__}: {exc}"})
        finally:
            session["busy"] = False

    return _sse_stream(worker)
