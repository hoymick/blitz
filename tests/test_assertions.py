"""A verified test must fail on the mutant BY ASSERTION, and run >= 1 test on the original."""


from blitz import assertions
from blitz.fixer import SnippetTarget


def test_python_classification():
    assert assertions.classify_failure("python", "E       assert 3 == 4\nFAILED t.py::test_x") == "assertion"
    assert assertions.classify_failure("python", "E       Failed: DID NOT RAISE <class 'ValueError'>") == "assertion"
    assert assertions.classify_failure("python", "E   NameError: name 'foo' is not defined") == "broken"
    assert assertions.classify_failure("python", "E   ImportError: cannot import name 'x'") == "broken"
    assert assertions.classify_failure("python", "E   AttributeError: 'X' object has no attribute 'y'") == "broken"
    assert assertions.classify_failure("python", "E       TypeError: unsupported operand") == "crash"


def test_typescript_and_rust_classification():
    assert assertions.classify_failure("typescript", "AssertionError: expected 3 to be 4") == "assertion"
    assert assertions.classify_failure("typescript", "ReferenceError: foo is not defined") == "broken"
    assert assertions.classify_failure("typescript", "TypeError: x.map is not a function") == "broken"
    assert assertions.classify_failure("typescript", "TypeError: Cannot read properties of undefined") == "crash"
    assert assertions.classify_failure("rust", "assertion `left == right` failed\n  left: 1\n right: 2") == "assertion"
    assert assertions.classify_failure("rust", "test did not panic as expected") == "assertion"
    assert assertions.classify_failure("rust", "error[E0425]: cannot find value `x`") == "broken"
    assert assertions.classify_failure("rust", "panicked at src/a.rs:3:5:\nattempt to subtract with overflow") == "crash"


def test_passed_count():
    assert assertions.passed_count("python", "1 passed in 0.1s") == 1
    assert assertions.passed_count("python", "no tests ran in 0.01s") == 0
    assert assertions.passed_count("rust", "test result: ok. 0 passed; 0 failed\ntest result: ok. 1 passed;") == 1


CODE = "def first(xs):\n    return xs[0]\n"
TESTS = "from code_under_test import first\n\ndef test_one():\n    assert first([1]) == 1\n"
MUTANT = {"id": 1, "line": 2, "before": "return xs[0]", "after": "return xs[1]",
          "code": "def first(xs):\n    return xs[1]\n"}


def _target():
    return SnippetTarget(CODE, TESTS)


def test_python_verify_accepts_an_assertion_failure():
    ok, why = _target().verify("def test_blitz_1():\n    assert first([1, 2]) == 1\n", MUTANT)
    assert ok, why


def test_python_verify_rejects_a_crash_on_the_mutant():
    # on the mutant first([7]) raises IndexError: a crash, not an assertion -> rejected
    ok, why = _target().verify("def test_blitz_1():\n    first([7])\n", MUTANT)
    assert not ok and "assert" in why.lower()


def test_python_verify_rejects_a_missing_name():
    code = "def test_blitz_1():\n    if first([1, 2]) != 1:\n        undefined_helper()\n"
    ok, why = _target().verify(code, MUTANT)
    assert not ok and ("NameError" in why or "missing" in why)
