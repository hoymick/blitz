"""Blitz backend: mutation-testing API plus the single-page frontend."""

import ast
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

import ai
import fixer
from mutator import generate_mutants
from runner import run_pytest

app = FastAPI(title="Blitz")

MAX_PARALLEL_MUTANTS = 8
ROOT = Path(__file__).resolve().parent

# run_pytest status -> mutant status
_STATUS_MAP = {"fail": "caught", "pass": "missed", "timeout": "timeout"}


class RunRequest(BaseModel):
    code: str
    tests: str


class FixRequest(BaseModel):
    code: str
    tests: str
    mutants: list[dict]  # the missed mutants from the run
    score_before: int | None = None


def _syntax_error(code, tests):
    for label, text in (("code", code), ("tests", tests)):
        try:
            ast.parse(text)
        except SyntaxError as exc:
            return {"error": f"Your {label} {'is' if label == 'code' else 'are'} not valid Python: {exc}"}
    return None


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/api/ai-status")
def ai_status():
    return {"enabled": ai.is_enabled(), "message": None if ai.is_enabled() else ai.MISSING_KEY_MESSAGE}


@app.post("/api/run")
def run(request: RunRequest):
    error = _syntax_error(request.code, request.tests)
    if error:
        return error

    mutants, _ = generate_mutants(request.code)
    if not mutants:
        return {"error": "No mutants could be generated from your code."}

    original_status, _ = run_pytest(request.code, request.tests)
    if original_status == "timeout":
        return {
            "error": "Your tests timed out (over 10 seconds) on the original "
            "code. Blitz only works when the tests pass."
        }
    if original_status == "fail":
        return {
            "error": "Your tests fail on the original code. Fix the tests "
            "first, then run Blitz again."
        }

    def judge(mutant):
        pytest_status, _ = run_pytest(mutant["code"], request.tests)
        return {**mutant, "status": _STATUS_MAP[pytest_status]}

    with ThreadPoolExecutor(max_workers=MAX_PARALLEL_MUTANTS) as pool:
        judged = list(pool.map(judge, mutants))

    caught = sum(1 for m in judged if m["status"] == "caught")
    score = round(caught / len(judged) * 100)

    return {
        "score": score,
        "total": len(judged),
        "caught": caught,
        "missed": sum(1 for m in judged if m["status"] == "missed"),
        "timeouts": sum(1 for m in judged if m["status"] == "timeout"),
        "mutants": judged,
    }


@app.post("/api/fix")
def fix(request: FixRequest):
    if not ai.is_enabled():
        return {"error": ai.MISSING_KEY_MESSAGE}
    error = _syntax_error(request.code, request.tests)
    if error:
        return error

    missed_ids = [m["id"] for m in request.mutants if isinstance(m.get("id"), int)]
    if not missed_ids:
        return {"error": "No missed mutants were provided."}

    job_id = fixer.start_fix_job(
        request.code, request.tests, missed_ids, request.score_before
    )
    return {"job_id": job_id}


@app.get("/api/fix/{job_id}")
def fix_status(job_id: str):
    job = fixer.get_job(job_id)
    if job is None:
        return {"error": "Unknown fix job."}
    return job
