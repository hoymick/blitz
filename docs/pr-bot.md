# The PR bot (GitHub Action)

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
4. Watch the **Blitz** check run. On this repo's PR #1 the comment read *"Score 0% → 100% on 3 mutants in the changed lines"*, with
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
      - uses: actions/checkout@v7
        with: { ref: "${{ github.event.pull_request.head.sha }}", fetch-depth: 0 }
      - uses: hoymick/blitz@main
        with:
          fireworks-api-key: ${{ secrets.FIREWORKS_API_KEY }}
          path: .            # project folder
          swarm: "3"         # AI agents per missed mutant
          fix: pr            # pr | comment | off
          budget-seconds: "120"   # fast path: end-to-end budget; "" or "0" = deeper scan
          min-score: ""      # e.g. "70" to fail the check below 70%
```

### Result statuses (the gate)

The last step reports one of four statuses (output `status`) and only passes a completed score:

| status | when | exit code |
|---|---|---|
| `completed` | a score was produced (and, with `min-score`, it is at least that) | 0 (1 below `min-score`) |
| `incomplete` | the budget ran out before the run finished (tested + deferred counts are reported; verified tests so far are kept) | 0 without `min-score`, **1 with `min-score`** |
| `failed` | Blitz errored (e.g. the baseline tests don't pass) | 1 |
| `no_changes` | no changed source lines to mutate (no eligible changes) | 0 |

With `min-score` set, a failed or incomplete run never passes as a completed score check. The
sticky comment says which case happened (an incomplete run shows "Tested X mutants, deferred Y",
the verified tests so far, and the deferred bugs), and the `blitz-report` artifact is uploaded
either way.

### Fast path and deeper scan

`budget-seconds` (default **120**) is an end-to-end budget for the fast PR path: project setup,
baseline tests, mutation and the AI fix all count against it. The fast path is a **hybrid**:

1. **One-shot regression pass first.** Right after the mutants are planned, one Nexus Auto call
   gets the changed source file, the existing tests for it and the PR/commit title, and writes one
   test file. It runs in the background while the mutants are judged. The test is published the
   moment it is verified: it passes on the original code and fails on at least one mutant of the
   changed lines (the same two-way rule as a swarm test).
2. **Swarm concurrently.** The swarm lanes write tests for the missed mutants in parallel; the
   first verified candidate per bug wins and is emitted immediately; equivalence checks are skipped.
   In fast mode a candidate is verified on its own test file (it must pass on the original code and
   fail on the mutant), instead of re-running the whole existing suite twice per candidate.
3. **Dedupe.** A verified test with the same body (imports and assertions, ignoring the test name
   and docstring) as an earlier one is marked `duplicate` and counted once (`duplicates_removed`).
4. **No-mutant fallback.** If the changed lines produce no mutants at all (rule-based or AI), Blitz
   falls back to mutating the whole changed files (`diff_fallback`) instead of failing.

When the budget runs out the run stops starting new work, keeps every verified test already
produced, and reports `incomplete` with the tested and deferred counts.

For the deeper scan set `budget-seconds: ""` (or `"0"`): no end-to-end budget, every missed bug
gets all swarm lanes, equivalence checks run, and the score is re-measured.

### Confirmed on PR #1 (run 50189075195, 2026-12-18 — latest)

Same demo PR, merged up to the current `main`:

- **Gate:** `status=completed`; job success.
- **Result:** `Score 0% → 100%` on 9 mutants in the changed lines, **10 verified tests**,
  **first verified test at 1.6 s**, complete run **59.4 s** (the CLI summary prints both times).
- **Comment + artifact:** sticky comment updated in place
  (https://github.com/hoymick/blitz/pull/1#issuecomment-7740245170); `blitz-report` artifact
  uploaded (3,365 bytes).
- **Follow-up PR: still blocked by the repository setting** — the open-pr step logs
  `::warning GitHub Actions is not permitted to create pull requests in this repo: enable
  Settings → Actions → General → 'Allow GitHub Actions to create and approve pull requests'`
  (`can_approve_pull_request_reviews: false`). **Unverified** until that setting is enabled. The
  action now creates the follow-up as a **draft** PR (a human reviews and merges it), so once the
  setting is on, the same run opens `Blitz: N verified tests for #1` as a draft containing the
  generated tests.

### Earlier run on PR #1 (run 50037235591, 2026-12-17)

The demo PR (`demo/blitz-pr-bot`, merged up to this commit) ran the action with the default fast
path (`--budget-seconds 120 --fast`):

- **Gate:** `status=completed` — `::notice title=Blitz (completed)::Blitz: score 0% on the changed
  lines — completed.` (job success, 39 s end to end).
- **Result:** `Score 0% → 100%` on 9 mutants on the changed lines, 9 verified tests, swarm fan-out
  9.8 s of wall-clock; the sticky comment was updated in place and the `blitz-report` artifact
  (3,184 bytes) was uploaded.
- **Follow-up PR: blocked by repository permissions.** The open-pr step logged
  `::warning GitHub Actions is not permitted to create pull requests in this repo: enable
  Settings → Actions → General → 'Allow GitHub Actions to create and approve pull requests'`
  (the repo's `actions/permissions/workflow` has `can_approve_pull_request_reviews: false`). No
  second PR was opened; the verified tests are in the sticky comment and the artifact, and the
  job still passes.

Measured on 10 real historical bug-fix commits (more-itertools, toolz, boltons), same model and
input scope: [benchmarks/regressions.md](../benchmarks/regressions.md) (raw JSON:
[benchmarks/regressions_results.json](../benchmarks/regressions_results.json)).

The action only uses `GITHUB_TOKEN` with `contents: write` and `pull-requests: write`. It pushes
only to its own `blitz/tests-for-pr-<n>` branch, never to your branch or a protected one. For pull
requests from forks it comments only. The Fireworks key is passed to Blitz alone; the project's
code runs with a stripped environment and never sees the key or the GitHub token.


---
[← Back to the README](../README.md)
