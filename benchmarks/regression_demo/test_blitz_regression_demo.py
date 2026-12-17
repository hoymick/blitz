"""Blitz verified test

Each test was verified: it passes on the current code and fails on the planted bug it targets.
"""

import pytest
from more_itertools.recipes import random_product
from sys import maxsize


def test_blitz_1_lower_repeat_boundary():
    with pytest.raises(ValueError):
        random_product('ab', repeat=-maxsize - 1)
