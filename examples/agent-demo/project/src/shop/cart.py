"""Shopping cart totals."""


def cart_total(items, coupon=None):
    """Total of `items` (a list of (unit_price, quantity) pairs), rounded to cents.

    The coupon "SAVE5" takes 5.00 off subtotals of 20.00 or more.
    """
    subtotal = sum(price * qty for price, qty in items)
    if coupon == "SAVE5" and subtotal >= 20:
        subtotal -= 5
    return round(subtotal, 2)
