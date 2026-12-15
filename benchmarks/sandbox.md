# Sandbox overhead (measured)

`benchmarks/sandbox_overhead.py`, 2026-12-15, Docker Desktop on macOS (8 CPUs), best of 3 runs after a warm-up, judging only (no AI). Same mutants and the same score in both modes.

| Case | Mutants | Plain: wall-clock | Plain: per mutant | Sandbox: wall-clock | Sandbox: per mutant | Overhead |
|---|---|---|---|---|---|---|
| Snippet · Python (Password checker) | 12 | 1.7s | 139 ms | 4.2s | 354 ms | +214 ms (2.5×) |
| Snippet · TypeScript (Checkout, Vitest) | 23 | 6.0s | 259 ms | 15.4s | 669 ms | +410 ms (2.6×) |
| Project · Python (examples/demo-project) | 18 | 2.8s | 154 ms | 9.6s | 536 ms | +382 ms (3.5×) |
| Project · TypeScript (examples/ts-demo-project) | 13 | 3.6s | 277 ms | 7.7s | 589 ms | +311 ms (2.1×) |

Per mutant = wall-clock of the parallel judging phase ÷ mutants (8 workers for Python snippets, 6 for JS).
