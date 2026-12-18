"""Language-specific pieces of the fix flow (Python / TypeScript / JavaScript).

A fixer target carries `lang`; everything else in fixer.py stays language-agnostic:
prompt, test-name check, anti-gaming filter, quality metrics, breaking-input
extraction, equivalence prompt, and the normaliser used to dedupe smart mutants.
"""

import ast
import re

from blitz import js_runtime


class PythonLang:
    name = "python"
    label = "Python"
    framework = "pytest"
    fence = "python"

    def build_prompt(self, info, mutant):
        from blitz.fixer import build_prompt
        return build_prompt(info, mutant)

    def has_test_named(self, code, mid):
        from blitz.fixer import has_test_named
        return has_test_named(code, mid)

    def missing_test_feedback(self, mid):
        return ("Your reply did not include a fenced Python code block that defines "
                f"a test function whose name starts with `test_blitz_{mid}`.")

    def inspects(self, code, module=None):
        from blitz.fixer import inspects_implementation
        return inspects_implementation(code, module)

    def metrics(self, code, mid):
        from blitz.fixer import candidate_metrics
        return candidate_metrics(code, mid)

    def breaking(self, test_code, names):
        from blitz.fixer import extract_breaking_call
        return extract_breaking_call(test_code, names)

    def equiv_prompt(self, info, mutant):
        from blitz.fixer import _EQUIV_TEMPLATE
        return _EQUIV_TEMPLATE.format(module=info["module"], source=info["source"].strip(),
                                      line=mutant["line"], before=mutant["before"].strip(),
                                      after=mutant["after"].strip())

    def normalize(self, code):
        """Canonical form for dedupe; raises SyntaxError if it doesn't parse."""
        return ast.unparse(ast.parse(code))


PYTHON = PythonLang()


_JS_PROMPT = """You are helping improve a {framework} test suite ({label}) using mutation testing.

The module under test is imported from `{module}`. Here is its original source:

```{fence}
{source}
```

Here are the existing tests:

```{fence}
{tests}
```

A "mutant" is a copy of that module with exactly one small change. In this mutant, line {line} was changed:

- original line: {before}
- mutated line:  {after}

The existing tests have a gap: they still PASS against the mutant, so they cannot tell the original code apart from the mutated code.

Write ONE new {framework} test named `blitz_{id}` plus a short description, i.e. `test("blitz_{id} <what it checks>", () => {{ ... }})`, that:
- {import_hint}
- PASSES when run against the original code above
- FAILS when run against the mutant (the same code, except line {line} reads `{after}` instead of `{before}`)
- must fail on the mutant because of an explicit `expect(...)` assertion: assert on the returned value, and when the correct behaviour is an exception assert it with `expect(() => ...).toThrow(...)`. A test that fails because the code threw an unexpected error (TypeError, ReferenceError, ...) is rejected
- is deterministic: no Math.random, Date.now/new Date(), timers or network
- tests observable BEHAVIOUR only: call the code and check results with `expect(...)`, returned values, thrown errors or state; never read source files, never call `.toString()` on functions, never mock or spy on the module under test (`vi.mock`, `jest.mock`, `spyOn` of its exports) and never patch globals or built-ins

Also explain in one plain-English sentence why the existing tests missed this bug (e.g. "Your tests never check an order of exactly 50.00."), and in one more plain-English sentence what would go wrong for a user if this bug shipped (e.g. "A $50.00 order would be charged shipping it should get free.").

Reply in exactly this format and nothing else:

REASON: <one plain-English sentence>
MATTERS: <one plain-English sentence: what goes wrong for a user if this bug ships>

```{fence}
<the import lines and the single test, nothing else>
```"""

_JS_EQUIV = """You are reviewing a mutation-testing result for this {label} module (imported from `{module}`):

```{fence}
{source}
```

Mutant: line {line} changed from `{before}` to `{after}`. No test could be found that passes on the original and fails on the mutant.

Is this mutant EQUIVALENT (behaves identically to the original for every possible input)?

Reply with STRICT JSON only (no prose, no markdown):
{{"equivalent": true or false, "why": "<one short sentence>", "setup": "<{label} import lines, e.g. import {{ f }} from \\"{module}\\"; may be empty>", "call": "<one {label} expression that returns a different value (or throws differently) on the mutant than on the original; empty string if equivalent>"}}"""

_JS_BAD = re.compile(r"\bMath\.random\b|\bDate\.now\b|\bnew Date\(\s*\)|\bsetTimeout\b|\bsetInterval\b|\bfetch\(")
_JS_INSPECT = re.compile(
    r"\breadFileSync\b|\breadFile\(|\bFunction\.prototype\b|\.toString\(\)\s*\.\s*(includes|match|indexOf|search)\b"
    r"|\b(vi|jest)\.(mock|doMock|unmock)\(|\b(vi|jest)\.spyOn\(\s*(Math|Date|Number|String|Array|Object|JSON|"
    r"globalThis|global|window|console|process)\b|\bglobalThis\.\w+\s*=[^=]|\bObject\.defineProperty\(\s*(globalThis|global)"
    r"|\brequire\.cache\b|__filename|import\.meta\.url")


