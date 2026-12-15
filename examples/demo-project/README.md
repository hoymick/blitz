# shipfast — Blitz PR-bot demo project

A tiny shipping-fee calculator whose tests pass but are weak: they never check
the free-shipping boundary (exactly 50.00), the per-kg surcharge, express
pricing, or unknown zones.

Open a pull request that changes a line in `src/shipfast/fees.py` and the
Blitz workflow (`.github/workflows/blitz.yml`) mutation-tests the changed
lines, comments on the PR, and opens a second PR with verified tests.
