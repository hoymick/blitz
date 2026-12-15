"""Shipping fees for an online shop.

Rules:
  * base fee by zone: domestic 4.99, eu 9.99, world 19.99
  * + 1.50 per kg above the first 2 kg
  * free shipping for domestic orders of 50.00 or more, EU orders of 100.00 or more
  * express doubles the fee (never free)
  * fees are rounded to cents
"""

ZONE_BASE = {"domestic": 4.99, "eu": 9.99, "world": 19.99}
FREE_SHIPPING_MIN = 50.00
EU_FREE_SHIPPING_MIN = 100.00
INCLUDED_KG = 2
PER_KG = 1.50


def shipping_fee(zone, weight_kg, order_total, express=False):
    if zone not in ZONE_BASE:
        raise ValueError(f"unknown zone: {zone}")
    if weight_kg <= 0:
        raise ValueError("weight must be positive")
    if zone == "domestic" and order_total >= FREE_SHIPPING_MIN and not express:
        return 0.0
    if zone == "eu" and order_total >= EU_FREE_SHIPPING_MIN and not express:
        return 0.0
    fee = ZONE_BASE[zone]
    if weight_kg > INCLUDED_KG:
        fee = fee + (weight_kg - INCLUDED_KG) * PER_KG
    if express:
        fee = fee * 2
    return round(fee, 2)


def delivery_days(zone, express=False):
    days = {"domestic": 2, "eu": 5, "world": 10}[zone]
    if express:
        days = max(1, days // 2)
    return days
