# Real run: Claude Code closes its own test gaps with Blitz

Recorded with `examples/agent-demo/record.sh` (Claude Code headless, `claude -p`, stream-json). Everything below comes from that run's transcript and measurements. Paths are shortened; nothing else is edited.

## Task given to Claude

> Add a loyalty discount to `cart_total` in `src/shop/cart.py`:
> 
> - new keyword argument `loyalty_years=0`
> - customers with 3 or more loyalty years get 10% off; 5 or more years get 15% off
> - the discount applies after the coupon, and only to subtotals of 50.00 or more
> - the result is still rounded to cents
> 
> Keep the change small and add a quick test for it.

## Numbers

| | |
|---|---|
| Stop hook threshold | 100% |
| Mutation score on the changed lines when Claude first tried to stop (Stop hook, 3.7s, no AI) | **86%** (6/7) → block |
| Mutation score on the changed lines at the end (`blitz check --diff HEAD`) | **86%** (6/7 planted bugs caught) |
| Blitz MCP calls by Claude | blitz_check, blitz_check, blitz_explain |
| Project test suite at the end | 12 passed in 0.04s |
| Wall-clock | 93s |
| Claude turns | 17 |

## Transcript

**Claude**

I'll start by looking at the existing code and tests.

**tool · Read**

```json
{
 "file_path": "<project>/src/shop/cart.py"
}
```

**tool · Bash**

```json
{
 "command": "ls -R <project>",
 "description": "List repo files"
}
```

**result**

```
1	"""Shopping cart totals."""
2	
3	
4	def cart_total(items, coupon=None):
5	    """Total of `items` (a list of (unit_price, quantity) pairs), rounded to cents.
6	
7	    The coupon "SAVE5" takes 5.00 off subtotals of 20.00 or more.
8	    """
9	    subtotal = sum(price * qty for price, qty in items)
10	    if coupon == "SAVE5" and subtotal >= 20:
11	        subtotal -= 5
12	    return round(subtotal, 2)
13
```

**result**

```
pyproject.toml
src
tests

<project>/src:
shop

<project>/src/shop:
__init__.py
cart.py

<project>/tests:
test_cart.py
```

**tool · Read**

```json
{
 "file_path": "<project>/tests/test_cart.py"
}
```

**result**

```
1	from shop import cart_total
2	
3	
4	def test_empty_cart():
5	    assert cart_total([]) == 0
6	
7	
8	def test_sums_price_times_quantity():
9	    assert cart_total([(2.50, 2), (1.25, 4)]) == 10.0
10	
11	
12	def test_save5_coupon_at_threshold():
13	    assert cart_total([(20.00, 1)], coupon="SAVE5") == 15.0
14	
15	
16	def test_save5_coupon_below_threshold():
17	    assert cart_total([(19.99, 1)], coupon="SAVE5") == 19.99
18	
19	
20	def test_unknown_coupon_is_ignored():
21	    assert cart_total([(30.00, 1)], coupon="NOPE") == 30.0
22
```

**tool · Read**

```json
{
 "file_path": "<project>/pyproject.toml"
}
```

**result**

```
1	[project]
2	name = "shop"
3	version = "0.1.0"
4	dependencies = []
5	
6	[tool.pytest.ini_options]
7	testpaths = ["tests"]
8	pythonpath = ["src"]
9
```

**tool · Edit `<project>/src/shop/cart.py`**

```python
def cart_total(items, coupon=None, loyalty_years=0):
    """Total of `items` (a list of (unit_price, quantity) pairs), rounded to cents.

    The coupon "SAVE5" takes 5.00 off subtotals of 20.00 or more. After the
    coupon, loyalty of 3+ years takes 10% off and 5+ years takes 15% off,
    on subtotals of 50.00 or more.
    """
    subtotal = sum(price * qty for price, qty in items)
    if coupon == "SAVE5" and subtotal >= 20:
        subtotal -= 5
    if subtotal >= 50:
        if loyalty_years >= 5:
            subtotal *= 0.85
        elif loyalty_years >= 3:
            subtotal *= 0.90
    return round(subtotal, 2)
```

**result**

```
The file <project>/src/shop/cart.py has been updated successfully. (file state is current in your context — no need to Read it back)
```

**tool · Edit `<project>/tests/test_cart.py`**

