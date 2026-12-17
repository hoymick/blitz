# JavaScript & TypeScript

Blitz runs the same pipeline on JS/TS as on Python: mutants, judging, the swarm, two-way
verification and breaking inputs.

- **Mutants:** a real parser (`@babel/parser`, TS + JSX) applies one change per mutant as a text
  splice, so formatting is kept. The changes are comparisons, `===`↔`!==`, `+`↔`-`, `+=`↔`-=`,
  `&&`↔`||`, booleans, integers +1, and removing `!`. Nothing inside TypeScript types is changed.
  Smart mutants come from Nexus Auto.
- **Runners:** Vitest and Jest, detected from `package.json`. Blitz uses the project's own runner
  binary, and dependencies are installed with the project's own package manager and lockfile
  (npm / yarn / pnpm via corepack).
- **Where it works:** project mode, diff mode (`--diff`), the CLI, the web app (language
  auto-detected; example "Checkout (TypeScript, Vitest)"), the PR bot, the VS Code extension and
  the Docker sandbox. The in-browser live mode is Python only.
- **Measured:**
  - **unjs/ufo** (a real repo, pinned commit): 88% → 97% (adjusted 99%). See
    [benchmarks](../benchmarks/results.md).
  - **Checkout** (an example written for Blitz): 55% → 100%, 13/13 tests verified (the recorded
    replay).

Requirements: Node.js 18+ and npm on `PATH`. A shared toolchain (`@babel/parser`, `vitest`) is
installed once into `~/.blitz/js-runtime`.

---
[← Back to the README](../README.md)
