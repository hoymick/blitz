from shipfast import delivery_days, shipping_fee


def test_domestic_small_parcel():
    assert shipping_fee("domestic", 1, 20) == 4.99


def test_free_shipping():
    assert shipping_fee("domestic", 1, 80) == 0.0


def test_delivery_days():
    assert delivery_days("eu") == 5