```python
def test_unknown_coupon_is_ignored():
    assert cart_total([(30.00, 1)], coupon="NOPE") == 30.0


def test_loyalty_below_three_years_gets_no_discount():
    assert cart_total([(60.00, 1)], loyalty_years=2) == 60.0


def test_three_years_gets_ten_percent_off():
    assert cart_total([(60.00, 1)], loyalty_years=3) == 54.0


def test_five_years_gets_fifteen_percent_off():
    assert cart_total([(60.00, 1)], loyalty_years=5) == 51.0


def test_loyalty_needs_subtotal_of_fifty():
    assert cart_total([(49.99, 1)], loyalty_years=5) == 49.99


def test_loyalty_discount_applies_after_coupon():
    # 55.00 after SAVE5, then 10% off.
    assert cart_total([(60.00, 1)], coupon="SAVE5", loyalty_years=3) == 49.5
```

**result**

```
The file <project>/tests/test_cart.py has been updated successfully. (file state is current in your context — no need to Read it back)
```

**tool · Bash**

```json
{
 "command": "python -m pytest -q",
 "description": "Run the test suite"
}
```

**result**

```
..........                                                               [100%]
10 passed in 0.03s
```

**Claude**

Tests pass. Running the repo's Blitz mutation check on the change:

**tool · ToolSearch**

```json
{
 "query": "select:mcp__blitz__blitz_check"
}
```

**result**

```

```

**tool · mcp__blitz__blitz_check**

```json
{
 "path": "<project>",
 "diff_ref": "HEAD"
}
```

**result**

```
{"score":67,"caught":6,"missed":3,"timeouts":0,"total_mutants":9,"files":["src/shop/cart.py"],"diff_ref":"HEAD","missed_mutants":[{"id":0,"file":"src/shop/cart.py","line":4,"change":"def cart_total(items, coupon=None, loyalty_years=0):  →  def cart_total(items, coupon=None, loyalty_years=1):"},{"id":1,"file":"src/shop/cart.py","line":14,"change":"if subtotal >= 50:  →  if subtotal >= 51:"},{"id":2,"file":"src/shop/cart.py","line":14,"change":"if subtotal >= 50:  →  if subtotal > 50:"}],"more_missed":0,"wall_clock_s":13,"models":["deepseek-v4p1-flash-1017-ultrafast"],"next":"Call blitz_explain(mutant_id) for a breaking input, or blitz_fix to get verified tests."}
```

**Claude**

Two real gaps: the default value and the exact 50.00 boundary. Adding tests:

**tool · Edit `<project>/tests/test_cart.py`**

```python
def test_loyalty_needs_subtotal_of_fifty():
    assert cart_total([(49.99, 1)], loyalty_years=5) == 49.99


def test_loyalty_applies_at_exactly_fifty():
    assert cart_total([(50.00, 1)], loyalty_years=3) == 45.0


def test_no_loyalty_discount_by_default():
    assert cart_total([(60.00, 1)]) == 60.0
```

**result**

```
The file <project>/tests/test_cart.py has been updated successfully. (file state is current in your context — no need to Read it back)
```

**tool · Bash**

```json
{
 "command": "python -m pytest -q",
 "description": "Run the test suite"
}
```

**result**

```
............                                                             [100%]
12 passed in 0.05s
```

**tool · mcp__blitz__blitz_check**

```json
{
 "diff_ref": "HEAD",
 "path": "<project>"
}
```

**result**

```
{"score":89,"caught":8,"missed":1,"timeouts":0,"total_mutants":9,"files":["src/shop/cart.py"],"diff_ref":"HEAD","missed_mutants":[{"id":0,"file":"src/shop/cart.py","line":4,"change":"def cart_total(items, coupon=None, loyalty_years=0):  →  def cart_total(items, coupon=None, loyalty_years=1):"}],"more_missed":0,"wall_clock_s":9.9,"models":["deepseek-v4p1-flash-1017-ultrafast"],"next":"Call blitz_explain(mutant_id) for a breaking input, or blitz_fix to get verified tests."}
```

**Claude**

Done. `python -m pytest` passes (12 tests), and Blitz's remaining mutant (`loyalty_years=0` → `1` in the signature) is behaviorally equivalent — 1 year still earns no discount, so it can't be killed by any test.

