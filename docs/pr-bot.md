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
          min-score: ""      # e.g. "70" to fail the check below 70%
```

The action only uses `GITHUB_TOKEN` with `contents: write` and `pull-requests: write`. It pushes
only to its own `blitz/tests-for-pr-<n>` branch, never to your branch or a protected one. For pull
requests from forks it comments only. The Fireworks key is passed to Blitz alone; the project's
code runs with a stripped environment and never sees the key or the GitHub token.


---
[← Back to the README](../README.md)
