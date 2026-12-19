# Rust (beta)

**Beta.** Rust support works end to end (mutants, `cargo test`, swarm, verification), but on real
crates it is slower and catches fewer real bugs than Python and TypeScript; see the measured Rust
results in [results.md](results.md).

Blitz runs the same pipeline on Rust crates as on Python and TypeScript: mutants, `cargo test`,
the swarm, two-way verification, breaking inputs and the equivalence check.

Requirements: `cargo` and `rustc` on `PATH` (install with [rustup](https://rustup.rs)). Parsing uses
[tree-sitter-rust](https://pypi.org/project/tree-sitter-rust/) from Python (installed with Blitz),
so there is no build step for the engine.

## Mutation engine

Each mutant is one byte-range splice on the original source, so formatting is kept. Operators:

- comparisons (`>=` ↔ `>`, `<=` ↔ `<`, `==` ↔ `!=`), `+` ↔ `-`, `+=` ↔ `-=`, `&&` ↔ `||`
- `true` ↔ `false`, integer literals +1, removing `!`
- `Ok(..)` ↔ `Err(..)`, `.min()` ↔ `.max()`
- `x.checked_add(y)` → `Some((x) + (y))` (and `checked_sub`, `checked_mul`, `checked_div`): kept only if it compiles
- `if cond { return Err(..); }` guards removed (validation)

Not mutated: macro token trees (`println!`, `format!`, …), attributes, `use` items, type positions,
`const` generics, and anything inside `#[cfg(test)]` / `#[test]` items.

**Compile check.** Every mutant is built and tested with `cargo test`. Mutants that don't compile
get the status **uncompiled**: they are reported separately and are never counted in the score
(the total is the number that compiled). A baseline `cargo test` warms the target directory, which
is copied to each worker copy, so each mutant is an incremental rebuild (about 1 s for a small
crate).

## Project mode, diff mode, sandbox

- **Detect:** `Cargo.toml`. A single crate, or a workspace: each file is mutated and tested in the
  member crate that owns it (`cargo test -p <crate>`). Relevance = the crate's tests.
- **Offline:** mutant runs use `--offline` and `CARGO_NET_OFFLINE=true`; only the baseline build
  may fetch crates.
- **Diff mode:** `blitz run . --diff HEAD~1` mutates only changed lines in `*.rs`.
- **Sandbox (`--sandbox docker`):** the official `rust:1.92-slim` image. Dependencies are fetched
  and the baseline is built when the image is built; test runs have no network, and each run
  copies the warmed target directory into a tmpfs `/work`.

## Swarm test writing

- Candidates are `#[test] fn blitz_<id>_…()` functions. A candidate is placed in a
  `#[cfg(test)] mod blitz_candidate { use super::*; … }` appended to the module under test, so unit
  tests can reach private functions.
- A candidate is kept only if it **compiles and passes on the original** and **fails on the
  mutant**. Compile errors reject the candidate, with the compiler output as feedback for the retry.
- Verified tests are written to the module as `#[cfg(test)] mod blitz_tests { use super::*; … }`
  (`blitz fix` appends the block to the source file).
- **Breaking inputs** are extracted from the first `assert!` / `assert_eq!` / `assert_ne!` that
  calls the module, together with the statements before it as setup (e.g. `let mut b = TokenBucket::new(1, 0);`).
  Each candidate call is evaluated on original vs mutant in a temporary test that prints the
  value; the first one that differs is shown.
- The **equivalence check** evaluates the AI's proposed expression the same way.

## Web, CLI, example

- `/app` detects Rust and highlights it (CodeMirror Rust). The Rust example is
  **Rate limiter (Rust)**: a token bucket with burst, refill and reject paths, and weak tests.
- CLI: `blitz run|fix|check path/to/crate` works on crates (and `--sandbox docker`).
- Live browser mode stays Python-only.

Measured on the **Rate limiter (Rust)** example (written for Blitz), swarm 3, `cargo test`:

| | Score | Notes |
|---|---|---|
| Existing tests | 56% (5/9) | 0 uncompiled |
| After the swarm (`stream_fix`) | **100%** (4/4 verified) | 37 s; breaking inputs on 3 of 4 (`b.allow(0)` → original false, bug true) |
| Browser flow (`/app`, smart mutants on) | 67% → **100%** | 15 mutants (6 AI), 14/15 swarm candidates verified, 0 console errors |
| Project mode (`blitz fix` on a crate) | 40% → **100%** | 15 mutants (6 AI), 9 tests appended to `src/lib.rs`, `cargo test`: 10 passed |

## Benchmark: dtolnay/semver

`src/parse.rs` at commit [`9e60e4c`](https://github.com/dtolnay/semver/tree/9e60e4c214ce1d6df47e0db031eb5bf9453789d4),
`blitz run --fix --swarm 3 --max-mutants 25` (smart mutants on, Nexus Auto):

| Generated | Compiled (counted) | Uncompiled (not counted) | Caught | Missed | Verified tests | Score | Wall-clock |
|---|---|---|---|---|---|---|---|
| 31 (25 AST + 6 AI) | 25 | 6 | 23 | 2 | 0 | 92% → 92% | 230 s |

The two survivors were not fixed in 6 swarm attempts (3 lanes each): `checked_mul(10)` →
`checked_mul(11)` needs a version component right at the `u64` overflow boundary, and
`depth + 1 == MAX_COMPARATORS` → `depth + 2` needs a 32-comparator chain. Both are real gaps that
need a deliberately crafted input, which the agents didn't find in one attempt.

---
[← Back to the README](../README.md)

## Why Blitz missed the 5 real Rust bugs, and what changed (Dec 19)

Diagnosed from the saved results (`after_smoke7_results.json`, `heldout_results_v2.json`) and a
local **no-AI** re-run of the deterministic part (which mutants are planted on the changed lines
and how the existing tests judge them). The old runs did not save why candidate tests were
rejected; that is recorded now (`fix_attempts` in the results). None of the fixes below reads a
case's fix diff or its upstream regression test: they change Blitz itself.

| Case | Mutants on the changed lines (saved run) | Calls | What happened | Measured cause |
|---|---|---|---|---|
| `rs-semver-d92a4d8` | 1 counted, 0 missed | 0 | The guard-removal mutant (`if text.is_empty() {…}` removed) behaves exactly like the buggy commit and the existing tests **pass** on it (`cargo test` exit 0) — but Blitz judged it `error`, never `missed`, so no test was written | **Bug in Blitz:** the Rust runner read only the first `N passed` of `cargo test`. semver's library has no unit tests (first line "0 passed"; its tests are in `tests/`), so every surviving mutant looked like "zero tests ran". The 65.8 s with 0 calls was a cold build + judging, not time spent waiting |
| `rs-useg-afe6c8e6` | 6, 5 missed | 6 (+9 refused) | 0 verified | **Call budget:** 5 missed bugs × 3 swarm lanes = 15 requests against a 6-call allowance; the first 2 bugs got 3 calls each, 3 bugs got none. Rejection reasons not saved |
| `rs-useg-68c127e5` | 2, 2 missed | 6 | 2 verified tests (kill `saturating_sub(1)` → `(2)`), both pass on the buggy commit | Mutants don't reproduce the bug. The real bug is an integer **underflow panic** (`lower - 1` on an empty string): a test aimed at it fails on the buggy commit with a panic, which the strict rule counts as a crash, not a catch. **Not addressed** |
| `rs-unicode-048d51fe` | 4, 1 missed | 3 | 1 verified test, passes on the buggy commit | Mutants on the changed condition don't reproduce the bug's behaviour. **Not addressed** |
| `rs-unicode-2ff73ccf` | **0** (fell back to 6 elsewhere), 1 missed | 3 | 0 verified (reasons not saved) | **No operator for the change:** the fix adds `if let … { break; }`; Blitz's guard removal only covered `if … { return Err/None }` |

Time before the first AI call was not a cause: every Rust Blitz arm finished in 41–75 s of its
180 s cap (local baselines: semver 7–14 s, unicode-segmentation 23–39 s, cold vs warm).

**Changes** (`blitz/rust_project.py`, `blitz/rust_lang.py`, `blitz/fixer.py`, `blitz/project.py`):

1. **Pass count summed over every test binary** (`_passed`). Locally, `rs-semver`'s guard-removal
   mutant is now judged `missed` (was `error`).
2. **Guard removal covers every early exit:** an `if` / `if let` without `else` whose block ends
   in `return …`, `break` or `continue` is removed (PIT's "remove conditionals" / Stryker's block
   removal, limited to early-exit guards; replaced by `{}` so it also parses in expression
   position). Locally, `rs-unicode-2ff73ccf` now has 1 mutant on its changed lines (missed).
   **Caveat:** for `rs-semver` and `rs-unicode-2ff73ccf` that mutant is exactly the reverse of
   the fix, and the operator generalisation was chosen after seeing these misses, so a catch on
   those two cases is not an unseen-data result; a new held-out set is needed for that claim.
3. **Call budget known to the swarm** (`max_calls`, the same frozen 6-call allowance, still
   enforced by the benchmark's ledger): lanes are spread so every missed bug gets at least one
   call, nearest the change first; with more bugs than calls the rest are marked deferred.
4. **Prompt context:** the file's public API (pub items + trait-impl methods such as
   `impl FromStr for Version { fn from_str … }`), one short existing `#[test]` from the crate as a
   style example (from the file, else `tests/*.rs`, as checked out — the upstream regression tests
   are already removed from the benchmark checkout), and the file's `use` lines in the excerpt
   (the old excerpt kept Python-style `import` lines only).
5. **One retry with the compiler's errors** when a candidate does not compile (errors only,
   warnings dropped).
6. **Candidate runs use `cargo test --lib`** (the candidate is in the library module): semver
   1.4–1.6 s per run instead of 4.8–5.2 s (every `tests/*.rs` binary was relinked per candidate);
   unicode-segmentation unchanged.
7. **Measured and not adopted:** a `cargo check` before the test run. rustc stops at the first
   error either way (0.3–0.6 s with `cargo test`), and the check added 0.4–1.4 s to every
   candidate that does compile. "Start the swarm before judging finishes" was not built: time was
   not the binding limit (above).

### Rerun after the fixes (Dec 19, 01:47 UTC): before → after

Same 5 cases (`benchmarks/rust_fix_cases.json`, copied verbatim from the frozen manifests), same
rules: 180 s per arm, a 6-call allowance for Blitz and for the matched plain-AI baseline (enforced
by the harness's call ledger), model `auto`, strict scoring. Strict audit
(`benchmarks/rust_after_fix_audit.json` / `.log`) and no-key replay (`rust_after_fix_replay.log`,
key unset): 9 catching tests replay as PASS, **0 mismatches**. No usage-cap refusals.

| Case | Plain AI, 1 call | Plain AI, 6 calls | Blitz | Where Blitz's catch came from |
|---|---|---|---|---|
| `rs-semver-d92a4d8` | · → · | ✅ → · | · → **✅** | the guard-removal mutant that already existed, now judged `missed` (pass-count fix) |
| `rs-useg-afe6c8e6` | · → · | · → · | · → **✅** (2 tests) | two condition-flip mutants (`==` → `!=`) that existed before; the call budget now reaches them |
| `rs-useg-68c127e5` | · → · | · → 💥 | · → · | 5 of 6 candidates didn't compile (also after the one retry with the compiler's errors); the six-call baseline's 6 tests only crash the buggy code (underflow panic), not a catch |
| `rs-unicode-048d51fe` | ✅ → · | ✅ → ✅ | · → · | Blitz's verified test kills its mutant but passes on the buggy commit — **loss** to the six-call baseline |
| `rs-unicode-2ff73ccf` | · → · | · → · | · → **✅** | the new early-exit guard removal (reverses the fix exactly) |
| **Total (of 5)** | **1 → 0** | **2 → 1** | **0 → 3** | |

Honest reading: Blitz went from 0/5 to 3/5 strict catches on these real Rust bugs, while the plain-AI
arms, rerun under the same rules, went 1 → 0 and 2 → 1 (run-to-run noise is visible there). Two of
the three catches come from fixing a judging bug and the call budget, not from anything
case-specific; the third (`rs-unicode-2ff73ccf`) comes from the operator generalisation chosen after
seeing that miss, so it is not an unseen-data result. These 5 cases were used to diagnose the
fixes; a fresh held-out Rust set is needed before claiming the improvement generalises. Rust stays
**beta**. `rs-useg-afe6c8e6`'s Blitz arm finished at 166.6 s of its 180 s (marked incomplete; its
catches count, they replay).
