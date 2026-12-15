# ⚡ Blitz

**Hundreds of bug checks in seconds.**

Blitz shows how strong a Python project's tests really are, and then writes
the tests that are missing. It plants small bugs in your code on purpose
(mutation testing), runs your tests against each one, and shows you exactly
which bugs got past them. Fireworks Nexus Auto then writes a new test for each
bug that got through, and Blitz verifies every one of those tests before it
reaches you.

## Live demo

**https://blitz-tests.pages.dev** — no install needed. The demo replays four
real Blitz runs recorded with Fireworks Nexus Auto, at their original timing
(mutants, live activity, Nexus calls and the score going to 100%). It is a
static site with no backend, so the demo doesn't run any code.

### Run it yourself

```bash
git clone https://github.com/hoymick/blitz && cd blitz
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # add FIREWORKS_API_KEY=... to enable the AI steps
.venv/bin/uvicorn app:app --reload
```

Then open http://127.0.0.1:8000/app and click **Run Blitz**. Without a key,
everything except the AI steps still works.

## The problem

AI now writes code faster than anyone can write tests for it. Test suites go
green while hiding real gaps: the boundary age of 18 that's never checked, the
coupon branch that never runs, the exact-balance withdrawal nobody tried.
Coverage numbers miss this, because a line can run without any test checking
what it does. Mutation testing finds these gaps by asking: *if this line were
wrong, would any test notice?*

## How it works

```
 Your code + your tests
          │
          ▼
 ┌─────────────────────┐      ┌──────────────────────────────┐
 │ AST mutator         │      │ 🧠 Smart mutants (Nexus Auto)│
 │ >= ↔ >, + ↔ -, ...  │      │ realistic bugs: off-by-one,  │
 │ one change/mutant   │      │ wrong variable, swapped args │
 └─────────┬───────────┘      └──────────────┬───────────────┘
           └───────────────┬─────────────────┘
                           ▼
          pytest per mutant, in a fresh temp dir,
          10 s timeout, 8 in parallel, streamed live (SSE)
                           │
              caught ✅ / missed ❌ / timeout ⏱
                           │
                           ▼  "⚡ Write missing tests"
          Nexus Auto writes one test per missed mutant
          (8 calls in parallel), plus a one-line reason
                           │
                           ▼
          Verify: passes on original AND fails on mutant
          (1 retry with pytest output fed back)
                           │
                           ▼
          Re-run every mutant with the new tests → new score
          Score 45% → 100%
```

## How Nexus Auto is used at runtime

Every AI call goes through Fireworks with `model="auto"`
(`base_url=https://api.fireworks.ai/inference/v1`, via the `openai` package).
Nexus Auto picks the model for each call, and Blitz records the model it
actually used from the response.

| Step | What's asked | Calls |
|---|---|---|
| `smart mutants` | up to 6 realistic bugs as strict JSON `[{line, before, after, why}]` | 1 per run |
| `write test for mutant #N (attempt K)` | one `test_blitz_N` function + a reason sentence | 1–2 per missed mutant, **8 in parallel** |

- **Different models per step.** In our runs Nexus routed calls to Ultra-fast
  models such as `deepseek-v4p1-flash-…-ultrafast` and to `glm-5p3`, sometimes
  both within one fix job.
- **Parallel calls.** Fix calls run 8 at a time, so the fix time shown is
  wall-clock time, not the sum of the calls. In one run, 11 tests took 19.6s
  of wall-clock time.
- **The Nexus panel** lists every call with its step, model, ms, tokens,
  output tokens/second (Ultra-fast calls reached several hundred tok/s), a
  per-call time bar, and the total time.

## Run it

