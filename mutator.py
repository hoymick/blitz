"""AST-based mutant generation for Blitz.

Each mutant applies exactly one change to the original code:
  - flip a comparison operator (>= <-> >, < <-> <=, == <-> !=)
  - swap + and -
  - flip True / False
  - change an integer constant by 1
  - remove a "not"
"""

import ast
import copy

# Comparison flips, both directions.
_CMP_FLIPS = {
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
}


class _Mutator(ast.NodeTransformer):
    """Counts mutation sites; mutates only the site at `index` when given.

    Site numbering follows this transformer's deterministic traversal order,
    so a counting pass (index=None) and a mutating pass (index=N) visit the
    same sites in the same order.
    """

    def __init__(self, index=None):
        self.index = index
        self.count = 0
        self.applied = False
        self.lineno = None

    def _try(self, node, apply_fn):
        """Count one site on `node`; apply the mutation if it is the target."""
        site = self.count
        self.count += 1
        if self.index is not None and self.index == site:
            self.applied = True
            self.lineno = getattr(node, "lineno", None)
            return apply_fn(node)
        return node

    # --- + <-> - -----------------------------------------------------------
    def visit_BinOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, (ast.Add, ast.Sub)):

            def flip(n):
                n.op = ast.Sub() if isinstance(n.op, ast.Add) else ast.Add()
                return n

            return self._try(node, flip)
        return node

    def visit_AugAssign(self, node):
        self.generic_visit(node)
        if isinstance(node.op, (ast.Add, ast.Sub)):

            def flip(n):
                n.op = ast.Sub() if isinstance(n.op, ast.Add) else ast.Add()
                return n

            return self._try(node, flip)
        return node

    # --- comparison flips ---------------------------------------------------
    def visit_Compare(self, node):
        self.generic_visit(node)
        for i, op in enumerate(node.ops):
            if type(op) in _CMP_FLIPS:

                def flip(n, i=i, op=op):
                    n.ops[i] = _CMP_FLIPS[type(op)]()
                    return n

                node = self._try(node, flip)
        return node

    # --- remove "not" --------------------------------------------------------
    def visit_UnaryOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, ast.Not):
            node = self._try(node, lambda n: n.operand)
        return node

    # --- True/False and numbers by 1 ---------------------------------------
    def visit_Constant(self, node):
        self.generic_visit(node)
        if isinstance(node.value, bool):

            def flip(n):
                n.value = not n.value
                return n

            return self._try(node, flip)
        if isinstance(node.value, int):

            def bump(n):
                n.value = n.value + 1
                return n

            return self._try(node, bump)
        return node


def _changed_lines(before_lines, after_lines):
    """Return the (before, after) line pair that differs."""
    for b, a in zip(before_lines, after_lines):
        if b != a:
            return b, a
    return "", ""


def generate_mutants(source):
    """Generate mutants from Python `source`.

    Returns (mutants, baseline_source) where each mutant is a dict with:
    id, line, before, after (display text) and code (the full mutated source).
    """
    tree = ast.parse(source)
    counter = _Mutator()
    counter.visit(tree)
    total = counter.count

    baseline = ast.unparse(tree)
    baseline_lines = baseline.splitlines()

    mutants = []
    seen = set()
    for i in range(total):
        mutator = _Mutator(index=i)
        mutated_tree = mutator.visit(copy.deepcopy(tree))
        if not mutator.applied:
            continue
        mutated = ast.unparse(mutated_tree)
        if mutated == baseline or mutated in seen:
            continue  # no-op or duplicate mutant
        seen.add(mutated)
        before, after = _changed_lines(baseline_lines, mutated.splitlines())
        mutants.append(
            {
                "id": len(mutants),
                "line": mutator.lineno,
                "before": before,
                "after": after,
                "code": mutated,
            }
        )
    return mutants, baseline
