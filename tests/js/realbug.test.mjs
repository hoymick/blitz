// The Real bug example's fast check (node tests/js/realbug.test.mjs): the shipped harness
// (PREP_FILES + ABC_STUB + DRIVER) on the real vendored MicroPython, with the bundled boltons
// files from blitz/static/realbug.json. Blitz's saved test must fail by assertion on the buggy
// commit and pass on the fixed one; a second run of the same version must give the same verdict
// (the package is re-imported fresh). No network, no API key.
import assert from "node:assert/strict";
import fs from "node:fs";
import { loadMicroPython } from "../../site_src/vendor/micropython/micropython.mjs";
import { PYTEST_SHIM, DRIVER, PREP_FILES, ABC_STUB } from "../../site_src/fast_verify_harness.js";

const data = JSON.parse(fs.readFileSync(new URL("../../blitz/static/realbug.json", import.meta.url), "utf8"));
let out = "";
const mp = await loadMicroPython({ stdout: (s) => { out += s + "\n"; }, stderr: (s) => { out += s + "\n"; } });
mp.FS.writeFile("/pytest.py", PYTEST_SHIM);
mp.FS.writeFile("/blitz_abc_stub.py", ABC_STUB);

function runFiles(files, tests) {   // same steps as runFiles in site_src/fast-verify.js
  out = "";
  const tops = new Set();
  for (const [rel, text] of Object.entries(files)) {
    const parts = rel.split("/");
    tops.add(parts[0].replace(/\.py$/, ""));
    let dir = "";
    for (const p of parts.slice(0, -1)) { dir += "/" + p; try { mp.FS.mkdir(dir); } catch (_) { /* exists */ } }
    mp.FS.writeFile("/" + rel, text);
  }
  mp.FS.writeFile("/blitz_tests.py", tests);
  mp.runPython(PREP_FILES(Array.from(tops)));
  mp.runPython(DRIVER);
  const m = out.match(/BLITZ_RESULT total=(\d+) passed=(\d+) failed=(\d+) errors=(\d+)/);
  return m ? { total: +m[1], passed: +m[2], failed: +m[3], errors: +m[4], out } : { out };
}

for (const v of ["buggy", "fixed", "buggy", "fixed"]) {
  // as realbug.js does: the fast check leaves out data.fast_skip (pytest runs every file)
  const files = Object.fromEntries(Object.entries(data.files[v]).filter(([rel]) => !(data.fast_skip || {})[rel]));
  const r = runFiles(files, data.blitz_test.code);
  if (v === "buggy") assert.deepEqual([r.total, r.passed, r.failed, r.errors], [1, 0, 1, 0], r.out);
  else assert.deepEqual([r.total, r.passed, r.failed, r.errors], [1, 1, 0, 0], r.out);
}
console.log("realbug fast check: buggy fails by assertion, fixed passes (twice each) ✓");
