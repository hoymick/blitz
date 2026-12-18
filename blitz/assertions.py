"""Why did a generated test fail (on the mutant)? A verified test must fail by ASSERTION.

Blitz keeps a candidate test only when it passes on the original code (with at least one test
actually run) and fails on the mutant by an explicit assertion:
  - Python: assert / AssertionError, pytest.raises / warns that did not fire, pytest.fail()
  - TypeScript / JavaScript: expect(...) / toThrow() assertion failures (AssertionError)
  - Rust: assert! / assert_eq! / assert_ne! failures, #[should_panic] that did not panic
A failure caused by a missing symbol / import / attribute, a compile error, or an unexpected
crash (TypeError, KeyError, an unwrap() on Err, arithmetic overflow, ...) is rejected.
"""

import re

_BROKEN_PY = re.compile(r"\b(NameError|ImportError|ModuleNotFoundError|AttributeError|SyntaxError|IndentationError)\b"
                        r"|ERROR collecting|errors? during collection")
_ASSERT_PY = re.compile(r"AssertionError|^E\s+assert\b|\s- assert\b|DID NOT RAISE|DID NOT WARN|^E\s+Failed:", re.M)

_BROKEN_JS = re.compile(r"\b(ReferenceError|SyntaxError)\b|is not defined|is not a function|is not a constructor"
                        r"|Cannot find module|Failed to load|Transform failed|Cannot destructure")
_ASSERT_JS = re.compile(r"AssertionError|expect\(received\)|toThrow")

_BROKEN_RS = re.compile(r"error\[E\d+\]|could not compile|unresolved import|cannot find (macro|function|type|value)")
_ASSERT_RS = re.compile(r"assertion `left (==|!=) right` failed|assertion failed|did not panic as expected")


def classify_failure(language, out):
    """'assertion' | 'broken' | 'crash' for a run that FAILED. Only 'assertion' is accepted."""
    text = out or ""
    if language == "python":
        if _BROKEN_PY.search(text):
            return "broken"
        return "assertion" if _ASSERT_PY.search(text) else "crash"
    if language in ("typescript", "javascript", "js", "ts"):
        if _BROKEN_JS.search(text):
            return "broken"
        return "assertion" if _ASSERT_JS.search(text) else "crash"
    if _BROKEN_RS.search(text):
        return "broken"
    return "assertion" if _ASSERT_RS.search(text) else "crash"


def passed_count(language, out):
    """How many tests passed in a run (0 if none)."""
    text = out or ""
    if language == "python":
        return sum(int(x) for x in re.findall(r"\b(\d+) passed\b", text))
    if language in ("typescript", "javascript", "js", "ts"):
        m = re.search(r"Tests\s+(?:\d+ failed \| )?(\d+) passed", text)
        return int(m.group(1)) if m else 0
    return sum(int(x) for x in re.findall(r"test result: \w+\. (\d+) passed", text))


def rejection(language, kind):
    """Feedback for the model when a candidate fails on the mutant for the wrong reason."""
    if language == "python":
        if kind == "broken":
            return ("The test failed on the MUTANT code because of a missing name, import or attribute "
                    "(NameError / ImportError / AttributeError), not an assertion. Only import things that "
                    "exist in the original code and assert on the behaviour with `assert ...` (or "
                    "`pytest.raises(...)` when the correct behaviour is an exception).")
        return ("The test failed on the MUTANT code with an uncaught exception instead of an assertion. "
                "Write an explicit assertion (`assert ...`) on the result; when the correct behaviour is an "
                "exception, assert it with `pytest.raises(...)`. Tests that crash are not accepted.")
    if language in ("typescript", "javascript", "js", "ts"):
        if kind == "broken":
            return ("The test failed on the MUTANT code because of a missing symbol or import "
                    "(ReferenceError / not a function / cannot find module), not an assertion. Import only what "
                    "exists in the original code and assert with `expect(...)`.")
        return ("The test failed on the MUTANT code with an uncaught exception instead of an assertion. "
                "Write an explicit `expect(...)` assertion on the result; when the correct behaviour is an "
                "exception, assert it with `expect(() => ...).toThrow(...)`. Tests that crash are not accepted.")
    if kind == "broken":
        return ("The test did not compile on the MUTANT code, or used a missing symbol. Only use items that "
                "exist in the original code and assert with `assert!`, `assert_eq!` or `assert_ne!`.")
    return ("The test panicked on the MUTANT code instead of failing an assertion (for example an unwrap() on "
            "Err, an index out of bounds or an arithmetic overflow). Write an explicit assertion with "
            "`assert!`, `assert_eq!` or `assert_ne!` (or `#[should_panic]` when the correct behaviour is a "
            "panic). Tests that crash are not accepted.")
