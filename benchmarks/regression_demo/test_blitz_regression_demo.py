"""Blitz verified test

Each test was verified: it passes on the current code and fails on the planted bug it targets.
"""


def test_blitz_4_interpose_empty():
    from toolz.itertoolz import interpose

    assert list(interpose("a", [])) == []
