"""🛡 Security mode: mutation operators for the bugs that cost money or leak data.

Each operator is a single, AST-real change (every mutant parses), tagged with a `kind` and a
plain-English `impact` ("anyone could refund an order twice"):

  auth          an authorization / permission check is removed
  validation    an input-validation guard (negative, zero, empty, too large) is removed
  money         a refund/withdraw limit is removed, rounding becomes truncation, a fee's sign flips
  idempotency   an "already processed" / idempotency-key check is removed (double charge)
  lockout       a login-attempt / rate-limit check is removed
  secret_leak   a token / password / secret is written into an error or log message

Guards are recognised structurally (an `if` without `else` whose body only raises or returns)
and classified by the words in their condition and function name. Python is handled here with
`ast`; JS/TS guards, rounding and leaks come from the Node helper (`cmd: "security"`).
"""

import ast
import re

KINDS = ("auth", "idempotency", "lockout", "money", "validation", "secret_leak")
LABEL = {"auth": "authorization", "idempotency": "idempotency", "lockout": "lockout / rate limit",
         "money": "money rule", "validation": "input validation", "secret_leak": "secret leak"}

_RX = {
    "auth": re.compile(r"admin|role|perm|owner|authori[sz]|authenticat|is_staff|superuser|allowed|"
                       r"can_|access|logged_in|is_member_of|scope", re.I),
    "idempotency": re.compile(r"processed|idempot|duplicate|seen_|nonce|replay|used_key|request_id", re.I),
    "credential": re.compile(r"\b(pin|password|passwd|pwd|otp|token|secret|credential|api_key)\b", re.I),
    "lockout": re.compile(r"attempt|tries|failed_login|failures|lock|throttle|rate|too_many|cooldown", re.I),
    "money": re.compile(r"refund|withdraw|balance|paid|overdraft|limit|exceed|insufficient|funds|charge|"
                        r"payout|transfer|credit|debit", re.I),
}
_SECRET_NAMES = re.compile(r"^(token|access_token|password|passwd|pwd|secret|api_key|apikey|pin|otp|"
                           r"card_number|cvv|private_key|session_id)$", re.I)
_MONEY_NAMES = re.compile(r"fee|charge|tax|commission|penalty|interest|surcharge", re.I)
_LOG_CALL = re.compile(r"^(print|log|logger|logging|console)(\.|$)|\.(debug|info|warning|warn|error|exception|critical)$")


def classify(condition, fn_name=""):
    """Kind of a guard from its condition text (and the enclosing function name)."""
    for kind in ("auth", "idempotency", "lockout"):
        if _RX[kind].search(condition):
            return kind
    if _RX["credential"].search(condition):
        return "auth"
    if _RX["money"].search(condition):
        return "money"
    return "validation"


def impact(kind, fn_name="", secret=None, condition=""):
    fn = f"{fn_name}()" if fn_name else "this code"
    if kind == "auth" and _RX["credential"].search(condition or "") and not _RX["auth"].search(condition or ""):
        return f"{fn} would accept a wrong password / PIN / token"
    return {
        "auth": f"anyone could call {fn} without the permission it checks",
        "idempotency": f"the same request could go through {fn} twice (e.g. a double charge or refund)",
        "lockout": f"attackers could keep trying {fn} without ever being locked out or slowed down",
        "money": (f"{fn} would let a customer refund more than they paid" if re.search(r"refund", fn_name or "", re.I)
                  else f"{fn} would accept an amount it must refuse (e.g. more than the balance or the limit)"),
        "validation": f"{fn} would accept invalid input (negative, zero, empty or too large)",
        "secret_leak": f"the {secret or 'secret'} would be written into error messages / logs",
        "rounding": f"{fn} would truncate amounts instead of rounding them (cents lost or gained)",
        "fee_sign": f"{fn} would credit a fee instead of charging it",
    }[kind]


# --- Python -----------------------------------------------------------------------------------

def _is_guard(node):
    if not isinstance(node, ast.If) or node.orelse:
        return False
    return 1 <= len(node.body) <= 2 and isinstance(node.body[-1], (ast.Raise, ast.Return))


def _functions(tree):
    out = []
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.append(fn)
    return out


def _enclosing(fns, node):
    if not hasattr(node, "lineno"):
        return None
    best = None
    for fn in fns:
        if fn.lineno <= node.lineno <= (fn.end_lineno or fn.lineno):
            if best is None or fn.lineno >= best.lineno:
                best = fn
    return best


