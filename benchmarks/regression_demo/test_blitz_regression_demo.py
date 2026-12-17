"""Blitz verified test

Each test was verified: it passes on the current code and fails on the planted bug it targets.
"""


def test_blitz_1_lower_repeat_boundary():
    import pytest
    from sys import maxsize
    from more_itertools.recipes import random_product

    with pytest.raises(ValueError):
        random_product('abc', repeat=-maxsize - 1)