You need Python 3.10+.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env            # then add your key (see below)
.venv/bin/uvicorn app:app --reload
```

Open **http://127.0.0.1:8000** for the landing page, or go straight to the
workspace at **http://127.0.0.1:8000/app**. Pick an example and click
**Run Blitz**. `/app?example=bank` (or `cart`, `password`, `vote`) opens with
that example already loaded.

The landing page's "By the numbers" figures come from a local `stats.json`
(gitignored). It is updated after every run and fix, and shows "—" until the
first run. Delete it to reset the totals.

### Setting `FIREWORKS_API_KEY`

Put your Fireworks key in `.env`:

```
FIREWORKS_API_KEY=fw_...
```

Restart the server after changing it. `.env` is gitignored. Without a key,
Blitz still runs plain mutation testing. The page shows "Add
FIREWORKS_API_KEY to .env to enable AI test writing", and the smart mutants
and test writing are hidden.

### Run Blitz's own tests

```bash
.venv/bin/pytest tests
```

These cover the mutator (each operator), the runner (pass/fail/timeout,
isolation), the fixer's verification logic (with a stubbed AI client, so no
network is used), and the API limits.

## Examples

The picker has four demos. Each has tests that pass but are weak in a
realistic way:

- **Shopping cart** (default): only one happy-path cart is tested. The
  discount threshold, coupon, free-shipping boundary and tax rounding are
  never checked.
- **Voting age**: the boundary age 18 and the student discount are never
  checked.
- **Password checker**: tests use one strong and one obviously weak
  password, so the length limits, digit, uppercase and common-password
  rules are never checked one at a time.
- **Bank account**: the exact-balance and exact-daily-limit cases are never
  tested.

## Screenshots

The landing page:

![Blitz landing page](docs/landing-hero.png)

The workspace after an AI fix run: score 50% → 100%, fixed mutants in purple,
the highlighted line in the editor, and the live activity log:

![Blitz workspace after a fix run](docs/app-after-fix.png)

The Nexus panel: every call with the model Nexus picked, ms, tokens,
tokens/second, and a thin time bar:

![Blitz Nexus panel](docs/nexus-panel.png)

## Static demo site

`site/` is the deployable static build (used by the live demo):

```bash
.venv/bin/uvicorn app:app --port 8000        # the demo records from the real app
.venv/bin/python scripts/record_replays.py   # real runs -> site/replays/*.json
.venv/bin/python scripts/build_site.py       # -> site/index.html, demo.html, ...
npx wrangler pages deploy site --project-name blitz-tests
```

`demo.html` replays the recordings through the same UI code as `/app`; it
never calls a backend. Re-record after changing examples or the UI.

## API

- `POST /api/run/stream` (SSE): `{code, tests, smart}` → `start`, `mutant`,
  `ai_call`, `status`, `done` events
- `POST /api/fix/stream` (SSE): `{code, tests, mutants, score_before,
  all_mutants}` → `state` (writing/verifying), `ai_call`, `result`, `done`
- `POST /api/run`, `POST /api/fix` + `GET /api/fix/{job_id}`: the original
  JSON endpoints, still supported
- `GET /api/examples`, `GET /api/ai-status`
- `GET /api/stats`: real local totals (`mutants_tested`, `tests_verified`,
  `avg_run_seconds`; `null` before the first run)
- Pages: `/` is the landing page, `/app` is the workspace. Shared styles are in
  `static/blitz.css`.

## Limitations

- **It runs your code locally.** Every mutant runs as real Python in a
  subprocess, in a temp dir with a 10s timeout, but it is **not sandboxed**.
  Only use code you trust.
- Code and tests together are limited to 50 KB, and each run to 60 mutants.
- It handles a single module only. Tests must import from `code_under_test`.
- The AST mutation operators are deliberately simple. Some mutants are
  "equivalent" (they behave the same as the original), and no test can
  catch those.
- AI output varies from run to run. Smart mutants and generated tests can
  differ each time, but Blitz only keeps tests that pass verification.
- Fix jobs for the JSON API are kept in memory and are lost on restart.

---

Built during the Fireworks Ultra-fast Buildathon (Dec 14–20, 2026) with
Claude Code routed through Fireworks Nexus.
