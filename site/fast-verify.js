/*
 * Blitz fast verifier (a module Web Worker): MicroPython compiled to WebAssembly (~0.5 MB,
 * self-hosted at /micropython/) with a minimal pytest shim, so a fresh AI-written test can be
 * verified — pass on the original code, fail by assertion on the planted bug — without waiting
 * for the ~15 MB Pyodide download. live.js runs this in parallel with Pyodide, shows the proof
 * card from this verifier, and re-verifies with the full engine once it is ready.
 *
 * Messages: {id, fn: "ready"|"verify", args} -> {id, ok, result|error}.
 * A stuck test blocks the worker (MicroPython has no browser interrupt), so live.js terminates
 * and restarts this worker on a timeout and falls back to the full engine for that test.
 */
import { loadMicroPython } from "./micropython/micropython.mjs";
import { PYTEST_SHIM, DRIVER, PREP_FILES, ABC_STUB } from "./fast_verify_harness.js";

let mp = null;
let out = "";
// live.js starts downloading micropython.wasm the moment the page runs (in parallel with this
// worker's own script) and hands the bytes over; on a slow link that saves a serial round trip
let gotWasm;
const wasmBytes = new Promise((r) => { gotWasm = r; });

async function init() {
  const bytes = await Promise.race([wasmBytes, new Promise((r) => setTimeout(() => r(null), 120000))]);
  const url = bytes ? URL.createObjectURL(new Blob([bytes], { type: "application/wasm" })) : undefined;
  mp = await loadMicroPython({
    url,
    stdout: (s) => { out += s + "\n"; },
    stderr: (s) => { out += s + "\n"; },   // tracebacks and import errors land here too
  });
  mp.FS.writeFile("/pytest.py", PYTEST_SHIM);
  mp.FS.writeFile("/blitz_driver.py", DRIVER);
  mp.FS.writeFile("/blitz_abc_stub.py", ABC_STUB);
  return true;
}

function parseResult(text) {
  const m = text.match(/BLITZ_RESULT total=(\d+) passed=(\d+) failed=(\d+) errors=(\d+)/);
  if (!m) return null;
  const fails = [...text.matchAll(/BLITZ_FAIL (\S+) (AssertionError:.*)/g)].map((x) => x.join(" "));
  return { total: +m[1], passed: +m[2], failed: +m[3], errors: +m[4], fails, output: text.trim() };
}

// one execution of (code, tests): write the files, re-import fresh, run every test_* function
function runOnce(code, tests) {
  out = "";
  mp.FS.writeFile("/code_under_test.py", code);
  mp.FS.writeFile("/blitz_tests.py", tests);
  mp.runPython(DRIVER);
  return parseResult(out);
}

// a package's files (e.g. {"boltons/tableutils.py": "..."}) + one test file. The package's
// modules are dropped from sys.modules first, so each version is imported fresh.
function runFiles(files, tests) {
  out = "";
  const tops = new Set();
  for (const [rel, text] of Object.entries(files)) {
    const parts = rel.split("/");
    tops.add(parts[0].replace(/\.py$/, ""));
    let dir = "";
    for (const p of parts.slice(0, -1)) {
      dir += "/" + p;
      try { mp.FS.mkdir(dir); } catch (_) { /* exists */ }
    }
    mp.FS.writeFile("/" + rel, text);
  }
  mp.FS.writeFile("/blitz_tests.py", tests);
  mp.runPython(PREP_FILES(Array.from(tops)));
  mp.runPython(DRIVER);
  return parseResult(out);
}

self.onmessage = async (e) => {
  const { id, fn, args } = e.data;
  if (fn === "wasm") { gotWasm(e.data.bytes || null); return; }
  try {
    if (fn === "ready") {
      await (mp ||= init());
      return self.postMessage({ id, ok: true, result: true });
    }
    if (fn === "run") {   // the existing tests against one version of the code (live mutation judging)
      await (mp ||= init());
      const [code, tests] = args;
      const t0 = performance.now();
      const r = runOnce(code, tests);
      if (!r) return self.postMessage({ id, ok: true, result: { status: "unknown",
        import_error: /BLITZ_IMPORT_ERROR/.test(out), ms: Math.round(performance.now() - t0) } });
      return self.postMessage({ id, ok: true, result: {
        status: r.total >= 1 && r.passed === r.total ? "pass" : "fail",
        total: r.total, passed: r.passed, failed: r.failed, errors: r.errors, ms: Math.round(performance.now() - t0) } });
    }
    if (fn === "files") {   // a small real project: package files + one test file (the Real bug example)
      await (mp ||= init());
      const [files, tests] = args;
      const t0 = performance.now();
      const r = runFiles(files, tests);
      if (!r) return self.postMessage({ id, ok: true, result: { status: "unknown", output: out.trim().slice(-1500),
        ms: Math.round(performance.now() - t0) } });
      return self.postMessage({ id, ok: true, result: {
        status: r.errors ? "error" : r.failed ? "fail" : r.total >= 1 ? "pass" : "zero_tests",
        total: r.total, passed: r.passed, failed: r.failed, errors: r.errors, fails: r.fails,
        output: r.output.split("\n").filter((l) => !/^BLITZ_/.test(l)).concat(
          `${r.failed ? r.failed + " failed, " : ""}${r.errors ? r.errors + " errors, " : ""}${r.passed} passed (MicroPython)`).join("\n"),
        ms: Math.round(performance.now() - t0) } });
    }
    if (fn === "verify") {
      await (mp ||= init());
      const [code, tests, testCode, mutantCode] = args;
      const combined = tests.trimEnd() + "\n\n\n" + testCode + "\n";
      const t0 = performance.now();
      const fixed = runOnce(code, combined);
      if (!fixed) return self.postMessage({ id, ok: true, result: { verdict: "fallback",
        feedback: "the fast verifier could not run this test" } });
      if (fixed.total < 1) return self.postMessage({ id, ok: true, result: { verdict: "reject",
        feedback: "the new test did not run (no test function executed)", detail: { fixed } } });
      if (fixed.passed !== fixed.total) return self.postMessage({ id, ok: true, result: { verdict: "reject",
        feedback: "The new test does not pass on the ORIGINAL code. " + (fixed.fails[0] || "it raised an error"),
        detail: { fixed } } });
      const buggy = runOnce(mutantCode, combined);
      if (!buggy) return self.postMessage({ id, ok: true, result: { verdict: "fallback",
        feedback: "the fast verifier could not run this test" } });
      const ms = Math.round(performance.now() - t0);
      // pytest-style summaries for the proof card (the raw BLITZ_RESULT lines are the harness's)
      const human = (r) => r.output.split("\n").filter((l) => !/^BLITZ_/.test(l)).concat(
        `${r.failed ? r.failed + " failed, " : ""}${r.passed} passed (MicroPython)`).join("\n");
      if (buggy.failed >= 1 && buggy.errors === 0) return self.postMessage({ id, ok: true, result: {
        verdict: "pass", ok: true, ms, detail: { fixed: { status: "pass", output: human(fixed) },
          buggy: { status: "fail", output: human(buggy) } } } });
      return self.postMessage({ id, ok: true, result: { verdict: "reject", ms, detail: { fixed, buggy },
        feedback: "The new test still passes on the MUTANT code, so it does not catch the bug. Make sure it " +
                  "checks a value where the original and the mutated line behave differently." } });
    }
    self.postMessage({ id, ok: false, error: "unknown fn " + fn });
  } catch (err) {
    self.postMessage({ id, ok: false, error: String((err && err.message) || err).slice(-500) });
  }
};
