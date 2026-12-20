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


def test_parse_check_and_web_syntax_errors():
    from blitz.web import _syntax_error
    assert js_runtime.parse_check(CODE, "code_under_test.ts")[0] is True
    ok, err = js_runtime.parse_check("export function (", "code_under_test.ts")
    assert ok is False and err
    assert _syntax_error(CODE, TESTS, "typescript") is None
    assert "not valid TypeScript" in _syntax_error("export function (", TESTS, "typescript")["error"]
    lang = JsLang("typescript")
    assert lang.normalize("const a = 1; // x") == lang.normalize("const  a=1;")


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
    a = 'import { test, expect } from "vitest";\nimport { canVote } from "./code_under_test";\n\ntest("a", () => { expect(canVote(1)).toBe(false); });\n'
    b = 'import { test, expect } from "vitest";\nimport { price } from "./code_under_test";\n\ntest("b", () => { expect(price(5, true)).toBe(3); });\n'
    merged = merge_js_tests([a, b])
    assert merged.count('from "vitest"') == 1
    assert 'import { canVote, price } from "./code_under_test";' in merged
    assert 'test("a"' in merged and 'test("b"' in merged
    c = 'import { test, expect } from "vitest";\ntest("blitz_8 same check", () => {\n  expect(f(21)).toBe(62);\n});\n'
    d = 'import { test, expect } from "vitest";\ntest("blitz_9 other title", () => {\n  expect(f(21)).toBe(62);\n});\n'
    assert merge_js_tests([c, d]).count("test(") == 1
    e = 'const { grade } = require("../lib/grade");\n\ntest("blitz_0 x", () => { expect(grade(0)).toBe("F"); });\n'
    f = 'const { grade, passed } = require("../lib/grade");\ntest("blitz_1 y", () => { expect(passed(50)).toBe(true); });\n'
    cjs = merge_js_tests([e, f])
    assert cjs.count("require(") == 1 and 'const { grade, passed } = require("../lib/grade");' in cjs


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


# --- project mode (Vitest) -------------------------------------------------------------------

@pytest.fixture()
def jsproj(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "test").mkdir()
    (tmp_path / "package.json").write_text(
        '{"name": "fees", "version": "1.0.0", "type": "module", "private": true,'
        ' "scripts": {"test": "vitest run"}, "devDependencies": {"vitest": "5.1.2"}}\n')
    (tmp_path / "src" / "fees.ts").write_text(
        "export function shippingFee(weightKg: number, express = false): number {\n"
        "  let fee = 5 + 2 * weightKg;\n"
        "  if (weightKg > 20) fee += 15;\n"
        "  if (express) fee = fee * 2;\n"
        "  return fee;\n"
        "}\n")
    (tmp_path / "src" / "other.ts").write_text("export const twice = (x: number) => x * 2;\n")
    (tmp_path / "test" / "fees.test.ts").write_text(
        'import { test, expect } from "vitest";\nimport { shippingFee } from "../src/fees";\n\n'
        'test("basic", () => {\n  expect(shippingFee(3)).toBe(11);\n});\n')
    (tmp_path / ".env").write_text("FIREWORKS_API_KEY=fw_secret\n")
    return tmp_path


def test_open_project_picks_js_and_judges_with_vitest(jsproj):
    from blitz.js_project import JsProject
    from blitz.project import open_project, run_project
    p = open_project(jsproj, include=["fees.ts"])
    assert isinstance(p, JsProject) and p.framework == "vitest"
    out = run_project(jsproj, include=["fees.ts"])
    run = out["run"]
    assert run["total"] >= 8 and 0 < run["caught"] < run["total"]
    assert {m["file"] for m in out["mutants"]} == {"src/fees.ts"}


def test_js_project_fix_flow_verifies_and_writes_next_to_tests(jsproj, monkeypatch):
    from blitz.project import fix_project, open_project
    p = open_project(jsproj, include=["fees.ts"])
    try:
        p.setup()
        assert not (p.ws.base / ".env").exists()          # secrets never reach the workspace
        assert p.file_tests  == {} and p.test_imports["test/fees.test.ts"] == {"src/fees.ts"}
        p.plan()
        p.file_baselines()
        p.run()
        assert p.file_tests["src/fees.ts"] == ["test/fees.test.ts"]
        boundary = next(m for m in p.judged if m["status"] == "missed" and m["after"].strip() == "if (weightKg >= 20) fee += 15;")

        def fake_chat(prompt, step, temperature=None, model=None, group=None):
            assert 'from "../src/fees"' in prompt
            return (f'REASON: 20 kg is never tested.\n```ts\nimport {{ test, expect }} from "vitest";\n'
                    f'import {{ shippingFee }} from "../src/fees";\n\n'
                    f'test("blitz_{boundary["id"]} no surcharge at exactly 20 kg", () => {{\n'
                    f'  expect(shippingFee(20)).toBe(45);\n}});\n```\n',
                    {"step": step, "model": "stub", "ms": 1, "tokens": {}})

        monkeypatch.setattr(fixer.ai, "chat", fake_chat)
        summary = fix_project(p, swarm=1, mutant_ids={boundary["id"]})
        [res] = summary["results"]
        assert res["verified"]
        assert res["breaking"] == {"call": "shippingFee(20)", "original": "45", "mutant": "60"}
        assert list(summary["new_test_files"]) == ["test/blitz_fees.test.ts"]
        assert summary["score_after"] > summary["score_before"]
    finally:
        p.cleanup()


