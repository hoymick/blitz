# VS Code extension

`editors/vscode/` contains a TypeScript extension. It's packaged as
[`editors/vscode/dist/blitz-mutation-testing-0.1.0.vsix`](../editors/vscode/dist/blitz-mutation-testing-0.1.0.vsix):

```bash
code --install-extension editors/vscode/dist/blitz-mutation-testing-0.1.0.vsix
# then set "blitz.command" to your blitz path, e.g. /path/to/blitz/.venv/bin/blitz
```

- **On save** (debounced), it runs `blitz check --diff HEAD --json`. Every bug your tests miss on
  the changed lines becomes a warning squiggle on the exact token, with the message
  *"Your tests still pass if this line reads `if (weightKg >= 20)`…"*.
- **Blitz: Check this file** checks the whole file.
- **⚡ Write the missing test** is a CodeLens on each flagged line. It runs `blitz fix --line FILE:LINE`,
  inserts the verified test into the right test file, opens it beside the code, and the squiggles
  go away.
- The **status bar** shows the mutation score.

Tested in a real VS Code 1.151 (`@vscode/test-electron`) on `examples/ts-demo-project`:
- the check produced 7 warnings in 10.3s and 3 CodeLenses;
- "⚡ Write the missing test (4 bugs on this line)" wrote 3 verified tests in 60.6s, and the
  warnings dropped from 7 to 3.

Details are in [docs/vscode-run.md](vscode-run.md). Build it yourself:
`cd editors/vscode && npm install && npx tsc -p . && node out/test/core.test.js && npx @vscode/vsce package --no-dependencies`.


---
[← Back to the README](../README.md)
