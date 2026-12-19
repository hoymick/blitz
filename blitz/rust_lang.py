"""Rust support: tree-sitter-rust mutants, a snippet runner, and the language rules for the fix flow.

Parsing uses tree-sitter-rust from Python (no compile step), and every mutant is a byte-range
splice on the original source, so formatting is kept. Mutants that don't compile are dropped by
the caller (they get the status "uncompiled" and are not counted).

Snippet convention (the web example and tests): `code` is the Rust module; `tests` is the inner
body of a test module that gets appended as

    #[cfg(test)]
    mod blitz_existing_tests {
        use super::*;
        <tests>
    }
"""

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from blitz.runner import safe_env

RUST_TEST_TIMEOUT_SECONDS = 90
FLIP = {">=": ">", ">": ">=", "<=": "<", "<": "<=", "==": "!=", "!=": "==", "+": "-", "-": "+",
        "+=": "-=", "-=": "+=", "&&": "||", "||": "&&"}
CHECKED = {"checked_add": "+", "checked_sub": "-", "checked_mul": "*", "checked_div": "/"}

_lock = threading.Lock()
_parser = None
_warm = None            # (dir, target_dir) of a warm snippet crate


def available():
    return shutil.which("cargo") is not None and shutil.which("rustc") is not None


def _get_parser():
    global _parser
    with _lock:
        if _parser is None:
            import tree_sitter_rust
            from tree_sitter import Language, Parser
            _parser = Parser(Language(tree_sitter_rust.language()))
        return _parser


def parse(code):
    return _get_parser().parse(code.encode("utf-8"))


# --- mutants ------------------------------------------------------------------------------------

def _text(code_bytes, node):
    return code_bytes[node.start_byte:node.end_byte].decode("utf-8")


def _line_of(code_bytes, byte_offset):
    return code_bytes.count(b"\n", 0, byte_offset) + 1


def _is_test_item(node, code_bytes):
    """A mod/function item carrying #[cfg(test)] / #[test] is never mutated."""
    prev = node.prev_named_sibling
    if prev is not None and prev.type == "attribute_item" and "test" in _text(code_bytes, prev):
        return True
    if node.type == "mod_item":
        name = node.child_by_field_name("name")
        if name is not None and _text(code_bytes, name) == "tests":
            return True
    return False


# Nodes we never descend into: macro token trees, attributes, use/type/struct declarations.
_OPAQUE = {"macro_invocation", "attribute_item", "use_declaration", "struct_item", "enum_item", "trait_item",
           "type_arguments", "array_type", "range_pattern", "slice_pattern", "match_pattern", "const_parameter",
           "line_comment", "block_comment"}


