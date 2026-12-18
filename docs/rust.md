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
