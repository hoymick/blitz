"""Tests written by Blitz for `shipfast.fees`.

Each test was verified: it passes on the current code and fails on the planted bug it targets.
"""

import pytest
from shipfast import delivery_days, shipping_fee
from shipfast import fees
from shipfast.fees import shipping_fee


def test_blitz_0_world_not_free_at_eu_threshold():
    assert shipping_fee("world", 1, 100) == 19.99


def test_blitz_1_eu_free_shipping_exact_boundary():
    assert shipping_fee("eu", 1, 100.00) == 0.0


def test_blitz_2_eu_free_shipping_boundary_express():
    assert shipping_fee("eu", 1, 100.00, express=True) == 19.98


def test_blitz_3_eu_free_shipping_boundary():
    # EU orders of exactly 100.00 or more ship free; below the threshold they pay the base fee.
    assert shipping_fee("eu", 1, 100.00) == 0.0
    assert shipping_fee("eu", 1, 150.00) == 0.0
    assert shipping_fee("eu", 1, 99.99) == 9.99
    # The documented rule must state "100.00 or more", not "100.00 or less".
    assert "EU orders of 100.00 or more" in (fees.__doc__ or "")


def test_blitz_4_eu_free_shipping_boundary():
    assert shipping_fee("eu", 1, 99.99) == 9.99


def test_blitz_5_eu_free_shipping_threshold():
    assert shipping_fee("eu", 1, 75.00) == 9.99


def test_blitz_6_eu_free_shipping_boundary():
    assert shipping_fee("eu", 1, 50.00) == 9.99


def test_eu_free_shipping_threshold():
    assert shipping_fee("eu", 1, 99.99) == 9.99
    assert shipping_fee("eu", 1, 100.00) == 0.0


def test_express_doubles_fee_and_is_never_free():
    assert shipping_fee("domestic", 1, 80.00, express=True) == 9.98
    assert shipping_fee("eu", 1, 120.00, express=True) == 19.98


def test_weight_surcharge_and_rounding():
    assert shipping_fee("domestic", 2, 20) == 4.99
    assert shipping_fee("domestic", 3, 20) == 6.49
    assert shipping_fee("world", 4, 20) == 22.99
    assert shipping_fee("domestic", 2.333, 20) == 5.49


def test_express_weight_surcharge():
    assert shipping_fee("domestic", 3, 20, express=True) == 12.98


def test_delivery_days_express():
    assert delivery_days("domestic", express=True) == 1
    assert delivery_days("eu", express=True) == 2
    assert delivery_days("world", express=True) == 5


def test_invalid_inputs():
    with pytest.raises(ValueError):
        shipping_fee("mars", 1, 20)
    with pytest.raises(ValueError):
        shipping_fee("domestic", 0, 20)