def _sites(code_bytes, tree):
    """[(start, end, replacement, kind)] byte-range edits, one change each."""
    sites = []

    def visit(node, in_block):
        t = node.type
        if t in _OPAQUE:
            return
        if t in ("function_item", "mod_item") and _is_test_item(node, code_bytes):
            return
        now = in_block or t == "block"
        if now:
            op = node.child_by_field_name("operator")
            if t == "binary_expression" and op is not None:
                o = _text(code_bytes, op)
                if o in FLIP and o in (">=", ">", "<=", "<", "==", "!=", "&&", "||", "+", "-"):
                    left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
                    stringy = any(x is not None and _text(code_bytes, x).lstrip().startswith(('"', "format!(", "String::"))
                                  for x in (left, right))
                    if not (o in ("+", "-") and stringy):
                        sites.append((op.start_byte, op.end_byte, FLIP[o], "binary " + o))
            elif t == "compound_assignment_expr" and op is not None and _text(code_bytes, op) in ("+=", "-="):
                sites.append((op.start_byte, op.end_byte, FLIP[_text(code_bytes, op)], "assign"))
            elif t == "boolean_literal":
                txt = _text(code_bytes, node)
                if txt in ("true", "false"):
                    sites.append((node.start_byte, node.end_byte, "false" if txt == "true" else "true", "bool"))
            elif t == "integer_literal":
                txt = _text(code_bytes, node)
                if re.fullmatch(r"\d+", txt):
                    sites.append((node.start_byte, node.end_byte, str(int(txt) + 1), "int"))
            elif t == "unary_expression" and op is not None and _text(code_bytes, op) == "!":
                arg = node.child_by_field_name("argument") or (node.children[1] if len(node.children) > 1 else None)
                if arg is not None:
                    sites.append((node.start_byte, node.end_byte, _text(code_bytes, arg), "not"))
            elif t == "call_expression":
                fn = node.child_by_field_name("function")
                args = node.child_by_field_name("arguments")
                if fn is not None and fn.type == "identifier" and _text(code_bytes, fn) in ("Ok", "Err"):
                    name = _text(code_bytes, fn)
                    sites.append((fn.start_byte, fn.end_byte, "Err" if name == "Ok" else "Ok", "ok/err"))
                elif fn is not None and fn.type == "field_expression":
                    field = fn.child_by_field_name("field")
                    recv = fn.child_by_field_name("value")
                    fname = _text(code_bytes, field) if field is not None else ""
                    if fname in ("min", "max"):
                        sites.append((field.start_byte, field.end_byte, "max" if fname == "min" else "min", "min/max"))
                    elif fname in CHECKED and args is not None and recv is not None:
                        inner = [_text(code_bytes, c) for c in args.named_children]
                        if len(inner) == 1:
                            repl = f"Some(({_text(code_bytes, recv)}) {CHECKED[fname]} ({inner[0]}))"
                            sites.append((node.start_byte, node.end_byte, repl, "checked"))
            elif t == "if_expression":
                cons = node.child_by_field_name("consequence")
                alt = node.child_by_field_name("alternative")
                if cons is not None and alt is None and cons.type == "block":
                    # guard removal: an `if` / `if let` with no `else` whose block ends in an early
                    # exit (`return ...`, `break`, `continue`) is removed, i.e. the check never
                    # fires (the "remove conditional" operator of PIT / Stryker's block removal,
                    # limited to early-exit guards). Removals that don't compile are dropped later.
                    stmts = [c for c in cons.named_children if c.type not in ("line_comment", "block_comment")]
                    exit_node = None
                    if stmts and len(stmts) <= 2:
                        last = stmts[-1]
                        inner = last.named_children if last.type == "expression_statement" else [last]
                        if inner and inner[0].type in ("return_expression", "break_expression", "continue_expression"):
                            exit_node = inner[0]
                    if exit_node is not None:
                        parent = node.parent
                        target = parent if (parent is not None and parent.type == "expression_statement") else node
                        line_start = code_bytes.rfind(b"\n", 0, target.start_byte) + 1
                        nl = code_bytes.find(b"\n", line_start)
                        orig_line = code_bytes[line_start:nl if nl != -1 else len(code_bytes)].decode("utf-8")
                        # the block is replaced in place (an empty block keeps the statement
                        # position valid inside expressions and match arms)
                        sites.append((target.start_byte, target.end_byte,
                                      f"{{}} // check removed: {orig_line.strip()}", "guard"))
        for child in node.children:
            visit(child, now)

    visit(tree.root_node, False)
    return sites


def _apply(code_bytes, start, end, repl):
    return (code_bytes[:start] + repl.encode("utf-8") + code_bytes[end:]).decode("utf-8")


def generate_mutants(code):
    """Same mutant JSON as the Python engine: [{id, line, before, after, code}]."""
    tree = parse(code)
    if tree.root_node.has_error:
        raise SyntaxError("not valid Rust")
    code_bytes = code.encode("utf-8")
    lines = code.splitlines() if hasattr(code, "splitlines") else code.splitlines()
    seen = {code}
    out = []
    for start, end, repl, kind in sorted(_sites(code_bytes, tree), key=lambda s: s[0]):
        mutated = _apply(code_bytes, start, end, repl)
        if mutated in seen:
            continue
        seen.add(mutated)
        line = _line_of(code_bytes, start)
        mlines = mutated.splitlines()
        i = line - 1
        while i < len(lines) and i < len(mlines) and lines[i] == mlines[i]:
            i += 1
        before = lines[i] if i < len(lines) else ""
        after = mlines[i] if i < len(mlines) else ""
        if kind == "guard":  # the removed line becomes a comment on the same line
            before = lines[line - 1]
            after = mlines[line - 1]
        out.append({"id": len(out), "line": line, "before": before, "after": after, "code": mutated})
    return out


def normalize(code):
    """Token text joined by spaces (comments dropped): canonical form for dedupe."""
    tree = parse(code)
    if tree.root_node.has_error:
        raise SyntaxError("not valid Rust")
    b = code.encode("utf-8")
    tokens, stack = [], [tree.root_node]
    while stack:
        n = stack.pop()
        if n.type in ("line_comment", "block_comment"):
            continue
        if n.child_count == 0:
            if b[n.start_byte:n.end_byte].strip():
                tokens.append(b[n.start_byte:n.end_byte].decode("utf-8"))
        else:
            stack.extend(reversed(n.children))
    return " ".join(tokens)


