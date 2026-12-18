# BLITZ_RUST_SPEED — fix Rust benchmark timeouts, rerun the 3 frozen Rust cases honestly

Start now. Timebox diagnosis + code changes to ~25 minutes, then run the benchmark to completion.
Keep changes local until results are in; then commit and push.

## Known suspects (verified by reading the code)
- blitz/rust_project.py ~line 226: `shutil.copytree(self.ws.base / "target", target)` copies the whole
  Cargo build directory into EVERY worker. On real crates this can take a big part of the budget.
- blitz/rust_project.py: `RUST_TEST_TIMEOUT_SECONDS = 90`, and candidate verification uses
  `max(RUST_TEST_TIMEOUT_SECONDS, ...)` for the original AND the mutated run, ignoring the remaining
  deadline. Two 90 s evals can exceed the 180 s case cap on their own.
- unicode-segmentation afe6c8e6 ended "incomplete" with 0 AI calls: the budget was spent before the
  swarm even started.

## Read first
benchmarks/smoke3.py, benchmarks/smoke3_cases.json, benchmarks/smoke3_results.json,
blitz/rust_project.py, benchmarks/replay_case.py.
Preserve the published eight-case results file unchanged. Add `--out` to smoke3.py and a matching
input option to replay_case.py so this rerun writes to benchmarks/rust_timeout_rerun.json.

## 1. Measure, then fix the measured bottleneck
Time each Rust stage separately: checkout + dependency setup, baseline build, worker target copies,
mutation, generation (AI), candidate verification. Check for repeated compilation, Cargo lock
contention, and candidate timeouts that exceed the remaining budget. Then fix what the numbers show:
- Reuse safe dependency/build artifacts (shared registry + one warmed baseline build); keep mutable
  worker targets isolated without copying the full target dir each time if a cheaper safe option
  exists (e.g. hardlink/reflink copy, or per-worker target dir warmed once in parallel).
- Pass the REMAINING deadline into every cargo run; never use a fixed timeout larger than what's left.
- If mutation/setup would eat more than ~40% of the budget, start the swarm with what exists, so a
  case never ends with 0 AI calls.
- Prefer mutants on the changed lines; keep the mutant count bounded.
- Require that the selected test actually ran (non-zero tests executed).
- Classify separately: timeout (with stage), compile error, zero tests run, assertion failure.

## 2. Rerun under the SAME rules
Keep the frozen case IDs, commits, model, prompts, 180-second cap and catch rule. Run all arms —
existing tests, one-shot, matched-call, Blitz — on rs-semver-d92a4d8, rs-useg-afe6c8e6,
rs-useg-68c127e5. Same setup and cache policy for every arm; disclose it. Keep Cargo concurrency
bounded. Report actual calls, tokens, elapsed time and timeout stage per arm. A match in call count
is not a match in token use.

## 3. Replay every new Blitz catch with no API key
Use the exact saved test. A catch = assertion failure on the pinned buggy commit AND pass on the
fixed commit. Show both outcomes and the exact replay command.

## 4. Publish honestly
Add a short before/after table next to the existing results; keep the original 0/3 visible. Report
catches per unique case, including misses and incomplete runs. If you change the budget, publish it
as a separate experiment and rerun ALL arms under that budget. Update the README cross-language
table only with measured numbers.

## Finish
Run the test suite, commit ("Rust: stage timing, deadline-aware cargo runs, cheaper worker targets;
rerun frozen Rust cases"), push, confirm CI green. Report: measured bottleneck, the fix, per-arm
results, working replay commands, and any blocker with partial results. Never print or commit .env
or keys.