class JsLang:
    fence_by_lang = {"typescript": "ts", "javascript": "js"}

    def __init__(self, name="typescript", framework="vitest"):
        self.name = name
        self.label = "TypeScript" if name == "typescript" else "JavaScript"
        self.framework = framework
        self.fence = self.fence_by_lang[name]
        self.test_filename = "blitz.test.ts" if name == "typescript" else "blitz.test.js"

    def build_prompt(self, info, mutant):
        return _JS_PROMPT.format(
            framework=self.framework.capitalize(), label=self.label, module=info["module"], fence=self.fence,
            source=info["source"].strip(), tests=(info["tests"] or "").strip(), import_hint=info["import_hint"],
            line=mutant["line"], before=mutant["before"].strip(), after=mutant["after"].strip(), id=mutant["id"])

    def has_test_named(self, code, mid):
        return bool(code and re.search(rf"\b(?:test|it)(?:\.\w+)?\s*\(\s*['\"`]blitz_{mid}\b", code))

    def missing_test_feedback(self, mid):
        return (f"Your reply did not include a fenced {self.fence} code block with a test whose title starts "
                f"with `blitz_{mid}` (e.g. test(\"blitz_{mid} boundary\", () => {{ ... }})).")

    def inspects(self, code, module=None):
        code = code or ""
        if _JS_INSPECT.search(code):
            return True
        if module and re.search(rf"\b(vi|jest)\.spyOn\(\s*\w+\s*,", code):
            # spying on an import from the module under test (`import * as m from "<module>"`)
            ns = re.search(rf"import\s+\*\s+as\s+(\w+)\s+from\s+['\"]{re.escape(module)}['\"]", code)
            if ns and re.search(rf"\b(vi|jest)\.spyOn\(\s*{ns.group(1)}\s*,", code):
                return True
        return False

    def metrics(self, code, mid):
        lines = [l for l in code.splitlines() if l.strip() and not l.strip().startswith("//")]
        title = re.search(rf"['\"`](blitz_{mid}[^'\"`]*)['\"`]", code)
        return {
            "lines": len(lines),
            "asserts": len(re.findall(r"\bexpect\(", code)),
            "nondeterministic": bool(_JS_BAD.search(code)),
            "clear_name": bool(title and len(title.group(1).strip()) > len(f"blitz_{mid}") + 2),
        }

    def breaking(self, test_code, names):
        return js_runtime.breaking_call(test_code, self.test_filename, names)

    def equiv_prompt(self, info, mutant):
        return _JS_EQUIV.format(label=self.label, module=info["module"], fence=self.fence,
                                source=info["source"].strip(), line=mutant["line"],
                                before=mutant["before"].strip(), after=mutant["after"].strip())

    def normalize(self, code):
        ok, norm = js_runtime.parse_check(code, "x.ts" if self.name == "typescript" else "x.js")
        if not ok:
            raise SyntaxError(norm)
        return norm


def get_lang(name, framework="vitest"):
    if not name or name == "python":
        return PYTHON
    if name == "rust":
        from blitz.rust_lang import RUST
        return RUST
    return JsLang(name, framework)


# --- merging JS test snippets into one file (for display / writing) -------------------------

_IMPORT_RE = re.compile(r"^\s*import\s+(?P<what>.+?)\s+from\s+(?P<q>['\"])(?P<src>[^'\"]+)(?P=q)\s*;?\s*$")
_REQUIRE_RE = re.compile(r"^\s*(?:const|let|var)\s*\{(?P<names>[^}]*)\}\s*=\s*require\(\s*(?P<q>['\"])(?P<src>[^'\"]+)(?P=q)\s*\)\s*;?\s*$")
_REQUIRE_ANY_RE = re.compile(r"^\s*(?:const|let|var)\s+\w+\s*=\s*require\(")


def merge_js_tests(texts, header=None):
    """Combine JS/TS test snippets: one import per source with the union of named imports."""
    named, other_imports, bodies, seen = {}, [], [], set()
    required, req_order = {}, []
    order = []
    for text in texts:
        body = []
        for line in (text or "").splitlines():
            r = _REQUIRE_RE.match(line)
            if r:
                src = r.group("src")
                if src not in required:
                    required[src] = []
                    req_order.append(src)
                for part in r.group("names").split(","):
                    part = part.strip()
                    if part and part not in required[src]:
                        required[src].append(part)
                continue
            if _REQUIRE_ANY_RE.match(line):
                if line.strip() not in other_imports:
                    other_imports.append(line.strip())
                continue
            m = _IMPORT_RE.match(line)
            if m:
                what, src = m.group("what").strip(), m.group("src")
                brace = re.fullmatch(r"\{(.*)\}", what)
                if brace:
                    if src not in named:
                        named[src] = []
                        order.append(src)
                    for part in brace.group(1).split(","):
                        part = part.strip()
                        if part and part not in named[src]:
                            named[src].append(part)
                    continue
                if line.strip() not in other_imports:
                    other_imports.append(line.strip())
                continue
            body.append(line)
        chunk = "\n".join(body).strip("\n")
        if not chunk.strip():
            continue
        # identical test bodies (the swarm often writes the same check for neighbouring mutants)
        # catch the same bugs: keep the first one
        key = re.sub(r"\s+", " ", re.sub(r"(\b(?:test|it)\s*\(\s*)(['\"`]).*?\2", r'\1""', chunk, count=1))
        if key in seen:
            continue
        seen.add(key)
        bodies.append(chunk)
    imports = ([f'import {{ {", ".join(named[s])} }} from "{s}";' for s in order] + other_imports
               + [f'const {{ {", ".join(required[s])} }} = require("{s}");' for s in req_order])
    out = (header + "\n\n" if header else "") + "\n".join(imports) + "\n\n" + "\n\n".join(bodies) + "\n"
    return out
