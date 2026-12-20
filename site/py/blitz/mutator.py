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

    def __init__(self, index=None, record=None):
        self.index = index
        self.count = 0
        self.applied = False
        self.lineno = None
        self.record = record          # counting pass: collects the source line of every site

    def _try(self, node, apply_fn):
        """Count one site on `node`; apply the mutation if it is the target."""
        site = self.count
        self.count += 1
        if self.record is not None:
            self.record.append(getattr(node, "lineno", None))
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


def generate_mutants(source, lines=None, limit=None, near=None, near_radius=40):
    """Generate mutants from Python `source`.

    Returns (mutants, baseline_source) where each mutant is a dict with:
    id, line, before, after (display text) and code (the full mutated source).
    `lines`: only mutate sites on these source lines (e.g. the changed lines of a PR). Sites
    elsewhere are skipped before the tree is copied and unparsed, so a huge file with a few
    changed lines is fast. `limit`: take at most this many sites, evenly spaced (every k-th),
    before generating — the same deterministic sampling, without building the others.
    `near`: with `limit`, sites within `near_radius` lines of these lines are taken first (the
    closest code to a change when the changed lines themselves have no mutable sites).
    """
    tree = ast.parse(source)
    site_lines = []
    counter = _Mutator(record=site_lines)
    counter.visit(tree)
    total = counter.count

    baseline = ast.unparse(tree)
    baseline_lines = baseline.splitlines()

    mutants = []
    seen = set()
    wanted = list(range(total)) if lines is None else [i for i, ln in enumerate(site_lines) if ln in lines]
    if limit and len(wanted) > limit:
        picked = []
        if near:
            picked = [i for i in wanted if site_lines[i] is not None
                      and any(abs(site_lines[i] - ln) <= near_radius for ln in near)][:limit]
        rest = [i for i in wanted if i not in set(picked)]
        need = limit - len(picked)
        if need > 0 and rest:
            step = len(rest) / need
            picked += [rest[int(k * step)] for k in range(need)]
        wanted = sorted(picked)
    for i in wanted:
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


# --- noise classification: changes that cannot change behaviour ---------------------------
# Docstring/comment-only and (for TypeScript) type-only changes are not missed behaviour:
# they are excluded from the score and reported as excluded, with the reason.

def _without_docstrings(tree):
    """A copy of `tree` with module/class/function docstrings removed."""
    tree = copy.deepcopy(tree)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = list(node.body)
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                body = body[1:]
            node.body = body or [ast.Pass()]
    return tree


def classify_mutant(source, mutant_code):
    """'docstring-only' when the mutant changes only docstrings, comments or formatting.

    Comments and whitespace never appear in an AST, so `ast.dump` compares code structure only.
    Returns None for a mutant that changes runtime behaviour (or does not parse).
    """
    try:
        original = ast.parse(source)
        mutated = ast.parse(mutant_code)
    except SyntaxError:
        return None
    if ast.dump(original) == ast.dump(mutated):
        return "docstring-only"            # comment / whitespace-only change
    if ast.dump(_without_docstrings(original)) == ast.dump(_without_docstrings(mutated)):
        return "docstring-only"
    return None
