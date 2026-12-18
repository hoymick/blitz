// Unit test for the fast verifier's harness (node tests/js/fast_verify.test.mjs): the same
// PYTEST_SHIM + DRIVER that ship in site_src/fast-verify.js, running on the real vendored
// MicroPython WebAssembly build. No network, no API key.
import assert from "node:assert/strict";
import { loadMicroPython } from "../../site_src/vendor/micropython/micropython.mjs";
import { PYTEST_SHIM, DRIVER } from "../../site_src/fast_verify_harness.js";

let out = "";
const mp = await loadMicroPython({
  stdout: (s) => { out += s + "\n"; },
  stderr: (s) => { out += s + "\n"; },
});
mp.FS.writeFile("/pytest.py", PYTEST_SHIM);
mp.FS.writeFile("/blitz_driver.py", DRIVER);

function parseResult(text) {
  const m = text.match(/BLITZ_RESULT total=(\d+) passed=(\d+) failed=(\d+) errors=(\d+)/);
  if (!m) return null;
  const fails = [...text.matchAll(/BLITZ_FAIL (\S+) (AssertionError:.*)/g)].map((x) => x.join(" "));
  return { total: +m[1], passed: +m[2], failed: +m[3], errors: +m[4], fails, output: text.trim() };
}
function runOnce(code, tests) {
  out = "";
  mp.FS.writeFile("/code_under_test.py", code);
  mp.FS.writeFile("/blitz_tests.py", tests);
  mp.runPython(DRIVER);
  return parseResult(out);
}

// the real Voting age example, its tests, a real recorded AI test, and the real missed mutants
const CODE = `def can_vote(age):
    if age >= 18:
        return True
    return False


def discount(price, is_student):
    total = price - 2
    if is_student:
        total = total - 3
    return total
`;
const TESTS = `from code_under_test import can_vote, discount


def test_can_vote():
    assert can_vote(30) is True
    assert can_vote(10) is False


def test_discount():
    assert discount(10, False) == 8
`;
const NEWTEST = `from code_under_test import can_vote


def test_blitz_0_boundary_age_18():
    assert can_vote(18) is True
`;
const combined = NEWTEST && (TESTS.trimEnd() + "\n\n\n" + NEWTEST + "\n");

// 1) all tests pass on the original (>= 1 test run)
let r = runOnce(CODE, combined);
assert.equal(r && `${r.passed}/${r.total}`, "3/3");

// 2) on the missed mutant (age >= 18 -> age >= 19) the new test fails BY ASSERTION
r = runOnce(CODE.replace("if age >= 18:", "if age >= 19:"), combined);
assert.equal(r.failed, 1);
assert.equal(r.errors, 0);
assert.ok(r.fails[0].includes("test_blitz_0_boundary_age_18"));
assert.ok(r.output.includes('File "blitz_tests.py"'));   // traceback for the proof card

// 3) on a mutant the new test does NOT catch (total - 3 -> total - 4): everything passes
r = runOnce(CODE.replace("total = total - 3", "total = total - 4"), combined);
assert.equal(`${r.passed}/${r.total}`, "3/3");

// 4) pytest.raises: DID NOT RAISE becomes an AssertionError (a legitimate strict failure)
r = runOnce(CODE, TESTS + `\n\nimport pytest\nfrom code_under_test import can_vote\n\n\ndef test_raises_nothing():\n    with pytest.raises(ValueError):\n        can_vote(30)\n`);
assert.equal(r.failed, 1);
assert.ok(r.fails[0].includes("DID NOT RAISE"));

// 5) pytest.raises: a matching exception is suppressed and the test passes
r = runOnce(`def boom():\n    raise ValueError("x")\n`, `import pytest\nfrom code_under_test import boom\n\n\ndef test_boom():\n    with pytest.raises(ValueError):\n        boom()\n`);
assert.equal(`${r.passed}/${r.total}`, "1/1");

// 6) a non-assertion exception in a test is an error, never an assertion failure
r = runOnce(CODE, `from code_under_test import can_vote\n\n\ndef test_crash():\n    can_vote(None)\n`);
assert.equal(r.errors, 1);
assert.equal(r.failed, 0);

// 7) module state is re-imported between runs (no stale code_under_test)
r = runOnce(CODE.replace("total = price - 2", "total = price - 5"),
  `from code_under_test import discount\n\n\ndef test_new_discount():\n    assert discount(10, False) == 5\n`);
assert.equal(`${r.passed}/${r.total}`, "1/1");

// 8) unsupported syntax -> BLITZ_IMPORT_ERROR (the page falls back to the full engine)
r = runOnce(CODE, `def test_walrus():\n    x := 1\n`);
assert.ok(out.includes("BLITZ_IMPORT_ERROR"));

console.log("fast-verify harness: ok");
