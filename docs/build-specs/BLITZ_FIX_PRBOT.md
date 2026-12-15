# Blitz — PR bot robustness fix (from the first real run, PR #1, run 49531760275)

Real result: Blitz ran fine (0% → 100%, 4 verified tests) but the job failed at
`python -m blitz.github open-pr` with 403 "GitHub Actions is not permitted to create or
approve pull requests" (repo setting), and the sticky comment was never posted.

Fix (commit: "Action: comment first, PR creation non-fatal"):
1. Post/update the sticky PR comment BEFORE trying to open the test PR.
2. If opening the PR fails with 403 (that message) or any API error: do NOT fail the job;
   instead add a section to the comment: "Couldn't open a PR with these tests: enable
   Settings → Actions → General → 'Allow GitHub Actions to create and approve pull
   requests'. The tests are in the comment above and in the blitz-report artifact."
   and print a clear ::warning:: annotation.
3. Only `min-score` decides pass/fail of the check.
4. Silence the setuptools warning: include `blitz.static` (and any data dirs) explicitly as
   package data in pyproject.toml.
5. Bump actions/checkout, setup-python, upload-artifact to versions that run on Node 24 if
   available (check their docs), else leave as is.
6. Add tests for the comment-first ordering and the non-fatal 403 path (mock the API).
7. Push to main, then re-run the PR #1 workflow (or push an empty commit to
   demo/blitz-pr-bot) and confirm: green check, comment posted.
