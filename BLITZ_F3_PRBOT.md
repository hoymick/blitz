# Blitz — Feature: PR bot (GitHub Action) that comments + opens a PR with verified tests

Builds on the CLI + diff mode. Keep everything working; tests + flow before each commit.

## A. GitHub Action (commit: "Action: Blitz on pull requests")
1. Add `action.yml` (composite action) in the repo root so others can use
   `uses: hoymick/blitz@main`. Inputs: `fireworks-api-key` (secret), `min-score`,
   `swarm` (default 3), `smart` (default true), `fix` (default "pr" | "comment" | "off"),
   `max-files`.
2. Steps: setup Python, install Blitz, install the target project, run
   `blitz run --diff ${{ github.event.pull_request.base.sha }} --fix --json blitz.json
   --html blitz-report.html`.
3. Post ONE sticky PR comment (update it on new pushes, find by a hidden marker) with:
   score before→after on changed lines, a table of missed mutants (file:line, before→after,
   plain-English reason), each verified test in a collapsible <details>, the breaking input,
   and a Nexus footer (models used, wall-clock, attempts). Upload blitz-report.html as an
   artifact and link it.
4. If `fix: pr`: push the verified tests to a branch `blitz/tests-for-pr-<n>` and open a
   PR into the contributor's branch titled "Blitz: N verified tests for #<n>". Never push to
   protected branches; skip for forks (comment only).
5. Fail the check if score < min-score (optional).
6. Use GITHUB_TOKEN with minimal permissions (contents: write, pull-requests: write) and
   document them.

## B. Demo repo (commit: "Demo: example PR")
1. Create `examples/demo-project/` (a small realistic Python package — e.g. a shipping-fee
   calculator with weak tests) and `.github/workflows/blitz.yml` that runs the action on PRs
   touching that folder, using secret FIREWORKS_API_KEY.
2. Write in README "Try the PR bot" with the exact steps: add the secret, open a PR that
   changes a line in demo-project, watch the comment + test PR appear.
3. Tell me exactly which repo secret I must add (name only) and where in GitHub settings,
   and prepare a branch with a small change I can open as a demo PR. Do not print or store
   the key anywhere.

## C. Badge (commit: "Badge: Blitz score")
- After a run on main, write `blitz-badge.json` (shields.io endpoint format) and document
  `![Blitz score](https://img.shields.io/endpoint?url=...)` for READMEs. Add the badge to
  Blitz's own README using Blitz's own score on its own code.

## Done
Push to GitHub and tell me the next manual steps (adding the secret, opening the demo PR).
