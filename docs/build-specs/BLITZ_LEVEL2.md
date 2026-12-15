# Blitz — Level 2 task: AI writes the missing tests (via Fireworks Nexus Auto)

Level 1 works (mutants, pytest runs, score, grid). Now add AI, keeping Level 1 working.
First commit the current Level 1 work to git with message "Level 1: mutation engine + UI".

## AI client (runtime use of Nexus)
- New file `ai.py`. Use the `openai` Python package (add to requirements.txt, install in .venv).
- base_url = "https://api.fireworks.ai/inference/v1", api_key from env var FIREWORKS_API_KEY,
  model = "auto" (Fireworks Nexus Auto picks the model per call).
- Load env vars from a `.env` file with python-dotenv (add to requirements). Add `.env` to .gitignore
  and create `.env.example` containing `FIREWORKS_API_KEY=`.
- Every AI call records: step name, the `model` field returned in the response (the model Nexus
  actually used), duration in ms, and token usage. Return these with the result.
- If FIREWORKS_API_KEY is missing, the app still runs Level 1 and shows a clear message
  "Add FIREWORKS_API_KEY to .env to enable AI test writing".

## What the AI does
1. For each MISSED mutant, in parallel (up to 8 at once), ask the model to write ONE new pytest
   test function that passes on the original code and fails on that mutant. Give it: the original
   code, the existing tests, and the mutated line (before/after, line number). Ask for only a
   Python code block containing one test function named `test_blitz_<id>` that imports from
   `code_under_test`. Strip markdown fences from the reply.
2. Verify each generated test with the existing runner:
   - existing tests + new test must PASS on the original code, and
   - existing tests + new test must FAIL on that mutant.
   If verification fails, retry once with the error output included. Max 2 attempts.
3. Also ask the model (same call is fine) for a one-sentence plain-English reason the original
   tests missed this bug, e.g. "Your tests never check the exact boundary age of 18."
4. Keep only verified tests. Then re-run ALL mutants with existing tests + all verified tests and
   compute the new score.

## API
- `POST /api/run` keeps working as in Level 1 (fast results first).
- New `POST /api/fix` takes code, tests, and the missed mutants; returns: per-mutant
  {id, verified: true/false, test_code, reason, attempts, model_used, ms}, the combined new
  test file text, `score_before`, `score_after`, and a list of all AI calls
  (step, model, ms, tokens) plus total time.

## UI
- After a run with missed mutants, show a button "⚡ Write missing tests".
- While working, show each missed card switching to "writing test…" then "verified ✅" or
  "couldn't verify".
- Each verified card shows the reason sentence and the generated test (copy button).
- Big result line: "Score 75% → 100%".
- A "Nexus panel" at the bottom: a table of AI calls with step, model used, time (ms), and total
  time; label it "Powered by Fireworks Nexus Auto".
- A "Copy all new tests" button.

## Done when
- With a valid key in .env, Load example → Run Blitz → Write missing tests turns the 2 missed
  boundary mutants into verified tests and the score goes to 100%.
- Commit with message "Level 2: AI test writing via Nexus Auto".
- Restart the server and tell me the URL.
