"""JavaScript / TypeScript support (needs node + npm; skipped otherwise). AI is stubbed."""

import pytest

from blitz import fixer, js_runtime
from blitz.lang import JsLang, merge_js_tests

pytestmark = pytest.mark.skipif(not js_runtime.node_available(), reason="node/npm not installed")

CODE = """export function canVote(age: number): boolean {
  if (age >= 18) return true;
  return false;
}

export function price(base: number, student: boolean): number {
  let total = base - 2;
  if (!student) total += 1;
  return total;
}
"""
TESTS = """import { test, expect } from "vitest";
import { canVote } from "./code_under_test";

test("votes", () => {
  expect(canVote(30)).toBe(true);
  expect(canVote(10)).toBe(false);
});
"""


def test_mutants_have_python_engine_shape_and_skip_types():
    muts = js_runtime.generate_mutants(CODE, "code_under_test.ts")
    assert all(set(m) == {"id", "line", "before", "after", "code"} for m in muts)
    changes = {(m["line"], m["after"].strip()) for m in muts}
    assert (2, "if (age > 18) return true;") in changes
    assert (2, "if (age >= 19) return true;") in changes
    assert (2, "if (age >= 18) return false;") in changes
    assert (8, "if (student) total += 1;") in changes
    assert (8, "if (!student) total -= 1;") in changes
    assert (7, "let total = base + 2;") in changes
    assert len({m["code"] for m in muts}) == len(muts)
    # nothing inside type annotations; formatting of untouched lines is kept
    assert all("number" in m["code"] and m["code"].count("\n") == CODE.count("\n") for m in muts)


def test_operators_and_strings():
    muts = js_runtime.generate_mutants(
        'const ok = a === b && c !== d || e;\nconst s = "x" + y;\n', "x.js")
    afters = {m["after"] for m in muts}
    assert "const ok = a !== b && c !== d || e;" in afters
    assert "const ok = a === b || c !== d || e;" in afters
    assert "const ok = a === b && c !== d && e;" in afters
    assert not any("-" in m["after"] for m in muts if m["line"] == 2)  # string concat isn't arithmetic


def test_detect_language():
    assert js_runtime.detect_language(CODE, TESTS) == "typescript"
    assert js_runtime.detect_language("function f(a) { return a + 1 }\n") == "javascript"
    assert js_runtime.detect_language("def f(x):\n    return x\n") == "python"


def test_snippet_runner_pass_fail_and_eval():
    assert js_runtime.run_snippet_tests(CODE, TESTS, "typescript")[0] == "pass"
    mutant = CODE.replace("age >= 18) return true", "age >= 18) return false")
    assert js_runtime.run_snippet_tests(mutant, TESTS, "typescript")[0] == "fail"
    setup = 'import { canVote } from "./code_under_test";'
    assert js_runtime.eval_on_snippet(CODE, setup, "canVote(18)", "typescript") == "true"
    assert js_runtime.eval_on_snippet(CODE, setup, "(null as any).x", "typescript") == "throws TypeError"


def test_js_lang_rules():
    lang = JsLang("typescript")
    good = 'import { test, expect } from "vitest";\ntest("blitz_4 boundary at 18", () => {\n  expect(canVote(18)).toBe(true);\n});\n'
    assert lang.has_test_named(good, 4) and not lang.has_test_named(good, 5)
    assert not lang.inspects(good)
    assert lang.inspects('vi.mock("./code_under_test");')
    assert lang.inspects('expect(canVote.toString().includes(">=")).toBe(true)')
    assert lang.inspects('vi.spyOn(Math, "round")')
    m = lang.metrics(good, 4)
    assert m["asserts"] == 1 and m["clear_name"] and not m["nondeterministic"]
    assert lang.breaking(good, {"canVote"})[2] == "canVote(18)"


def test_merge_js_tests_unions_imports():
    a = 'import { test, expect } from "vitest";\nimport { canVote } from "./code_under_test";\n\ntest("a", () => {});\n'
    b = 'import { test, expect } from "vitest";\nimport { price } from "./code_under_test";\n\ntest("b", () => {});\n'
    merged = merge_js_tests([a, b])
    assert merged.count('from "vitest"') == 1
    assert 'import { canVote, price } from "./code_under_test";' in merged
    assert 'test("a"' in merged and 'test("b"' in merged


def test_fix_flow_on_typescript_snippet(monkeypatch):
    muts = js_runtime.generate_mutants(CODE, "code_under_test.ts")
    target_m = next(m for m in muts if m["after"].strip() == "if (age > 18) return true;")

    def fake_chat(prompt, step, temperature=None, model=None, group=None):
        mid = target_m["id"]
        return (f'REASON: nobody tests exactly 18.\n```ts\nimport {{ test, expect }} from "vitest";\n'
                f'import {{ canVote }} from "./code_under_test";\n\n'
                f'test("blitz_{mid} exactly 18 can vote", () => {{\n  const age = 18;\n  expect(canVote(age)).toBe(true);\n}});\n```\n',
                {"step": step, "model": "stub", "ms": 1, "tokens": {}})

    monkeypatch.setattr(fixer.ai, "chat", fake_chat)
    summary = fixer.stream_fix(CODE, TESTS, [{"id": target_m["id"]}], None, all_mutants=muts,
                               swarm=1, equivalence=False, language="typescript")
    [res] = summary["results"]
    assert res["verified"]
    assert res["breaking"] == {"call": "canVote(18)", "original": "true", "mutant": "false"}
    assert summary["score_after"] > summary["score_before"]
    assert summary["new_tests_text"].count('from "vitest"') == 1