def test_js_baseline_quarantines_failing_test_files(jsproj):
    # a test file that already fails on the unmodified code: quarantined (excluded from judging,
    # listed as failing before Blitz ran) and the run completes instead of aborting. The file
    # imports src/fees, so if it were still judged every mutant would look caught.
    (jsproj / "test" / "broken.test.ts").write_text(
        'import { test, expect } from "vitest";\nimport { shippingFee } from "../src/fees";\n\n'
        'test("already broken", () => {\n  expect(shippingFee(3)).toBe(999);\n});\n')
    from blitz.project import ProjectError, run_project
    from blitz.report import render
    out = run_project(jsproj, include=["fees.ts"])
    assert out["baseline_failures"] == ["test/broken.test.ts"]
    run = out["run"]
    assert run["total"] >= 8 and 0 < run["caught"] < run["total"]   # not everything "caught"
    assert "failed before Blitz ran" in render(out) and "broken.test.ts" in render(out)


def test_js_baseline_aborts_when_nothing_passes(jsproj):
    (jsproj / "test" / "fees.test.ts").write_text(
        'import { test, expect } from "vitest";\nimport { shippingFee } from "../src/fees";\n\n'
        'test("broken", () => {\n  expect(shippingFee(3)).toBe(999);\n});\n')
    from blitz.project import ProjectError, run_project
    with pytest.raises(ProjectError, match="don't pass before mutation"):
        run_project(jsproj, include=["fees.ts"])


def test_classify_mutants_type_only_and_comment_only():
    src = ("export interface Opts {\n  default?: Resolvable<string>;\n}\n\n"
           "export function run(opts: Opts): string {\n  // note\n  return opts.default ?? \"x\";\n}\n")
    codes = [
        src.replace("default?: Resolvable<string>;", "default?: Resolvable<number>;"),
        src.replace("// note", "// other"),
        src.replace('?? "x"', '?? "y"'),
    ]
    assert js_runtime.classify_mutants(src, "src/types.ts", codes) == ["type-only", "docstring-only", None]


def test_js_plan_excludes_type_only_mutants_unless_typechecked(tmp_path, monkeypatch):
    from blitz import js_project as jp
    (tmp_path / "src").mkdir()
    (tmp_path / "test").mkdir()
    (tmp_path / "package.json").write_text(
        '{"name": "t", "version": "1.0.0", "type": "module", "private": true,'
        ' "scripts": {"test": "vitest run"}, "devDependencies": {"vitest": "5.1.2"}}\n')
    (tmp_path / "src" / "types.ts").write_text(
        "export interface Opts {\n  default?: Resolvable<string>;\n}\n\n"
        "export function clamp(x: number) {\n  if (x > 10) return 10;\n  return x;\n}\n\n"
        "export function run(opts: Opts): string {\n  // note\n  return opts.default ?? \"x\";\n}\n")
    (tmp_path / "test" / "types.test.ts").write_text(
        'import { test, expect } from "vitest";\nimport { clamp, run } from "../src/types";\n\n'
        'test("clamp and run", () => {\n  expect(clamp(3)).toBe(3);\n  expect(run({})).toBe("x");\n});\n')
    before = "  default?: Resolvable<string>;"
    after = "  default?: Resolvable<number>;"

    def fake_smart(code, chat_fn, start_id=0, existing_codes=(), **kw):
        return ([{"id": 0, "line": 2, "before": before, "after": after, "why": "type", "smart": True,
                  "code": code.replace(before, after)}], None, None)

    monkeypatch.setattr(jp, "generate_smart_mutants", fake_smart)
    monkeypatch.setattr(jp.ai, "is_enabled", lambda: True)
    p = jp.JsProject(tmp_path)
    p.plan(smart=True)
    ex = [m for m in p.mutants if m.get("smart")]
    assert len(ex) == 1 and ex[0].get("excluded") == "type-only"
    assert any(m["status"] if "status" in m else not m.get("excluded") for m in p.mutants)
    # typecheck enabled without any type tests evaluates nothing: still excluded
    (tmp_path / "vitest.config.ts").write_text(
        "export default { test: { typecheck: { enabled: true } } };\n")
    assert jp.typecheck_enabled(tmp_path) is False
    p2 = jp.JsProject(tmp_path)
    p2.plan(smart=True)
    assert [m.get("excluded") for m in p2.mutants if m.get("smart")] == ["type-only"]
    # a type test file (vitest default include *.test-d.ts): the type checker evaluates them
    (tmp_path / "test" / "types.test-d.ts").write_text(
        'import { expectTypeOf } from "vitest";\nimport { run } from "../src/types";\n'
        'expectTypeOf(run).toBeFunction();\n')
    assert jp.typecheck_enabled(tmp_path) is True
    p3 = jp.JsProject(tmp_path)
    p3.plan(smart=True)
    ex3 = [m for m in p3.mutants if m.get("smart")]
    assert len(ex3) == 1 and "excluded" not in ex3[0]