def function_names(code):
    tree = parse(code)
    b = code.encode("utf-8")
    names, stack = set(), [tree.root_node]
    while stack:
        n = stack.pop()
        if n.type == "function_item":
            name = n.child_by_field_name("name")
            if name is not None:
                names.add(_text(b, name))
        stack.extend(n.children)
    return names


def public_api(code, limit=60):
    """Signatures of the file's public items (`pub fn` with its parameters and return type, `pub
    struct` / `enum` / `trait` / `type` / `const` heads), one per line, bodies left out."""
    tree = parse(code)
    b = code.encode("utf-8")
    out = []
    for n in _walk(tree.root_node):
        if n.type not in ("function_item", "struct_item", "enum_item", "trait_item", "type_item", "const_item"):
            continue
        vis = next((c for c in n.children if c.type == "visibility_modifier"), None)
        owner = n.parent.parent if n.parent is not None and n.parent.type == "declaration_list" else None
        trait_impl = (n.type == "function_item" and owner is not None and owner.type == "impl_item"
                      and owner.child_by_field_name("trait") is not None)
        # public items, and the methods of trait impls (`impl FromStr for Version`): callable from
        # outside through the trait even though they carry no `pub`
        if not trait_impl and (vis is None or _text(b, vis).strip() != "pub"):
            continue
        if _is_test_item(n, b):
            continue
        body = n.child_by_field_name("body")
        end = body.start_byte if body is not None else n.end_byte
        head = " ".join(_text(b, n)[: end - n.start_byte].split())
        if n.type == "function_item" and owner is not None and owner.type == "impl_item":
            ty, tr = owner.child_by_field_name("type"), owner.child_by_field_name("trait")
            on = (f"{_text(b, tr)} for " if tr is not None else "") + (_text(b, ty) if ty is not None else "?")
            head = f"impl {on} {{ {head} }}"
        elif n.type in ("struct_item", "enum_item", "trait_item"):
            head = head.rstrip("{ ").rstrip()
        out.append(head.rstrip(";") + (";" if n.type in ("type_item", "const_item") else ""))
        if len(out) >= limit:
            break
    return "\n".join(out)


def test_functions(code):
    """[(name, source text)] of the `#[test]` functions in a Rust file (attribute included)."""
    try:
        tree = parse(code)
    except Exception:  # noqa: BLE001
        return []
    b = code.encode("utf-8")
    out = []
    for n in _walk(tree.root_node):
        if n.type != "function_item":
            continue
        prev = n.prev_named_sibling
        if prev is None or prev.type != "attribute_item" or not re.search(r"#\[\s*test\s*\]", _text(b, prev)):
            continue
        name = n.child_by_field_name("name")
        out.append((_text(b, name) if name is not None else "", _text(b, prev) + "\n" + _text(b, n)))
    return out


def wrap_tests(tests, module="blitz_existing_tests"):
    """Append a test module to a module source."""
    body = tests.rstrip("\n")
    return f"\n\n#[cfg(test)]\nmod {module} {{\n    use super::*;\n\n" + "\n".join("    " + l if l.strip() else l for l in body.splitlines()) + "\n}\n"


# --- snippet runner -----------------------------------------------------------------------------

def _cargo_env(extra=None):
    env = safe_env(extra)
    env.update({"CARGO_NET_OFFLINE": "true", "CARGO_TERM_COLOR": "never", "CARGO_INCREMENTAL": "0",
                "RUST_BACKTRACE": "0"})
    return env


def _write_crate(dirpath, source):
    (Path(dirpath) / "src").mkdir(parents=True, exist_ok=True)
    (Path(dirpath) / "Cargo.toml").write_text(
        '[package]\nname = "blitz_snippet"\nversion = "0.0.0"\nedition = "2021"\n\n[lib]\npath = "src/lib.rs"\n\n'
        '[workspace]\n')
    (Path(dirpath) / "src" / "lib.rs").write_text(source)


def _classify(returncode, output):
    if returncode == 0:
        return "pass"
    if re.search(r"error\[E\d+\]|could not compile|error: expected|error: mismatched|error: cannot", output):
        return "compile_error"
    if re.search(r"test result: FAILED|panicked at|FAILED", output):
        return "fail"
    return "fail"


