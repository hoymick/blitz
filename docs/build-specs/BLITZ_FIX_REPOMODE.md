# Blitz — Repo-mode fixes from a real user run (do these FIRST, before anything else queued)

Real run: web Project tab, repo https://github.com/jeffmaine/fastapi-book-project,
"Only files" = `api/routes/*.py`, Max files 3, sandbox = Docker.

## Bug 1 — pytest version conflict breaks the sandbox build (critical)
Sandbox Dockerfile runs `pip install pytest==8.4.2 -r requirements.txt`; the project pins
`pytest==8.3.4` → resolver conflict → build fails. Same risk for any tool Blitz adds.
Fix: install the project's requirements FIRST (as the project specifies), then install
pytest ONLY if it isn't already importable (unpinned, compatible), and the same for any
other helper Blitz needs. Never force a version that conflicts with the project's pins.
Apply the same rule to the non-sandbox venv path. Add a regression test with a
requirements.txt that pins an older pytest.

## Bug 2 — "Only files" glob ignored in web repo mode
`api/routes/*.py` was ignored: detected files were main.py, api/__init__.py, api/router.py,
api/db/__init__.py, api/db/schemas.py (no routes). Fix glob matching (support `**`, paths
relative to repo root / subfolder, and folders without __init__.py). Also skip empty
`__init__.py` files as mutation targets. Show which pattern matched in the UI. Add tests.

## Bug 3 — unhelpful build error
Show the LAST ~20 lines of pip's real output (e.g. "ResolutionImpossible ... pytest==8.3.4")
and a plain-English hint ("Your requirements pin pytest 8.3.4; Blitz will use your version").
If the dependency install fails for another reason (e.g. a package that doesn't build on the
sandbox's Python), retry once with the Python version from the project's config
(runtime.txt / .python-version / pyproject requires-python) if present, else say which
package failed.

## Verify on the real repo
Re-run the same input end to end (sandbox on): baseline passes, routes files mutated, score
shown, "Write missing tests" produces verified tests. Record the real numbers in BUILD_LOG.md
and add the repo (pinned commit) to benchmarks if it works. Commit + push.
