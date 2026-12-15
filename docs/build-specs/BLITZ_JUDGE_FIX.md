# Blitz — Judge feedback + Security mode
An independent review ranked Blitz #1 of 17 public entries but flagged: agent-spec files
in the repo root / everything in one day, demo is replay-only, Python only (JS in progress),
some feature sprawl vs a clear user story, and a possibly stale 28% badge. Reported
(unconfirmed) Indie weights: user value 40%, technical execution 30%, originality/ambition 30%.
Do the parts in order; same rules as before (tests + web flow after every part, commit,
BUILD_LOG.md, push, never expose .env, probe the usage cap before AI-heavy steps).

## 1. Security mode (commit per sub-part)
A. Security mutation operators (Python AST + JS helper where supported), tagged "🛡 security":
   - remove/neutralise an authorization or permission check (e.g. `if not user.is_admin:
     raise ...` → deleted; `if owner_id != user.id` check removed),
   - drop input validation (raise/return guarding negative, zero, empty, too-large values),
   - money rules: rounding mode changed, refund/withdraw limit check removed, fee sign flipped,
     idempotency / "already processed" check removed (double charge),
   - lockout/rate-limit counter check removed,
   - secret/token written into a log/exception message.
   Smart-mutant prompt gets a "security" angle that proposes realistic security bugs for the
   given code. Keep everything AST-real: each mutant must parse and be a single change.
B. UI + CLI: a "🛡 Security" toggle / `--security`; a separate Security score; security cards
   labelled with impact in plain English ("anyone could refund an order twice").
C. A new example "Wallet & refunds (fintech)": deposit, withdraw, refund with a refund ≤ paid
   rule, an idempotency key, an admin-only reversal, a login lockout after 5 tries; tests that
   pass but miss the security cases. Verify: several security mutants survive, swarm writes
   verified security tests, score rises. Record its replay.

## 2. User value, front and centre (commit: "Story: who it helps")
- Primary persona on the landing hero + README top: "Teams shipping code written by AI
  coding agents — your agent says the tests pass; Blitz proves whether they'd catch a bug."
- "Time saved" panel after every fix run, from REAL measurements only: tests written &
  verified, mutants checked, wall-clock. Any human-time comparison must be clearly labelled as
  an estimate with its assumption shown (e.g. "assumes ~5 min to write and check one test by
  hand — edit"). Never present estimates as measurements.
- A 3-line "Why it matters" block: AI writes more code than people can review; passing tests
  ≠ protective tests; Blitz shows the difference in seconds.
- Trim/merge anything that distracts from that story on the landing page (keep features, but
  group them under the user's workflow: Check → Fix → Guard every PR → Inside your agent).

## 3. Live "Try it" on the static site (commit: "Live: try it in your browser")
- No server, no shared key, no cost to us: run the mutation engine + the user's pytest tests
  IN THE BROWSER with Pyodide (load pytest via micropip). Small snippets only (size limits,
  timeouts via a Web Worker that can be terminated).
- AI steps (smart mutants, swarm) are optional "bring your own Fireworks key": the key is kept
  only in memory in the page and sent directly to the Fireworks API. First check whether the
  Fireworks API allows browser (CORS) requests; if it doesn't, ship the live mode without AI
  and say so clearly in the UI ("AI steps run in the CLI / local app").
- Clear labels everywhere: "Live in your browser" vs "Replay of a recorded run".

## 4. Repo tidy + honest build story (commit: "Docs: how it was built")
- Move all BLITZ_*.md task specs into docs/build-specs/ (keep history), and add
  docs/HOW_IT_WAS_BUILT.md: built with Claude Code routed through Fireworks Nexus Auto, task
  specs written by the builder with AI assistance, measured outcomes, what was hard, honest
  limitations. Link from README. (The rules require disclosing material AI assistance.)
- Keep BUILD_LOG.md.

## 5. Badge check (commit if changed)
- Make sure blitz-badge.json and README show the current measured self-score (dogfood said
  47% → 86%); re-measure if anything changed and update with the real number.

## 6. FINAL
Re-record replays (incl. the fintech example), rebuild site/, redeploy Cloudflare Pages,
update README, push. Print what changed + measured numbers.

## 7. Demo speed (from a live check of the deployed replay)
- On the live replay of "Voting age", nothing is judged for ~20s (smart-mutant call 13.1s,
  recorded in the sandbox) — a judge may think it's stuck. Fix: in the run flow, start judging
  the AST mutants immediately and stream them, while the smart-mutant call runs in parallel;
  AI mutants are added when they arrive. Re-record replays with this (sandbox on is fine,
  but if sandbox startup dominates, record the demo replays with `--sandbox off` and label
  them honestly "recorded without the sandbox").
- Make sure `?race=1` (or the documented param) actually opens a race replay on the live site,
  and link to it from the landing page ("⚔️ Watch the race").

## 8. Clearer unsupported-repo message (found in a real user run)
- Web Project mode on a Gno/Go repo (github.com/hoymick/Uhodl) said only "No test files found
  (looked for test_*.py / *_test.py)". Make project detection try BOTH Python and JS/TS in web
  repo mode, and when neither is found say: "No supported tests found. Blitz supports Python
  (pytest) and JavaScript/TypeScript (Vitest, Jest). Detected: <main languages by file count>."
  Add a test.
