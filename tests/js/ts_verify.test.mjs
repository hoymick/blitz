// The TypeScript Real bug example's in-browser check, run in node (node tests/js/ts_verify.test.mjs):
// the shipped harness (site_src/ts_verify_harness.js) with the SAME pinned TypeScript compiler the
// browser worker loads (typescript@5.9.3 from jsDelivr, cached in the OS temp folder), on the
// bundled ufo files from blitz/static/realbug-ts.json. Exits 0 with "SKIP" if the compiler can't be
// downloaded (offline). No API key, no AI.
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const H = require("../../site_src/ts_verify_harness.js");
const TS_URL = "https://cdn.jsdelivr.net/npm/typescript@5.9.3/lib/typescript.js";
// the worker must load exactly this compiler
assert.ok(fs.readFileSync(new URL("../../site_src/ts-verify.js", import.meta.url), "utf8").includes(TS_URL));

const cache = path.join(os.tmpdir(), "blitz-typescript-5.9.3.js");
if (!fs.existsSync(cache)) {
  try {
    const res = await fetch(TS_URL);
    if (!res.ok) throw new Error("HTTP " + res.status);
    fs.writeFileSync(cache, await res.text());
  } catch (e) {
    console.log("SKIP: could not download the TypeScript compiler (" + e.message + ")");
    process.exit(0);
  }
}
const ts = require(cache);
assert.equal(ts.version, "5.9.3");

// shim sanity: matchers, .not, assertion vs crash
{
  const files = { "src/a.ts": "export const add = (a: number, b: number): number => a + b;\n" };
  const r = await H.runTests(ts, files, "test/a.test.ts", `import { describe, test, expect } from "vitest";
import { add } from "../src/a";
describe("add", () => {
  test("ok", () => { expect(add(1, 2)).toBe(3); expect({ a: 1, b: [1, { c: 2 }] }).toMatchObject({ b: [1, { c: 2 }] }); });
  test("not", () => { expect(add(1, 2)).not.toBe(4); });
  test("assert fails", () => { expect(add(1, 2)).toBe(4); });
  test("crash", () => { (null as any).x; });
});`);
  assert.deepEqual([r.total, r.passed, r.failed, r.errors], [4, 2, 1, 1], r.output);
  assert.ok(/AssertionError: expected 3 to be 4/.test(r.output), r.output);
  const bad = await H.runTests(ts, files, "test/b.test.ts", `import { x } from "../src/missing";\nconsole.log(x);`);
  assert.ok(bad.import_error && bad.errors === 1);
}

const data = JSON.parse(fs.readFileSync(new URL("../../blitz/static/realbug-ts.json", import.meta.url), "utf8"));
const E = data.existing_tests;
for (const v of ["buggy", "fixed"]) {
  const ex = await H.runTests(ts, data.files[v], E.path, E.code);
  assert.ok(ex.total > 10 && ex.passed === ex.total, `existing tests on ${v}: ${ex.output}`);
  for (const t of data.blitz_tests) {
    const r = await H.runTests(ts, data.files[v], t.path, t.code);
    if (v === "buggy") assert.deepEqual([r.total, r.failed, r.errors], [1, 1, 0], `blitz test #${t.id} on buggy: ${r.output}`);
    else assert.deepEqual([r.total, r.passed], [1, 1], `blitz test #${t.id} on fixed: ${r.output}`);
  }
}
console.log(`ts-verify: existing tests pass on both commits; ${data.blitz_tests.length} Blitz test(s) fail by assertion on buggy, pass on fixed ✓`);
