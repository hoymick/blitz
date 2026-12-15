# ⚡ Blitz

[![Blitz score](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/hoymick/blitz/main/blitz-badge.json)](#badge-blitz-on-itself)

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

## Use it on a real project (CLI)

```bash
.venv/bin/pip install -e .                    # installs the `blitz` command (into the venv)

blitz run path/to/project                     # judge the tests: score + missed mutants
blitz run . --diff origin/main                # only lines changed vs a git ref (what the PR bot uses)
blitz run . --fix --swarm 5 --html report.html --json blitz.json
blitz fix . --yes                             # run + write the verified tests into tests/test_blitz_<module>.py
blitz run . --min-score 70                    # exit 1 below 70% (CI gate)
blitz serve                                   # the web UI on http://127.0.0.1:8000/app
```

How project mode works:
1. **Detect.** Blitz finds source files (`src/` or flat layout), test files (pytest `testpaths` if
   set), configs and `conftest.py`.
2. **Set up an isolated venv.** It creates one per project, cached in `~/.blitz/venvs` by a hash of
   the dependency spec, and installs the dependencies and pytest. Your project itself is put on
   `PYTHONPATH` from a temp workspace copy, so mutated copies always shadow it.
3. **Run a baseline.** The suite must pass before mutation; otherwise Blitz stops with the pytest
   output.
4. **Mutate per file.** Each mutant runs only the tests that import its module (static import scan),
   in parallel worker copies, one per CPU (up to 8).
5. **Same AI pipeline as the web app.** Smart mutants, the swarm, two-way verification, equivalence
   checks and breaking inputs all work as they do in the web UI. Verified tests are written in your
   project's style to `tests/test_blitz_<module>.py`.

Limits: `--max-files` (default 20), `--max-mutants` per file (default 40, sampled evenly), `--budget`
seconds. The CLI reads `FIREWORKS_API_KEY` from the environment or from a `.env` in the current
folder. In the web app, the **Project** tab does the same for a public GitHub URL or an uploaded `.zip`.

**Benchmarks on real projects** (boltons, toolz, more-itertools; pinned commits, every number
measured): see [`benchmarks/results.md`](benchmarks/results.md). Reproduce with
`.venv/bin/python benchmarks/run_benchmarks.py`.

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

## Try the PR bot

Blitz ships as a GitHub Action. On every pull request it mutation-tests **only the lines the PR
changes**, posts one sticky comment (updated on each push), and opens a second PR with tests that
are verified to catch the bugs the existing tests miss.

This repo uses it on `examples/demo-project/` (a small shipping-fee calculator with weak tests):

1. **Add the secret:** *Settings → Secrets and variables → Actions → New repository secret*,
   name **`FIREWORKS_API_KEY`**, value = your Fireworks key.
2. **Allow the bot to open PRs:** *Settings → Actions → General → Workflow permissions →*
   tick **"Allow GitHub Actions to create and approve pull requests"**.
3. **Open a PR that changes a line in `examples/demo-project/src/shipfast/fees.py`**, e.g. from the
   prepared branch `demo/blitz-pr-bot`:
   *Pull requests → New pull request → base: `main`, compare: `demo/blitz-pr-bot` → Create*.
4. Watch the **Blitz** check run. You get a comment like *"Score 0% → 80% · adjusted 100%"* with
   the missed mutants, each verified test and its breaking input, and a PR
   `Blitz: N verified tests for #<n>` into your branch.

Use it in your own repo (`.github/workflows/blitz.yml`):

```yaml
on: pull_request
permissions:
  contents: write        # push the blitz/tests-for-pr-<n> branch
  pull-requests: write   # sticky comment + test PR
jobs:
  blitz:
    if: ${{ !startsWith(github.head_ref, 'blitz/') }}
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { ref: "${{ github.event.pull_request.head.sha }}", fetch-depth: 0 }
      - uses: hoymick/blitz@main
        with:
          fireworks-api-key: ${{ secrets.FIREWORKS_API_KEY }}
          path: .            # project folder
          swarm: "3"         # AI agents per missed mutant
          fix: pr            # pr | comment | off
          min-score: ""      # e.g. "70" to fail the check below 70%
```

The action only uses `GITHUB_TOKEN` with `contents: write` and `pull-requests: write`. It pushes
only to its own `blitz/tests-for-pr-<n>` branch, never to your branch or a protected one. For pull
requests from forks it comments only. The Fireworks key is passed to Blitz alone; the project's
code runs with a stripped environment and never sees the key or the GitHub token.

## Badge: Blitz on itself

The badge at the top is Blitz's mutation score on its own non-AI core (`blitz/mutator.py`,
`blitz/smart_mutants.py`, `blitz/stats.py`, `blitz/badge.py`; plain AST mutants, no AI), measured on
2026-12-15. It is low on purpose. We publish the real number: `mutator.py` scores 9/12, but
`smart_mutants.py` (0/26) only runs against the live API, and the badge/stats tests are thin.
Make one for your own project:

```bash
blitz run . --json blitz.json && blitz badge blitz.json --out blitz-badge.json   # commit it, then:
# ![Blitz score](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/OWNER/REPO/main/blitz-badge.json)
```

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
