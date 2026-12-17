# Blitz — Go support (+ Gno stretch)
Same rules as before: tests + web flow after every part, commit, BUILD_LOG.md, push, never
expose .env, probe the usage cap before AI-heavy steps, never break Python/JS/TS.

## 0. Prereq
Check `go version` on this Mac. If Go isn't installed, STOP and tell me the exact install
step (don't install system tools yourself without asking).

## A. Go mutation engine (commit: "Go: mutation engine")
- Small Go helper `blitz/golang/mutate/main.go` using go/parser + go/ast + go/printer
  (or byte-offset splices to keep formatting): comparisons, ==/!=, +/-, +=/-=, &&/||,
  true/false, integer ±1, remove `!`, plus security operators where they map (removed
  `if err != nil { return ... }` guard, removed auth/permission check, removed bounds check).
  Same mutant JSON as Python/JS. Never mutate inside type declarations or generated files.
- Smart mutants via Nexus Auto with a Go prompt.

## B. Go runner + project mode (commit: "Go: runner, project + diff mode")
- Detect go.mod; run `go test ./<pkg>/...` for the mutated package only (relevance by package
  + importers), `-count=1`, timeouts, safe env, workspace copies, module cache shared
  read-only (GOMODCACHE in ~/.blitz/go), GOFLAGS=-mod=mod only if needed. Sandbox: golang
  image, deps downloaded at build time, network off at test time.
- Diff mode for *.go.

## C. Swarm test writing for Go (commit: "Go: swarm + verification")
- Generate table-driven `TestBlitz_*` functions in a `blitz_*_test.go` file in the same
  package; two-way verification; breaking inputs; equivalence check; dedupe.

## D. Web + CLI + example + benchmark (commit: "Go: web, CLI, example, benchmark")
- Language auto-detect in web snippet mode and Project mode; a 7th example
  "Rate limiter (Go)" with weak tests. CLI works on Go projects.
- One benchmark on a small popular pure-Go library (pinned commit, real numbers) in
  benchmarks/results.md. Update README + landing ("Python · TypeScript · JavaScript · Go").

## E. Stretch — Gno (commit: "Gno: experimental")
- Only if A–D are done and green. Gno is Go-like; files *.gno, tests *_test.gno run with the
  `gno test` CLI (gnovm). Check whether `gno` is installed; if not, STOP and tell me how to
  install it. If available: reuse the Go mutator on .gno files (they parse with go/parser in
  most cases; skip files that don't), run `gno test ./realm/...`, and try it on
  https://github.com/hoymick/Uhodl (the builder's own project, public). Record real results,
  label the feature "experimental".

## F. FINAL
Rebuild + redeploy the site (live mode stays Python-only unless Go runs in the browser —
don't fake it), update README, push. Print measured numbers.
