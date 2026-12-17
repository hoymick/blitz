# Blitz — Rust support (one language only; keep it quiet in the story)
Do this only AFTER BLITZ_ROUND3.md is fully done. Same rules as before (tests + web flow
after every part, commit with meaningful messages incl. build-log update, push, never expose
.env, probe the usage cap before AI-heavy steps). Never break Python/TS. Present Rust as one
word in the "Python · TypeScript · Rust" line plus a docs page — not a new landing section.

## 0. Prereq
Check `cargo --version` / `rustc --version` on this Mac. If missing, STOP and tell me the
exact install step (rustup), don't install system tools without asking.

## A. Rust mutation engine (commit: "Rust: mutation engine")
- Parse with tree-sitter-rust from Python (py-tree-sitter + the rust grammar wheel) so no
  extra compile step is needed; splice by byte ranges to keep formatting.
- Operators: comparisons, ==/!=, +/- (and +=/-=), &&/||, true/false, integer literals ±1,
  remove `!`, `Ok(..)`/`Err(..)` swap in returns where type-safe, `return Err(...)` guard
  removed (validation), `.min()`/`.max()` swap, `checked_*` → plain op only if it compiles.
  Skip macros' token trees, `#[cfg(test)]` modules, const generics, and anything in tests.
- Compile check: mutants that don't compile are dropped (not counted). Use one
  `cargo build --tests` per worker copy with a per-worker CARGO_TARGET_DIR that is warmed once
  (copy of the baseline target dir) so each mutant is an incremental rebuild.
- Smart mutants via Nexus Auto with a Rust prompt; must compile to count.

## B. Runner + project mode + diff mode (commit: "Rust: runner, project + diff mode")
- Detect Cargo.toml (single crate first; workspaces: mutate the member that owns the file).
  Run `cargo test -p <crate> --quiet` with timeouts, safe env, offline after the first fetch
  (`CARGO_NET_OFFLINE=true` for mutant runs), relevance = the crate's tests.
- Sandbox: official rust image; dependencies fetched + baseline built at image build time;
  network off at test time; warmed target dir per worker.
- Diff mode for *.rs. Report compile-error mutants separately ("didn't compile, not counted").

## C. Swarm test writing (commit: "Rust: swarm + verification")
- Generate `#[test] fn blitz_*()` in a `#[cfg(test)] mod blitz_tests` appended to the module
  (unit tests can reach private fns) or in tests/blitz_*.rs for public APIs; pick per case.
- Two-way verification (passes on original, fails on mutant), compile errors = rejected
  candidate; breaking inputs where extractable; dedupe; equivalence check.

## D. Web + CLI + example + benchmark (commit: "Rust: web, CLI, example, benchmark")
- Language auto-detect in snippet + Project mode; one new example "Rate limiter (Rust)"
  (token bucket: refill, burst cap, reject when empty) with weak tests.
- CLI works on Rust crates. One benchmark on a small popular pure-Rust crate with a fast
  test suite (pinned commit, `--max-mutants 25`, fixed seed, real numbers) in
  benchmarks/results.md. Docs page docs/rust.md; README line "Python · TypeScript · Rust".
- Live browser mode stays Python-only (don't fake Rust in the browser).

## E. FINAL
Re-record replays only if anything shown changed, rebuild site, redeploy, push. Print the
measured numbers (example + benchmark: mutants, compiled, caught, verified, wall-clock).
