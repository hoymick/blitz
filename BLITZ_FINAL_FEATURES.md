# Blitz — Final hard features
Do these in order without stopping between tasks (only stop for logins/secrets/costs).
Same rules as before: tests + web flow after every part, commit, BUILD_LOG.md, push after
each task, never expose .env. Usage cap: probe first; keep bulk runs at swarm 3.

## 1. JavaScript / TypeScript support (commit per part)
A. Mutation engine for JS/TS: parse with a real parser (e.g. @babel/parser or the
   TypeScript compiler API via a small Node helper `blitz/js/mutate.mjs`), same operator
   set (comparisons, + / -, booleans, numbers ±1, remove `!`, `&&`↔`||`, `===`↔`!==`), plus
   smart mutants via Nexus Auto. Output the same mutant JSON as Python.
B. Runner for Vitest and Jest (detect from package.json), project mode + diff mode, temp
   workspace copies, timeouts, safe env (no secrets).
C. Swarm test writing + two-way verification for JS/TS tests in the project's framework
   and style. Breaking inputs for JS too.
D. Web: language auto-detect; a 5th example "Checkout (TypeScript, Vitest)" with weak
   tests. CLI: `blitz run` works on JS/TS projects. One benchmark on a small popular JS lib
   (pinned commit, real numbers) added to benchmarks/results.md.

## 2. Sandboxed execution (commit: "Sandbox: isolated runs")
- Optional `--sandbox docker` (and auto in the web server when Docker is available): each
  test run executes in a throwaway container: no network, read-only base image, CPU/mem/
  pid limits, tmpfs workspace, non-root user, wall-clock timeout. Fallback to the current
  subprocess runner when Docker isn't available, with a visible "not sandboxed" badge.
- Measure overhead (ms per mutant, sandbox vs not) and report it honestly in the README.

## 3. Speed race mode (commit: "Race: Ultra-fast vs standard")
- In /app add "⚔️ Race" toggle: runs the SAME fix job twice in parallel, left lane forced
  through Nexus Auto (Ultra-fast path), right lane with the swarm forced to 1 sequential
  agent at a time (the "no Ultra-fast, no parallelism" baseline). Big side-by-side timers,
  verified-test counters, final "Blitz was X.Xx faster" from real measurements.
- Record a replay of a race for the live site demo.

## 4. VS Code extension (commit: "VS Code: Blitz extension")
- `editors/vscode/`: TypeScript extension that runs `blitz check --diff HEAD --json` on save
  (debounced) or via command "Blitz: Check this file"; shows missed mutants as diagnostics
  (squiggles on the line, message = before→after + reason), a CodeLens "⚡ Write the missing
  test" that runs `blitz fix` for that mutant and inserts the verified test into the right
  test file; status bar item with the score.
- Package as a .vsix (`npx @vscode/vsce package`), add install steps to README.
- Add a short GIF/screenshot to docs/ if possible (from a real run).

## 5. FINAL
Re-record replays (incl. a race and the TS example), rebuild site/, redeploy Cloudflare
Pages, update README + landing page (JS/TS, sandbox, race, VS Code), push to GitHub.
Print what changed and the measured numbers.
