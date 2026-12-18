"""Fix-flow target for pasted JS/TS snippets (module = ./code_under_test, Vitest).

Same interface as fixer.SnippetTarget. Candidates are verified alone (one test file); the
re-score runs the existing tests plus every verified test as separate files, so their
imports never collide.
"""

from concurrent.futures import ThreadPoolExecutor

from blitz import js_runtime
from blitz.lang import get_lang, merge_js_tests

MAX_PARALLEL = 6          # vitest processes are heavier than pytest ones
_STATUS_MAP = {"fail": "caught", "pass": "missed", "timeout": "timeout"}


class JsSnippetTarget:
    kind = "snippet"

    def __init__(self, code, tests, language="typescript"):
        self.code = code
        self.tests = tests
        self.language = language
        self.lang = get_lang(language, "vitest")

    def prompt_info(self, mutant):
        return {
            "source": self.code, "tests": self.tests, "module": "./code_under_test",
            "import_hint": ('imports `test` and `expect` from "vitest" and what it needs from '
                            '"./code_under_test" (e.g. `import { test, expect } from "vitest";`)'),
        }

    def verify(self, test_code, mutant):
        status, output = js_runtime.run_snippet_tests(self.code, test_code, self.language)
        if status != "pass":
            return False, ("The new test does not pass on the ORIGINAL code "
                           f"(vitest status: {status}). Output:\n{(output or '')[-1200:].strip()}")
        from blitz import assertions
        if assertions.passed_count("typescript", output) < 1:
            return False, "No test ran on the ORIGINAL code (0 tests passed)."
        status_mut, out_mut = js_runtime.run_snippet_tests(mutant["code"], test_code, self.language)
        if status_mut != "fail":
            return False, ("The new test still passes on the MUTANT code, so it does not catch the bug. "
                           "Make sure it checks a value where the original and the mutated line behave differently.")
        kind = assertions.classify_failure("typescript", out_mut)
        if kind != "assertion":
            return False, assertions.rejection("typescript", kind)
        return True, ""

    def combine(self, test_codes):
        if not test_codes:
            return self.tests
        return merge_js_tests([self.tests, *test_codes])

    def rescore(self, mutants, verified_results):
        files = [self.tests] + [r["test_code"] for r in verified_results]
        with ThreadPoolExecutor(max_workers=getattr(self, "max_workers", MAX_PARALLEL)) as pool:
            return list(pool.map(
                lambda m: _STATUS_MAP[js_runtime.run_snippet_tests(m["code"], files, self.language)[0]], mutants))

    def compare(self, setup, call, mutant):
        original = js_runtime.eval_on_snippet(self.code, setup, call, self.language)
        mutated = js_runtime.eval_on_snippet(mutant["code"], setup, call, self.language)
        if original is None or mutated is None:
            return None
        return original, mutated

    def module_names(self):
        return js_runtime.exported_names(self.code, js_runtime.snippet_filename(self.language))
