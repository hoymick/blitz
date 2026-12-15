# ⚡ Blitz

Blitz shows how strong a Python project's tests are, using mutation
testing. You paste a Python module and some pytest tests; Blitz generates
mutants of your code (small, single changes like flipping `>=` to `>` or
swapping `+` for `-`), runs your tests against each mutant, and scores how
many your tests catch. A mutant your tests still pass on is a hole in your
test suite.

This is Level 1: no AI calls, just FastAPI + one HTML page.

## Run it

You need Python 3.9+.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app:app --reload
```

Then open http://127.0.0.1:8000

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