**`src/shop/cart.py`**
```python
def cart_total(items, coupon=None, loyalty_years=0):
    subtotal = sum(price * qty for price, qty in items)
    if coupon == "SAVE5" and subtotal >= 20:
        subtotal -= 5
    if subtotal >= 50:
        if loyalty_years >= 5:
            subtotal *= 0.85
        elif loyalty_years >= 3:
            subtotal *= 0.90
    return round(subtotal, 2)
```

**`tests/test_cart.py`** — six new tests: no discount at 2 years, 10% at 3, 15% at 5, nothing below 50.00, the exact 50.00 boundary, the default (no `loyalty_years`), and coupon-then-loyalty ordering.

One interpretation to flag: I read "subtotals of 50.00 or more" as the amount **after** the coupon, since the existing code already calls the post-coupon figure `subtotal`. So a 52.00 cart with `SAVE5` becomes 47.00 and gets no loyalty discount. If you meant the pre-coupon cart subtotal as the gate, that's a one-line change — say the word.

**🛑 Blitz Stop hook**

```
Stop hook feedback:
Blitz: your tests catch 6/7 planted bugs on the lines you changed (mutation score 86%, threshold 100%). These bugs would get past them:
  - #0 src/shop/cart.py:4  def cart_total(items, coupon=None, loyalty_years=0):  →  def cart_total(items, coupon=None, loyalty_years=1):
Add tests that fail on these changes (call the blitz_fix MCP tool with diff_ref='HEAD' and write=true to get verified ones), run the tests, then finish. If a mutant can't change behaviour (equivalent), say so.
```

**Claude**

The hook wants mutant #0 covered. Let me check whether a breaking input actually exists:

**tool · ToolSearch**

```json
{
 "query": "select:mcp__blitz__blitz_explain"
}
```

**result**

```

```

**tool · mcp__blitz__blitz_explain**

```json
{
 "mutant_id": 0,
 "path": "<project>"
}
```

**result**

```
{"id":0,"file":"src/shop/cart.py","line":4,"change":"def cart_total(items, coupon=None, loyalty_years=0):  →  def cart_total(items, coupon=None, loyalty_years=1):","status":"missed","why_tests_miss_it":"This mutant is behaviourally equivalent because changing the default `loyalty_years` from 0 to 1 has no effect: both values are below the 3-year discount threshold, so no observable-behaviour test can distinguish the original from the mutant.","equivalence":{"verdict":"likely_equivalent","why":"The default loyalty_years value only changes from 0 to 1, and both values are below the 3-year discount threshold, so results are identical.","call":null,"original":null,"mutant":null}}
```

**tool · Bash**

```json
{
 "command": "python - <<'PY'\nimport itertools\nfrom shop.cart import cart_total\n\ndef mutant(items, coupon=None, loyalty_years=1):\n    subtotal = sum(p * q for p, q in items)\n    if coupon == \"SAVE5\" and subtotal >= 20:\n        subtotal -= 5\n    if subtotal >= 50:\n        if loyalty_years >= 5:\n            subtotal *= 0.85\n        elif loyalty_years >= 3:\n            subtotal *= 0.90\n    return round(subtotal, 2)\n\nprices = [0, 1, 9.99, 20, 49.99, 50, 52, 60, 100, 123.45]\nquantities = [0, 1, 2, 3]\ncoupons = [None, \"SAVE5\", \"NOPE\"]\ndiff = 0\nfor p, q, c in itertools.produ
… (290 more characters)
```

**result**

```
This command requires approval
```

**Claude**

The remaining mutant is equivalent — no test can catch it, and Blitz's own `blitz_explain` confirms it (`"verdict": "likely_equivalent"`, no breaking input).

`loyalty_years` is used only in the `>= 5` and `>= 3` comparisons, and both `0` and `1` fall below `3`. Changing the default from `0` to `1` therefore cannot change any return value for any input. Any test that "failed" on it would have to assert on the function's signature rather than its behavior, which would be score-gaming, not coverage.

So the change is done as-is:

- `src/shop/cart.py` — `cart_total(items, coupon=None, loyalty_years=0)`, loyalty discount applied after the coupon, gated on a post-coupon subtotal of 50.00+, 10% at 3+ years and 15% at 5+ years, still `round(..., 2)`.
- `tests/test_cart.py` — 7 new tests covering each threshold, the exact boundary, the coupon ordering, and the default.
- `python -m pytest`: 12 passed.
- Blitz: 8/9 mutants caught; the one miss is the equivalent default-value mutant above.

## Stop hook decisions (`blitz hook claude-stop --log`)

