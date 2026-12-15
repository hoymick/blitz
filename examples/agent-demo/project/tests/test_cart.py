from shop import cart_total


def test_empty_cart():
    assert cart_total([]) == 0


def test_sums_price_times_quantity():
    assert cart_total([(2.50, 2), (1.25, 4)]) == 10.0


def test_save5_coupon_at_threshold():
    assert cart_total([(20.00, 1)], coupon="SAVE5") == 15.0


def test_save5_coupon_below_threshold():
    assert cart_total([(19.99, 1)], coupon="SAVE5") == 19.99


def test_unknown_coupon_is_ignored():
    assert cart_total([(30.00, 1)], coupon="NOPE") == 30.0
