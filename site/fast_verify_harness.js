/*
 * The Python side of the fast verifier: a pytest shim + a tiny test runner that run INSIDE
 * MicroPython (WebAssembly, ~0.5 MB), so a fresh AI-written test can be verified long before
 * the ~15 MB Pyodide download finishes. Shared by site_src/fast-verify.js (browser worker) and
 * tests/js/fast_verify.test.mjs (node), so the tested code is the shipped code.
 *
 * The shim implements what the bundled examples' tests actually use: plain asserts and
 * pytest.raises (plus no-op fixture/mark/approx so imports don't fail). The runner collects
 * test_* functions, runs them, and prints machine-readable results:
 *   BLITZ_RESULT total=N passed=N failed=N errors=N
 *   BLITZ_FAIL <name> AssertionError: <message>        (also a traceback, for the proof card)
 *   BLITZ_ERROR <name> <repr>                          (a non-assertion exception)
 */
export const PYTEST_SHIM = `
class _Raises:
    def __init__(self, exc, match=None):
        self.exc = exc
        self.value = None
    def __enter__(self):
        return self
    def __exit__(self, *args):
        if not args or args[0] is None:
            raise AssertionError("DID NOT RAISE " + repr(self.exc))
        exc = args[1] if len(args) >= 2 and args[1] is not None else args[0]
        etype = args[0]
        if etype is not None and not isinstance(exc, etype):
            return False   # wrong exception type: propagate (the test errors out, not a catch)
        if not isinstance(exc, self.exc):
            return False
        self.value = exc
        return True

def raises(exc, match=None):
    return _Raises(exc, match)

def fixture(*a, **k):
    def deco(fn):
        return fn
    if a and callable(a[0]):
        return a[0]
    return deco

def mark(*a, **k):
    def deco(fn):
        return fn
    if a and callable(a[0]):
        return a[0]
    return deco

def approx(x):
    return x

def skip(reason=""):
    raise KeyboardInterrupt
`;

// Before running a small real project's tests: drop its packages from sys.modules (fresh import
// of each version), and give MicroPython a collections.abc if it has none. The stand-in maps each
// ABC to the built-in types it covers (isinstance only; subclassing an ABC is not supported).
export const PREP_FILES = (tops) => `
import sys
for _n in list(sys.modules):
    if _n.split(".")[0] in ${JSON.stringify(tops)}:
        del sys.modules[_n]
try:
    import collections.abc
except ImportError:
    import blitz_abc_stub
    sys.modules["collections.abc"] = blitz_abc_stub
`;

export const ABC_STUB = `
Sequence = (list, tuple, str, bytes, range)
MutableSequence = (list,)
Mapping = (dict,)
MutableMapping = (dict,)
Iterable = (list, tuple, str, bytes, range, dict, set, frozenset)
`;

export const DRIVER = `
import sys
if "" not in sys.path:
    sys.path.append("")
for name in list(sys.modules):
    if name == "code_under_test" or name.startswith("blitz_tests") or name == "pytest":
        del sys.modules[name]
ns = None
try:
    import blitz_tests as _t
    ns = _t.__dict__
except Exception as e:
    sys.print_exception(e)
    print("BLITZ_IMPORT_ERROR " + repr(e))
if ns is not None:
    names = sorted(k for k in ns if k.startswith("test_") and callable(ns[k]))
    passed = 0
    fails = []
    errors = []
    for k in names:
        try:
            ns[k]()
            passed += 1
        except AssertionError as e:
            sys.print_exception(e)
            fails.append((k, str(e)))
        except Exception as e:
            sys.print_exception(e)
            errors.append((k, repr(e)))
    print("BLITZ_RESULT total=%d passed=%d failed=%d errors=%d" % (len(names), passed, len(fails), len(errors)))
    for k, m in fails:
        print("BLITZ_FAIL %s AssertionError: %s" % (k, m))
    for k, m in errors:
        print("BLITZ_ERROR %s %s" % (k, m))
`;