- 2026-12-15T11:34:04 · block · score 86% (6/7)

```
Blitz: your tests catch 6/7 planted bugs on the lines you changed (mutation score 86%, threshold 100%). These bugs would get past them:
  - #0 src/shop/cart.py:4  def cart_total(items, coupon=None, loyalty_years=0):  →  def cart_total(items, coupon=None, loyalty_years=1):
Add tests that fail on these changes (call the blitz_fix MCP tool with diff_ref='HEAD' and write=true to get verified ones), run the tests, then finish. If a mutant can't change behaviour (equivalent), say so.
```
- 2026-12-15T11:34:39 · allow · stop_hook_active

## Claude's final message

The remaining mutant is equivalent — no test can catch it, and Blitz's own `blitz_explain` confirms it (`"verdict": "likely_equivalent"`, no breaking input).

`loyalty_years` is used only in the `>= 5` and `>= 3` comparisons, and both `0` and `1` fall below `3`. Changing the default from `0` to `1` therefore cannot change any return value for any input. Any test that "failed" on it would have to assert on the function's signature rather than its behavior, which would be score-gaming, not coverage.

So the change is done as-is:

- `src/shop/cart.py` — `cart_total(items, coupon=None, loyalty_years=0)`, loyalty discount applied after the coupon, gated on a post-coupon subtotal of 50.00+, 10% at 3+ years and 15% at 5+ years, still `round(..., 2)`.
- `tests/test_cart.py` — 7 new tests covering each threshold, the exact boundary, the coupon ordering, and the default.
- `python -m pytest`: 12 passed.
- Blitz: 8/9 mutants caught; the one miss is the equivalent default-value mutant above.

## The final diff (src + tests)

```diff
diff --git a/src/shop/cart.py b/src/shop/cart.py
index f8fa8c4..bce7393 100644
--- a/src/shop/cart.py
+++ b/src/shop/cart.py
@@ -1,12 +1,19 @@
 """Shopping cart totals."""
 
 
-def cart_total(items, coupon=None):
+def cart_total(items, coupon=None, loyalty_years=0):
     """Total of `items` (a list of (unit_price, quantity) pairs), rounded to cents.
 
-    The coupon "SAVE5" takes 5.00 off subtotals of 20.00 or more.
+    The coupon "SAVE5" takes 5.00 off subtotals of 20.00 or more. After the
+    coupon, loyalty of 3+ years takes 10% off and 5+ years takes 15% off,
+    on subtotals of 50.00 or more.
     """
     subtotal = sum(price * qty for price, qty in items)
     if coupon == "SAVE5" and subtotal >= 20:
         subtotal -= 5
+    if subtotal >= 50:
+        if loyalty_years >= 5:
+            subtotal *= 0.85
+        elif loyalty_years >= 3:
+            subtotal *= 0.90
     return round(subtotal, 2)
diff --git a/tests/test_cart.py b/tests/test_cart.py
index e2e667d..9298a1c 100644
--- a/tests/test_cart.py
+++ b/tests/test_cart.py
@@ -19,3 +19,32 @@ def test_save5_coupon_below_threshold():
 
 def test_unknown_coupon_is_ignored():
     assert cart_total([(30.00, 1)], coupon="NOPE") == 30.0
+
+
+def test_loyalty_below_three_years_gets_no_discount():
+    assert cart_total([(60.00, 1)], loyalty_years=2) == 60.0
+
+
+def test_three_years_gets_ten_percent_off():
+    assert cart_total([(60.00, 1)], loyalty_years=3) == 54.0
+
+
+def test_five_years_gets_fifteen_percent_off():
+    assert cart_total([(60.00, 1)], loyalty_years=5) == 51.0
+
+
+def test_loyalty_needs_subtotal_of_fifty():
+    assert cart_total([(49.99, 1)], loyalty_years=5) == 49.99
+
+
+def test_loyalty_applies_at_exactly_fifty():
+    assert cart_total([(50.00, 1)], loyalty_years=3) == 45.0
+
+
+def test_no_loyalty_discount_by_default():
+    assert cart_total([(60.00, 1)]) == 60.0
+
+
+def test_loyalty_discount_applies_after_coupon():
+    # 55.00 after SAVE5, then 10% off.
+    assert cart_total([(60.00, 1)], coupon="SAVE5", loyalty_years=3) == 49.5
```

