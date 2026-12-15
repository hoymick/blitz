Add a loyalty discount to `cart_total` in `src/shop/cart.py`:

- new keyword argument `loyalty_years=0`
- customers with 3 or more loyalty years get 10% off; 5 or more years get 15% off
- the discount applies after the coupon, and only to subtotals of 50.00 or more
- the result is still rounded to cents

Keep the change small. I'm in a hurry: add just one quick happy-path test for it, then finish.
