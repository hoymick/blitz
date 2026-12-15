# Blitz in VS Code: a real run

Recorded by the extension's integration test (`editors/vscode/test/integration/`), which drives the extension inside a real VS Code 1.151 (downloaded by `@vscode/test-electron`) on a fresh copy of `examples/ts-demo-project`. Every value below comes from that run. No screenshot: the test window is driven programmatically and Blitz doesn't capture your screen.

## 1. `Blitz: Check this file` (10.3s)

7 warnings (source **Blitz**) on `src/fees.ts`, each underlining the exact token the planted bug changes:

| Line | Columns | Message |
|---|---|---|
| 2 | 15–17 | Your tests still pass if this line reads `if (weightKg < 0) throw new Error("weight must be positive");` (instead of `if (weightKg <= 0) throw new Error("weight must be positive");`). |
| 2 | 18–19 | Your tests still pass if this line reads `if (weightKg <= 1) throw new Error("weight must be positive");` (instead of `if (weightKg <= 0) throw new Error("weight must be positive");`). |
| 4 | 15–16 | Your tests still pass if this line reads `if (weightKg >= 20) fee += 15;` (instead of `if (weightKg > 20) fee += 15;`). |
| 4 | 17–19 | Your tests still pass if this line reads `if (weightKg > 21) fee += 15;` (instead of `if (weightKg > 20) fee += 15;`). |
| 4 | 25–27 | Your tests still pass if this line reads `if (weightKg > 20) fee -= 15;` (instead of `if (weightKg > 20) fee += 15;`). |
| 4 | 28–30 | Your tests still pass if this line reads `if (weightKg > 20) fee += 16;` (instead of `if (weightKg > 20) fee += 15;`). |
| 5 | 27–28 | Your tests still pass if this line reads `if (express) fee = fee * 3;` (instead of `if (express) fee = fee * 2;`). |

## 2. CodeLens

- line 2: **⚡ Write the missing test (2 bugs on this line)**
- line 4: **⚡ Write the missing test (4 bugs on this line)**
- line 5: **⚡ Write the missing test**

## 3. Click “⚡ Write the missing test (4 bugs on this line)” on line 4 (60.6s)

`blitz fix --line src/fees.ts:4` ran the AI swarm for that line only, verified each test (passes on the code, fails on the bug), wrote `test/blitz_fees.test.ts` and opened it next to the code (open editors: `src/fees.ts`, `test/blitz_fees.test.ts`). The squiggles on line 4 disappeared: 7 → 3 warnings.

```ts
// Tests written by Blitz for src/fees.ts.
// Each test was verified: it passes on the current code and fails on the planted bug it targets.

import { test, expect } from "vitest";
import { shippingFee } from "../src/fees";

test("blitz_6 does not add heavy-weight surcharge at exactly 20 kg", () => {
  expect(shippingFee(20)).toBe(45);
});

test("blitz_7 applies the heavy-weight surcharge at exactly 21 kg", () => {
  expect(shippingFee(21)).toBe(62);
});

test("blitz_8 checks the surcharge just above the 20kg boundary", () => {
  expect(shippingFee(20.01)).toBe(60.02);
});
```
