import ast

import pytest

from blitz.mutator import generate_mutants


def afters(source):
    mutants, _ = generate_mutants(source)
    return [m["after"].strip() for m in mutants]


@pytest.mark.parametrize(
    "line, expected",
    [
        ("x >= y", "x > y"),
        ("x > y", "x >= y"),
        ("x < y", "x <= y"),
        ("x <= y", "x < y"),
        ("x == y", "x != y"),
        ("x != y", "x == y"),
    ],
)
def test_comparison_flips(line, expected):
    src = f"def f(x, y):\n    return {line}\n"
    assert afters(src) == [f"return {expected}"]


def test_plus_and_minus_swap():
    assert afters("def f(a, b):\n    return a + b\n") == ["return a - b"]
    assert afters("def f(a, b):\n    return a - b\n") == ["return a + b"]


def test_augmented_assignment_swap():
    src = "def f(a, b):\n    a += b\n    return a\n"
    assert afters(src) == ["a -= b"]


def test_true_false_flip():
    assert afters("def f():\n    return True\n") == ["return False"]
    assert afters("def f():\n    return False\n") == ["return True"]


def test_number_changed_by_one():
    assert afters("def f():\n    return 41\n") == ["return 42"]


def test_not_removed():
    assert afters("def f(x):\n    return not x\n") == ["return x"]


def test_one_change_per_mutant_with_line_numbers():
    src = "def f(age):\n    if age >= 18:\n        return True\n    return False\n"
    mutants, baseline = generate_mutants(src)
    assert len(mutants) == 4
    base_lines = baseline.splitlines()
    for m in mutants:
        lines = m["code"].splitlines()
        diffs = [i for i, (a, b) in enumerate(zip(base_lines, lines)) if a != b]
        assert len(diffs) == 1  # exactly one line changed
        assert diffs[0] + 1 == m["line"]
        assert m["before"] == base_lines[diffs[0]]
        assert m["after"] == lines[diffs[0]]
        ast.parse(m["code"])  # every mutant is valid Python


def test_ids_are_sequential_and_no_duplicates():
    src = "def f(x):\n    return x + 1 + 1\n"
    mutants, _ = generate_mutants(src)
    assert [m["id"] for m in mutants] == list(range(len(mutants)))
    assert len({m["code"] for m in mutants}) == len(mutants)


def test_no_mutants_for_code_without_sites():
    assert generate_mutants("def f(x):\n    return x\n")[0] == []


def test_generate_mutants_lines_filter_matches_full_list():
    from blitz.mutator import generate_mutants
    src = "def f(a, b):\n    x = a + b\n    if x > 10:\n        return True\n    return x != 0\n"
    full, _ = generate_mutants(src)
    assert len(full) >= 4
    for line in sorted({m["line"] for m in full}):
        part, _ = generate_mutants(src, lines={line})
        want = [(m["line"], m["before"], m["after"], m["code"]) for m in full if m["line"] == line]
        assert [(m["line"], m["before"], m["after"], m["code"]) for m in part] == want
    assert generate_mutants(src, lines={999})[0] == []


def test_classify_docstring_and_comment_only_mutants():
    from blitz.mutator import classify_mutant
    src = 'def f(x):\n    """Add one."""\n    # a note\n    return x + 1\n'
    assert classify_mutant(src, src.replace("Add one.", "Add 1.")) == "docstring-only"
    assert classify_mutant(src, src.replace("# a note", "# another note")) == "docstring-only"
    assert classify_mutant(src, src.replace("x + 1", "x - 1")) is None
    assert classify_mutant(src, "def f(x):\n    return (") is None   # broken code is not classified