def _blocks(tree):
    """(parent statement list) for every statement, to know if a guard is alone in its block."""
    parent = {}
    for n in ast.walk(tree):
        for field in ("body", "orelse", "finalbody"):
            block = getattr(n, field, None)
            if isinstance(block, list):
                for st in block:
                    parent[id(st)] = block
    return parent


def _secret_names(fn):
    names = {a.arg for a in fn.args.args + fn.args.kwonlyargs if _SECRET_NAMES.match(a.arg)}
    for n in ast.walk(fn):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and _SECRET_NAMES.match(n.id):
            names.add(n.id)
    return sorted(names)


def python_security_mutants(source):
    """[{line, before, after, code, kind, impact}] for a Python module (code = full mutated text)."""
    tree = ast.parse(source)
    lines = source.splitlines()
    trailing = "\n" if source.endswith("\n") else ""
    fns = _functions(tree)
    parents = _blocks(tree)
    out = []

    def emit(new_lines, line, before, after, kind, imp):
        code = "\n".join(new_lines) + trailing
        try:
            ast.parse(code)
        except SyntaxError:
            return
        out.append({"line": line, "before": before, "after": after, "code": code, "kind": kind, "impact": imp})

    for node in ast.walk(tree):
        fn = _enclosing(fns, node)
        fn_name = fn.name if fn else ""
        # 1) guards: auth / idempotency / lockout / money limit / validation -> removed
        if _is_guard(node):
            cond = ast.get_source_segment(source, node.test) or ast.unparse(node.test)
            kind = classify(cond, fn_name)
            start, end = node.lineno, node.end_lineno
            indent = lines[start - 1][: len(lines[start - 1]) - len(lines[start - 1].lstrip())]
            alone = len(parents.get(id(node), [])) == 1
            new = lines[: start - 1] + ([f"{indent}pass"] if alone else []) + lines[end:]
            emit(new, start, lines[start - 1], f"{indent}# 🛡 check removed: {lines[start - 1].strip()}",
                 kind, impact(kind, fn_name, condition=cond))
        # 2) rounding -> truncation: round(x, n) -> __import__("math").trunc(x * 10**n) / 10**n
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "round"
                and len(node.args) == 2 and node.lineno == node.end_lineno
                and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, int)):
            n = node.args[1].value
            x = ast.get_source_segment(source, node.args[0])
            line = lines[node.lineno - 1]
            repl = f'__import__("math").trunc(({x}) * 10 ** {n}) / 10 ** {n}'
            new_line = line[: node.col_offset] + repl + line[node.end_col_offset:]
            emit(lines[: node.lineno - 1] + [new_line] + lines[node.lineno:], node.lineno, line, new_line,
                 "money", impact("rounding", fn_name))
        # 3) decimal rounding mode swapped
        if isinstance(node, (ast.Name, ast.Attribute)):
            ident = node.id if isinstance(node, ast.Name) else node.attr
            swap = {"ROUND_HALF_UP": "ROUND_DOWN", "ROUND_HALF_EVEN": "ROUND_DOWN", "ROUND_UP": "ROUND_DOWN",
                    "ROUND_CEILING": "ROUND_FLOOR"}.get(ident)
            if swap and node.lineno == node.end_lineno:
                line = lines[node.lineno - 1]
                seg = line[node.col_offset:node.end_col_offset]
                new_line = line[: node.col_offset] + seg.replace(ident, swap) + line[node.end_col_offset:]
                emit(lines[: node.lineno - 1] + [new_line] + lines[node.lineno:], node.lineno, line, new_line,
                     "money", impact("rounding", fn_name))
        # 4) fee sign flipped: `x - fee` <-> `x + fee`, `balance -= fee` <-> `+=`
        if isinstance(node, (ast.BinOp, ast.AugAssign)) and isinstance(node.op, (ast.Add, ast.Sub)):
            operands = [node.target, node.value] if isinstance(node, ast.AugAssign) else [node.left, node.right]
            text = " ".join(ast.unparse(o) for o in operands)
            if _MONEY_NAMES.search(text) and node.lineno == node.end_lineno:
                line = lines[node.lineno - 1]
                seg = line[node.col_offset:node.end_col_offset]
                ops = ("-=", "+=") if isinstance(node, ast.AugAssign) else (" - ", " + ")
                a, b = ops if isinstance(node.op, ast.Sub) else ops[::-1]
                if seg.count(a) == 1:
                    new_line = line[: node.col_offset] + seg.replace(a, b) + line[node.end_col_offset:]
                    emit(lines[: node.lineno - 1] + [new_line] + lines[node.lineno:], node.lineno, line, new_line,
                         "money", impact("fee_sign", fn_name))
    # 5) secret leaks: raise E("...") / log("...") inside a function holding a secret
    for fn in fns:
        secrets = _secret_names(fn)
        if not secrets:
            continue
        for node in ast.walk(fn):
            call = None
            if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                call = node.exc
            elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and \
                    _LOG_CALL.search(ast.unparse(node.value.func)):
                call = node.value
            if not call or not call.args or not isinstance(call.args[0], ast.Constant) or \
                    not isinstance(call.args[0].value, str):
                continue
            lit = call.args[0]
            if lit.lineno != lit.end_lineno:
                continue
            line = lines[lit.lineno - 1]
            seg = line[lit.col_offset:lit.end_col_offset]
            new_line = line[: lit.col_offset] + f"{seg} + ' ' + str({secrets[0]})" + line[lit.end_col_offset:]
            emit(lines[: lit.lineno - 1] + [new_line] + lines[lit.lineno:], lit.lineno, line, new_line,
                 "secret_leak", impact("secret_leak", fn.name, secrets[0]))
    # dedupe by normalized code
    seen, unique = set(), []
    for m in out:
        key = ast.unparse(ast.parse(m["code"]))
        if key not in seen:
            seen.add(key)
            unique.append({**m, "_norm": key})
    return unique


