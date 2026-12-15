"""🛡 Security mode: operators, classification, impacts (no AI)."""

import ast

import pytest

from blitz import js_runtime
from blitz.examples import get_examples
from blitz.mutator import generate_mutants
from blitz.security import add_security_mutants, classify, python_security_mutants, security_score


def wallet():
    return next(e for e in get_examples() if e["id"] == "wallet")


def test_classify():
    assert classify('not user.get("is_admin")') == "auth"
    assert classify("pin != self.pin") == "auth"
    assert classify("key in self.processed") == "idempotency"
    assert classify("self.failed_logins >= MAX_ATTEMPTS") == "lockout"
    assert classify("already + amount > self.paid[order]") == "money"
    assert classify("amount <= 0", "refund") == "validation"


def test_python_operators_on_the_wallet_example():
    found = python_security_mutants(wallet()["code"])
    kinds = {m["kind"] for m in found}
    assert {"auth", "idempotency", "lockout", "money", "validation", "secret_leak"} <= kinds
    for m in found:
        ast.parse(m["code"])                                   # every mutant parses
        assert m["impact"] and m["before"] != m["after"]
    refund = next(m for m in found if m["kind"] == "money" and "refund" in m["impact"])
    assert refund["impact"] == "refund() would let a customer refund more than they paid"
    leak = next(m for m in found if m["kind"] == "secret_leak")
    assert "str(pin)" in leak["after"]


def test_security_mutants_merge_with_ast_mutants():
    code = wallet()["code"]
    base, _ = generate_mutants(code)
    merged = add_security_mutants(code, base, "python")
    sec = [m for m in merged if m.get("security")]
    assert len(merged) > len(base) and sec
    assert len({m["id"] for m in merged}) == len(merged)
    judged = [{**m, "status": "caught" if i % 2 else "missed"} for i, m in enumerate(merged)]
    caught, total, score = security_score(judged)
    assert total == len(sec) and score == round(caught / total * 100)


@pytest.mark.skipif(not js_runtime.node_available(), reason="node/npm not installed")
def test_js_security_candidates():
    code = ('export function reverse(user: {isAdmin: boolean}, id: string, token: string): string {\n'
            '  if (!user.isAdmin) throw new Error("admins only");\n'
            '  return String(Math.round(1.5));\n}\n')
    merged = add_security_mutants(code, js_runtime.generate_mutants(code, "x.ts"), "typescript", "x.ts")
    kinds = {m.get("kind") for m in merged if m.get("security")}
    assert {"auth", "money", "secret_leak"} <= kinds
    auth = next(m for m in merged if m.get("kind") == "auth")
    assert "admins only" not in auth["code"] and auth["impact"].startswith("anyone could call reverse()")
