# Blitz for VS Code

See the bugs your tests would miss while you code, and get a **verified** test for each with one
click. Works for Python (pytest) and TypeScript/JavaScript (Vitest, Jest).

- **On save** (debounced): runs `blitz check --diff HEAD --json`, so only the lines you changed are
  checked. Each planted bug your tests don't catch becomes a warning squiggle on the exact
  token, e.g. *"Your tests still pass if this line reads `if (weightKg >= 20)`…"*.
- **Blitz: Check this file**: checks the whole file (`blitz check --include <file>`).
- **⚡ Write the missing test** (a CodeLens above each flagged line): runs `blitz fix` for that line
  only. The AI swarm writes candidates, Blitz keeps one that passes on your code and fails on the
  bug, writes it into the right test file, opens it, and the squiggles go away.
- **Status bar**: the mutation score, e.g. `Blitz 46%`.

## Setup

1. Install the CLI: `pip install blitz-tests` (or use this repo's `.venv/bin/blitz`).
2. Set `blitz.command` to its path if it isn't on `PATH`.
3. Set `FIREWORKS_API_KEY` in your environment, the project's `.env`, or `~/.blitz/.env`. The key
   is only needed to write tests; checks work without it.

Settings: `blitz.command`, `blitz.checkOnSave` (true), `blitz.debounceMs` (1500), `blitz.swarm`
(3), `blitz.sandbox` (`off` / `auto` / `docker`: run tests in throwaway containers).
