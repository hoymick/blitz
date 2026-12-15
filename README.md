# ⚡ Blitz

Blitz shows how strong a Python project's tests are, using mutation
testing. You paste a Python module and some pytest tests; Blitz generates
mutants of your code (small, single changes like flipping `>=` to `>` or
swapping `+` for `-`), runs your tests against each mutant, and scores how
many your tests catch. A mutant your tests still pass on is a hole in your
test suite.

Then Blitz can fix the holes: with a Fireworks API key, **⚡ Write missing
tests** asks Fireworks Nexus Auto to write one new test per missed mutant,
verifies each test against the original code and the mutant, and re-scores.

## Run it

You need Python 3.9+.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env      # then put your Fireworks key in .env
.venv/bin/uvicorn app:app --reload
```

Then open http://127.0.0.1:8000

AI test writing needs `FIREWORKS_API_KEY` in `.env`. Without it everything
else still works; the page shows "Add FIREWORKS_API_KEY to .env to enable
AI test writing". Restart the server after creating or changing `.env`.

## Use it

1. Click **Load example** to get a small module (`can_vote`, `discount`)
   plus tests that pass but are weak — they never check the boundary age
   18, so boundary-breaking mutants survive.
2. Or paste your own code and tests. Tests must import from the module
   name `code_under_test`.
3. Click **Run Blitz**. You get:
   - a score: caught mutants ÷ total, as a percentage
   - a card per mutant — green if your tests caught it, red if they
     missed it, yellow if it timed out — with the line number and the
     before/after line.
4. If any mutants were missed, click **⚡ Write missing tests**. Each red
   card shows "writing test…" while the AI works, then "verified ✅" with
   a one-sentence reason and the new test (copyable), or "couldn't
   verify". The big line shows the score change, e.g. `Score 75% → 100%`.
   **Copy all new tests** copies your existing tests plus the verified
   ones. The **Nexus panel** at the bottom lists every AI call — step,
   model Nexus chose, time in ms, tokens — and the total time.

## How it works

- `mutator.py` parses your code with Python's `ast` module and generates
  one mutant per change: flipped comparison operators (`>=`↔`>`,
  `<`↔`<=`, `==`↔`!=`), `+`↔`-`, `True`↔`False`, integer constants
  bumped by 1, and removed `not`s.
- `runner.py` writes the code and tests into a fresh temp folder and runs
  `pytest` in a subprocess with a 10-second timeout.
- `app.py` runs the original code's tests first; if they fail (or hang)
  it stops with an error. Otherwise it judges the mutants in parallel, up
  to 8 at a time. A mutant is **caught** if tests fail, **missed** if
  tests pass, **timeout** if it hangs.
- `ai.py` talks to Fireworks Nexus Auto through the `openai` package
  (`base_url=https://api.fireworks.ai/inference/v1`, `model="auto"`) and
  records step, the model Nexus actually used, ms and token usage per
  call.
- `fixer.py` runs a fix job in the background: for each missed mutant (up
  to 8 at a time) it asks for one test named `test_blitz_<id>` plus a
  one-sentence reason. Each test is verified — existing tests + new test
  must pass on the original code and fail on the mutant — with one retry
  (max 2 attempts) that feeds the failure back to the model. Verified
  tests are combined with your existing tests and every mutant is re-run
  to compute the new score.

## API

- `POST /api/run` — `{code, tests}` → score, counts and the mutant list.
- `POST /api/fix` — `{code, tests, mutants, score_before}` → `{job_id}`.
  A job runs in the background so the UI can show per-mutant progress.
- `GET /api/fix/{job_id}` — job state while running (`done: false`, plus
  per-mutant `states` and AI calls so far), then the full result: per-mutant
  `{id, verified, test_code, reason, attempts, model_used, ms}`, the
  combined `new_tests_text`, `score_before`, `score_after`, `ai_calls`
  (step, model, ms, tokens) and `total_ms`.
- `GET /api/ai-status` — whether a Fireworks key is configured.
