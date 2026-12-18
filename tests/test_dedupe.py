"""Duplicate tests: two verified tests that are the same code (any name) or check the same inputs
and outputs are counted once (judge fix: e.g. two bugs on one line, one test catches both)."""

from blitz.fixer import assertion_fingerprint as fp
from blitz.fixer import mark_duplicate_tests


A = "from code_under_test import can_vote\n\n\ndef test_blitz_0_boundary_age_18():\n    assert can_vote(18) is True\n"
B = "def test_blitz_1_edge():\n    from code_under_test import can_vote\n    result = can_vote(18)\n    assert result == True\n"
C = "def test_blitz_1_x():\n    from code_under_test import can_vote\n    assert can_vote(18)\n"
D = "def test_blitz_6():\n    from code_under_test import discount\n    assert discount(10, True) == 5\n"


def test_same_input_and_output_is_the_same_test():
    assert fp(A) == fp(B) == fp(C)
    assert fp(A) != fp(D)
    assert fp("def test_x():\n    assert not f(3)\n") == fp("def test_y():\n    assert f(3) is False\n")
    assert fp("def test_x():\n    assert f(3) == 4\n") != fp("def test_x():\n    assert f(4) == 4\n")


def test_raises_blocks_compare_their_calls():
    e = "import pytest\n\ndef test_a():\n    with pytest.raises(ValueError):\n        f(-1)\n"
    f = "import pytest\n\ndef test_b():\n    with pytest.raises(ValueError):\n        f(-2)\n"
    g = "import pytest\n\ndef test_c():\n    with pytest.raises(ValueError):\n        f(-1)\n"
    assert fp(e) != fp(f) and fp(e) == fp(g)


def test_marks_later_duplicates_and_keeps_the_first():
    rs = [{"id": 0, "verified": True, "test_code": A}, {"id": 1, "verified": True, "test_code": B},
          {"id": 6, "verified": True, "test_code": D}, {"id": 7, "verified": False, "test_code": A},
          {"id": 8, "verified": True, "test_code": A.replace("test_blitz_0_boundary_age_18", "test_other")}]
    assert mark_duplicate_tests(rs) == 2
    assert [(r["id"], r.get("duplicate_of")) for r in rs] == [(0, None), (1, 0), (6, None), (7, None), (8, 0)]
    assert fp("this is not python") is None and fp("def test_x():\n    pass\n") is None
