// Unit tests for the pure core (no VS Code needed): node out/test/core.test.js
import * as assert from "assert";
import { checkArgs, diagnosticsByFile, fixArgs, fixSummary, parseCheckOutput, statusText } from "../src/core";

const sample = {
  score: 46, caught: 6, missed: 2, total: 13,
  missed_mutants: [
    { id: 6, file: "src/fees.ts", line: 4, before: "  if (weightKg > 20) fee += 15;", after: "  if (weightKg >= 20) fee += 15;", why: null, smart: null },
    { id: 9, file: "src/fees.ts", line: 4, before: "  if (weightKg > 20) fee += 15;", after: "  if (weightKg > 20) fee += 16;", why: "off by one", smart: true },
  ],
};

const parsed = parseCheckOutput("🔒 sandboxed\n" + JSON.stringify(sample) + "\n");
assert.ok(parsed && parsed.score === 46);
assert.strictEqual(parseCheckOutput("✗ No source files to mutate in the diff."), null);

const diags = diagnosticsByFile(parsed!).get("src/fees.ts")!;
assert.strictEqual(diags.length, 2);
assert.deepStrictEqual([diags[0].line, diags[0].startChar, diags[0].endChar], [3, 15, 16]); // the ">" token
assert.deepStrictEqual([diags[1].startChar, diags[1].endChar], [28, 30]);                     // the "15" token
assert.ok(diags[0].message.includes("`if (weightKg >= 20) fee += 15;`"));
assert.ok(diags[1].message.endsWith("🧠 off by one"));

assert.strictEqual(statusText(parsed, "file"), "$(beaker) Blitz 46%");
assert.deepStrictEqual(checkArgs("/p", { diff: true }), ["check", "/p", "--json", "--diff", "HEAD"]);
assert.deepStrictEqual(checkArgs("/p", { relFile: "src/a.ts", sandbox: "docker" }),
  ["check", "/p", "--json", "--include", "src/a.ts", "--sandbox", "docker"]);
assert.deepStrictEqual(fixArgs("/p", "src/a.ts", 4, 3, "/tmp/x.json"),
  ["fix", "/p", "--include", "src/a.ts", "--line", "src/a.ts:4", "--swarm", "3", "--yes", "-q", "--json", "/tmp/x.json"]);
assert.deepStrictEqual(fixSummary({ fix: { results: [{ verified: true }, { verified: false }], new_test_files: { "test/blitz_fees.test.ts": "x" }, score_before: 46, score_after: 54 } }),
  { files: ["test/blitz_fees.test.ts"], verified: 1, scoreBefore: 46, scoreAfter: 54 });
console.log("core tests: ok");