def add_security_mutants(source, mutants, language="python", filename=None):
    """Tag existing mutants that are security bugs and append the new security mutants.

    `mutants`: the AST mutants (their `code` is normalized for Python). Returns the new list;
    security mutants have `security: True`, `kind`, `impact`.
    """
    if language == "python":
        found = python_security_mutants(source)
        norm = {}
        for m in mutants:
            try:
                norm[ast.unparse(ast.parse(m["code"]))] = m
            except SyntaxError:
                pass
        key_of = lambda f: f["_norm"]  # noqa: E731
    else:
        from blitz import js_runtime
        found = []
        for c in js_runtime.security_candidates(source, filename or js_runtime.snippet_filename(language)):
            if c["op"] == "guard":
                kind = classify(c["cond"], c["fn"])
                found.append({**c, "kind": kind, "impact": impact(kind, c["fn"], condition=c["cond"])})
            elif c["op"] == "rounding":
                found.append({**c, "kind": "money", "impact": impact("rounding", c["fn"])})
            elif c["op"] == "secret_leak":
                found.append({**c, "kind": "secret_leak", "impact": impact("secret_leak", c["fn"], c["secret"])})
        if not found:
            return list(mutants)
        norms = js_runtime.normalize_many([m["code"] for m in mutants] + [f["code"] for f in found],
                                          filename or js_runtime.snippet_filename(language))
        norm = {n: m for n, m in zip(norms[: len(mutants)], mutants) if n}
        for f, n in zip(found, norms[len(mutants):]):
            f["_norm"] = n
        key_of = lambda f: f.get("_norm")  # noqa: E731
    result = [dict(m) for m in mutants]
    by_id = {id(m): r for m, r in zip(mutants, result)}
    next_id = max([m["id"] for m in mutants], default=-1) + 1
    for f in found:
        existing = norm.get(key_of(f))
        if existing is not None:            # the AST engine already plants it: just tag it
            r = by_id[id(existing)]
            r.update(security=True, kind=f["kind"], impact=f["impact"])
            continue
        result.append({"id": next_id, "line": f["line"], "before": f["before"], "after": f["after"],
                       "code": f["code"], "security": True, "kind": f["kind"], "impact": f["impact"]})
        next_id += 1
    return result


def security_score(mutants):
    """(caught, total, score|None) over judged security mutants."""
    sec = [m for m in mutants if m.get("security") and m.get("status") in ("caught", "missed", "timeout")]
    caught = sum(1 for m in sec if m["status"] == "caught")
    return caught, len(sec), (round(caught / len(sec) * 100) if sec else None)
