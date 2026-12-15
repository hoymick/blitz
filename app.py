"""Blitz backend: mutation-testing API plus the single-page frontend."""

import ast
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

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


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


@app.post("/api/run")
def run(request: RunRequest):
    try:
        ast.parse(request.code)
    except SyntaxError as exc:
        return {"error": f"Your code is not valid Python: {exc}"}
    try:
        ast.parse(request.tests)
    except SyntaxError as exc:
        return {"error": f"Your tests are not valid Python: {exc}"}

    mutants, _ = generate_mutants(request.code)
    if not mutants:
        return {"error": "No mutants could be generated from your code."}

    original_status = run_pytest(request.code, request.tests)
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
        pytest_status = run_pytest(mutant["code"], request.tests)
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
