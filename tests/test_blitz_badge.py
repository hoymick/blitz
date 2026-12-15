"""Tests written by Blitz for `blitz.badge` (dogfood run, 2026-12-15).

Blitz's swarm wrote 10 verified tests, one per boundary mutant (`>= 90` → `> 90`, `>= 91`, ...);
they came in identical pairs, so they are merged here into one table. Each row was verified to
fail on its planted bug.
"""

import pytest

from blitz.badge import color_for


@pytest.mark.parametrize("score, color", [
    (90, "brightgreen"),
    (80, "green"),
    (65, "yellowgreen"),
    (50, "yellow"),
    (35, "orange"),
])
def test_blitz_color_at_each_exact_threshold(score, color):
    assert color_for(score) == color
