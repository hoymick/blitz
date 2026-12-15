# Blitz — Level 1 task

We're building "Blitz" for a hackathon: a web app that shows how strong a
Python project's tests are, using mutation testing.

Build LEVEL 1 only (no AI calls yet). Keep it simple and working.

## Tech
- Python backend with FastAPI, one HTML page with plain JavaScript (no
  build step). Run with: uvicorn app:app --reload
- Use a requirements.txt and a virtual environment (.venv).

## How it works
1. The page has two text boxes: "Your code" (a Python module) and
   "Your tests" (pytest tests that import from module "code_under_test").
   Add a "Load example" button that fills both boxes with a small
   example (a can_vote(age) function plus a discount function) whose tests
   pass but are weak (e.g. never test the boundary age 18).
2. "Run Blitz" sends both to the backend.
3. The backend creates mutants of the code using Python's ast module:
   flip comparison operators (>= to >, < to <=, == to !=), swap + and -,
   change True/False, change numbers by 1, remove a "not".
   One change per mutant. Record line number, original and mutated line.
4. For the original code and for each mutant: write the code and tests
   into a fresh temporary folder and run pytest in a subprocess with a
   10-second timeout. Run mutants in parallel (up to 8 at once).
5. Rules: if the original code's tests fail, stop and show an error.
   A mutant is "caught" if tests fail, "missed" if tests pass,
   "timeout" if it hangs.
6. The page shows: a score (caught / total, as a percentage), and a grid
   of mutant cards, green for caught, red for missed, each showing the
   line number and the before/after line.

## Also
- Add a README.md with how to run it.
- Add a .gitignore for Python.
- When done, start the server and tell me the URL to open.
- Ask me before installing anything outside the .venv.