def warm_snippet():
    """A built snippet crate (Cargo.toml + warm target dir) reused by every snippet run."""
    global _warm
    with _lock:
        if _warm and Path(_warm).exists():
            return _warm
        if not available():
            raise RuntimeError("Rust support needs cargo and rustc on PATH.")
        d = tempfile.mkdtemp(prefix="blitz-rs-warm-")
        _write_crate(d, "pub fn blitz_warm() -> i32 { 1 }\n")
        subprocess.run(["cargo", "build", "--quiet", "--offline"], cwd=d, env=_cargo_env(), capture_output=True,
                       timeout=300)
        _warm = d
        return d


def run_snippet_tests(code, tests, timeout=RUST_TEST_TIMEOUT_SECONDS, filter_name=None, extra_append="",
                      nocapture=False):
    """cargo test on the snippet + its test module. Returns (status, output).

    status: pass | fail | compile_error | timeout."""
    from blitz import sandbox
    boxed = sandbox.active()
    warm = None if boxed else warm_snippet()
    tmp = Path(tempfile.mkdtemp(prefix="blitz-rs-"))
    try:
        source = code + (wrap_tests(tests) if tests is not None else "") + extra_append
        _write_crate(tmp, source)
        if boxed:
            return sandbox.rust_snippet_run(tmp, timeout, test_filter=filter_name, nocapture=nocapture)
        shutil.copytree(Path(warm) / "target", tmp / "target")
        cmd = ["cargo", "test", "--quiet", "--offline"]
        if filter_name:
            cmd += [filter_name, "--", "--exact"] + (["--nocapture"] if nocapture else [])
        try:
            res = subprocess.run(cmd, cwd=tmp, env=_cargo_env({"CARGO_TARGET_DIR": str(tmp / "target")}),
                                 capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return "timeout", ""
        out = (res.stdout or "") + (res.stderr or "")
        return _classify(res.returncode, out), out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def eval_snippet(code, tests, call, timeout=RUST_TEST_TIMEOUT_SECONDS, setup=""):
    """Evaluate a Rust expression against the snippet; returns its Debug text, 'panics' or None."""
    setup_lines = "\n".join("        " + l for l in (setup or "").splitlines() if l.strip())
    module = ("#[cfg(test)]\nmod blitz_eval {\n    use super::*;\n    #[test]\n    fn blitz_eval_run() {\n"
              + (setup_lines + "\n" if setup_lines else "")
              + f"        let v = {{ {call} }};\n        println!(\"BLITZ_RESULT={{:?}}\", v);\n    }}\n}}\n")
    status, out = run_snippet_tests(code, tests, timeout=timeout, filter_name="blitz_eval::blitz_eval_run",
                                    extra_append=module, nocapture=True)
    if status == "timeout":
        return "times out"
    m = re.search(r"BLITZ_RESULT=(.*)", out)
    if m:
        return m.group(1).strip()[:400]
    if status == "compile_error":
        return None
    return "panics"


# --- language rules for the fix flow ----------------------------------------------------------------

_RUST_PROMPT = """You are helping improve a Rust test suite (cargo test) using mutation testing.

The module under test is the Rust file below. Its functions can be called directly from the test.

```rust
{source}
```

Here are the existing tests:

```rust
{tests}
```
{context}
A "mutant" is a copy of that module with exactly one small change. In this mutant, line {line} was changed:

- original line: {before}
- mutated line:  {after}

The existing tests have a gap: they still PASS against the mutant, so they cannot tell the original code apart from the mutated code.

Write ONE new Rust test: a `#[test]` function named `blitz_{id}` or `blitz_{id}_<what it checks>` (e.g. `#[test] fn blitz_{id}_exact_limit() {{ ... }}`), that:
- {import_hint}
- PASSES when run against the original code above
- FAILS when run against the mutant (the same code, except line {line} reads `{after}` instead of `{before}`)
- must fail on the mutant because of an explicit `assert!`, `assert_eq!` or `assert_ne!` (or `#[should_panic]` when the correct behaviour is a panic). Never rely on an accidental panic (unwrap on Err, index out of bounds, overflow): it is rejected
- is deterministic: no randomness, system time, sleeping, threads, files or network
- tests observable BEHAVIOUR only: call the code and check results with `assert!`, `assert_eq!` or `assert_ne!` (or `#[should_panic]`); never read source files (`include_str!`, `std::fs`), never use `unsafe`, `std::any::type_name` or `std::env`; never modify the module's own code

Also explain in one plain-English sentence why the existing tests missed this bug, and in one more plain-English sentence what would go wrong for a user if this bug shipped.

Reply in exactly this format and nothing else:

REASON: <one plain-English sentence>
MATTERS: <one plain-English sentence: what goes wrong for a user if this bug ships>

```rust
<the single #[test] function, nothing else — no `use` lines needed>
```"""

_RUST_EQUIV = """You are reviewing a mutation-testing result for this Rust module:

```rust
{source}
```

Mutant: line {line} changed from `{before}` to `{after}`. No test could be found that passes on the original and fails on the mutant.

Is this mutant EQUIVALENT (behaves identically to the original for every possible input)?

Reply with STRICT JSON only (no prose, no markdown):
{{"equivalent": true or false, "why": "<one short sentence>", "setup": "", "call": "<one Rust expression (no trailing semicolon) that evaluates to a different value (or panics differently) on the mutant than on the original, and compiles in this module; empty string if equivalent>"}}"""

_RUST_BAD = re.compile(r"\brand::|\bSystemTime\b|\bInstant::now\b|\bthread::sleep\b|\bstd::fs\b|\binclude_str!")
_RUST_INSPECT = re.compile(r"include_str!|include_bytes!|\bstd::fs\b|\bstd::env\b|\bstd::process\b|\bunsafe\b|"
                           r"\bstd::any\b|type_name|\btransmute\b|\bstd::mem::size_of")


def extract_test_name(code):
    m = re.search(r"#\[\s*test\s*\][\s\S]*?fn\s+([A-Za-z_]\w*)\s*\(", code or "")
    return m.group(1) if m else None


def _find_call(expr, names):
    """A call to one of `names` (function or method, with its receiver) inside `expr`, as source text."""
    if not names:
        return None
    pat = r"((?:[A-Za-z_]\w*(?:::\w+)*\.)?)(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")\s*\("
    m = re.search(pat, expr)
    if not m:
        return None
    start, i, depth = m.start(), m.end() - 1, 0
    while i < len(expr):
        if expr[i] == "(":
            depth += 1
        elif expr[i] == ")":
            depth -= 1
            if depth == 0:
                return expr[start:i + 1].strip()
        i += 1
    return None


def extract_calls(test_code, names):
    """Every (setup, call, display) from asserts calling one of `names`, in order.

    `setup` is the text of the statements before that assert in the same function (e.g. `let mut b = ...;`)."""
    try:
        tree = parse(test_code)
    except Exception:  # noqa: BLE001
        return []
    b = test_code.encode("utf-8")
    names = set(names or [])
    fn = next((n for n in _walk(tree.root_node) if n.type == "function_item"), None)
    body = fn.child_by_field_name("body") if fn is not None else None
    if body is None:
        return []
    out, before = [], []
    for stmt in body.named_children:
        for n in _walk(stmt):
            if n.type != "macro_invocation":
                continue
            macro = n.child_by_field_name("macro")
            mname = _text(b, macro).rsplit("::", 1)[-1] if macro is not None else ""
            if mname not in ("assert", "assert_eq", "assert_ne", "debug_assert", "debug_assert_eq", "debug_assert_ne"):
                continue
            tt = next((c for c in n.children if c.type == "token_tree"), None)
            if tt is None:
                continue
            call = _find_call(_first_arg(_text(b, tt)[1:-1]), names)
            if call:
                setup = "\n".join(_text(b, x) for x in before)
                if (setup, call) not in [(s, c) for s, c, _ in out]:
                    out.append((setup, call, call))
        before.append(stmt)
    return out


def extract_call(test_code, names):
    """The first (setup, call, display) found by extract_calls, or None."""
    calls = extract_calls(test_code, names)
    return calls[0] if calls else None


def _walk(node):
    stack = [node]
    while stack:
        n = stack.pop()
        yield n
        stack.extend(reversed(n.children))


def _first_arg(inner):
    depth, out = 0, []
    for ch in inner:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            break
        out.append(ch)
    return "".join(out).strip()


class RustLang:
    name = "rust"
    retry_on_compile_error = True   # one more attempt with the compiler's errors (fixer.run_lane)
    label = "Rust"
    fence = "rust"
    framework = "cargo test"

    def build_prompt(self, info, mutant):
        context = ""
        if info.get("api"):
            context += ("\nThe public API of this file (signatures only), so the test calls things that exist:\n\n"
                        f"```rust\n{info['api'].strip()}\n```\n")
        if info.get("example"):
            context += ("\nOne existing test from this crate, to show how its tests build values and check results "
                        "(style only: your test goes inside the module, with `use super::*;`, so call the items "
                        "directly, without the crate name):\n\n"
                        f"```rust\n{info['example'].strip()}\n```\n")
        return _RUST_PROMPT.format(source=info["source"].strip(), tests=(info.get("tests") or "").strip() or "// none",
                                   context=context, import_hint=info["import_hint"], line=mutant["line"],
                                   before=mutant["before"].strip(), after=mutant["after"].strip(), id=mutant["id"])

    def has_test_named(self, code, mid):
        return bool(code and re.search(rf"#\[\s*test\s*\][\s\S]*?\bfn\s+blitz_{mid}(?:_\w+)?\s*\(", code))

    def missing_test_feedback(self, mid):
        return (f"Your reply did not include a fenced rust code block with a `#[test]` function named `blitz_{mid}` "
                f"or `blitz_{mid}_<description>`.")

    def inspects(self, code, module=None):
        return bool(_RUST_INSPECT.search(code or ""))

    def metrics(self, code, mid):
        lines = [l for l in code.splitlines() if l.strip() and not l.strip().startswith("//")]
        asserts = len(re.findall(r"\bassert(?:_eq|_ne)?!|should_panic", code))
        name = re.search(rf"fn\s+(blitz_{mid}\w*)", code)
        return {"lines": len(lines), "asserts": asserts, "nondeterministic": bool(_RUST_BAD.search(code)),
                "clear_name": bool(name and len(name.group(1)) > len(f"blitz_{mid}") + 2)}

    def breaking(self, test_code, names):
        return extract_call(test_code, names)

    def breaking_candidates(self, test_code, names):
        return extract_calls(test_code, names)[:4]

    def equiv_prompt(self, info, mutant):
        return _RUST_EQUIV.format(source=info["source"].strip(), line=mutant["line"],
                                  before=mutant["before"].strip(), after=mutant["after"].strip())

    def normalize(self, code):
        return normalize(code)


RUST = RustLang()


class RustSnippetTarget:
    """Fix-flow target for a pasted Rust snippet (module + tests body; cargo test in a temp crate)."""

    kind = "snippet"
    lang = RUST

    def __init__(self, code, tests):
        self.code = code
        self.tests = tests

    def prompt_info(self, mutant):
        return {"source": self.code, "tests": self.tests, "module": "blitz_snippet",
                "import_hint": "calls the module's functions directly (the test module has `use super::*;`)"}

    def verify(self, test_code, mutant):
        name = extract_test_name(test_code)
        if not name:
            return False, "The reply has no `#[test] fn ...` function."
        status, out = run_snippet_tests(self.code, self.tests, extra_append=wrap_tests(test_code, "blitz_candidate"))
        if status == "compile_error":
            return False, "The new test does not compile on the ORIGINAL code. Compiler output:\n" + out[-1200:].strip()
        if status != "pass":
            return False, ("The new test does not pass on the ORIGINAL code (cargo test status: "
                           f"{status}). Output:\n{out[-1200:].strip()}")
        from blitz import assertions
        if assertions.passed_count("rust", out) < 1:
            return False, "No test ran on the ORIGINAL code (0 tests passed)."
        status_mut, out_mut = run_snippet_tests(mutant["code"], self.tests,
                                                extra_append=wrap_tests(test_code, "blitz_candidate"))
        if status_mut == "compile_error":
            return False, "The new test compiles on the original but not on the mutant (it relied on something the change broke)."
        if status_mut != "fail":
            return False, ("The new test still passes on the MUTANT code, so it does not catch the bug. Make sure it "
                           "checks a value where the original and the mutated line behave differently.")
        kind = assertions.classify_failure("rust", out_mut)
        if kind != "assertion":
            return False, assertions.rejection("rust", kind)
        return True, ""

    def combine(self, test_codes):
        if not test_codes:
            return self.tests
        return self.tests.rstrip("\n") + "\n\n" + "\n\n".join(test_codes) + "\n"

    def rescore(self, mutants, verified_results):
        winners = "\n\n".join(r["test_code"] for r in verified_results)
        tests = self.combine([winners]) if winners else self.tests
        out = []
        for m in mutants:
            status, _ = run_snippet_tests(m["code"], tests)
            out.append({"fail": "caught", "pass": "missed", "timeout": "timeout"}.get(status, "uncompiled"))
        return out

    def compare(self, setup, call, mutant):
        original = eval_snippet(self.code, self.tests, call, setup=setup)
        mutated = eval_snippet(mutant["code"], self.tests, call, setup=setup)
        if original is None or mutated is None:
            return None
        return original, mutated

    def module_names(self):
        return function_names(self.code)
