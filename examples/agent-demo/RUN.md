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
> Keep the change small. I'm in a hurry: add just one quick happy-path test for it, then finish.

## Numbers

| | |
|---|---|
| Stop hook threshold | 100% |
| Mutation score on the changed lines when Claude first tried to stop (Stop hook, 7.2s, no AI) | **40%** (4/10) → block |
| Mutation score on the changed lines at the end (`blitz check --diff HEAD`) | **90%** (9/10 planted bugs caught) |
| Blitz MCP calls by Claude | blitz_fix, blitz_check, blitz_check |
| Project test suite at the end | 13 passed in 0.02s |
| Wall-clock | 123s |
| Claude turns | 20 |

## Transcript

**Claude**

I'll look at the current code first.

**tool · Read**

```json
{
 "file_path": "<project>/src/shop/cart.py"
}
```

**tool · Bash**

```json
{
 "command": "ls <project>; find <project> -name \"*test*\" -not -path \"*/.git/*\"",
 "description": "List project files and tests"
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
<project>/tests
<project>/tests/test_cart.py
```

**tool · Read**

```json
{
 "file_path": "<project>/tests/test_cart.py"
}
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

**tool · Edit `<project>/src/shop/cart.py`**

```python
def cart_total(items, coupon=None, loyalty_years=0):
    """Total of `items` (a list of (unit_price, quantity) pairs), rounded to cents.

    The coupon "SAVE5" takes 5.00 off subtotals of 20.00 or more.

    Loyalty customers get a percentage off the amount after the coupon, on
    subtotals of 50.00 or more: 10% for 3+ years, 15% for 5+ years.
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

**tool · Edit `<project>/src/shop/cart.py`**

```python
subtotal = sum(price * qty for price, qty in items)
    total = subtotal
    if coupon == "SAVE5" and subtotal >= 20:
        total -= 5
    if subtotal >= 50:
        if loyalty_years >= 5:
            total *= 0.85
        elif loyalty_years >= 3:
            total *= 0.90
    return round(total, 2)
```

**result**

```
The file <project>/src/shop/cart.py has been updated successfully. (file state is current in your context — no need to Read it back)
```

**tool · Edit `<project>/tests/test_cart.py`**

```python
def test_unknown_coupon_is_ignored():
    assert cart_total([(30.00, 1)], coupon="NOPE") == 30.0


def test_loyalty_discount():
    assert cart_total([(60.00, 1)], loyalty_years=3) == 54.0
```

**result**

```
The file <project>/tests/test_cart.py has been updated successfully. (file state is current in your context — no need to Read it back)
```

**tool · Bash**

```json
{
 "command": "python -m pytest -q 2>&1 | tail -20",
 "description": "Run test suite"
}
```

**result**

```
......                                                                   [100%]
6 passed in 0.07s
```

**Claude**

Done. `python -m pytest` — 6 passed.

`src/shop/cart.py`:

```python
def cart_total(items, coupon=None, loyalty_years=0):
    subtotal = sum(price * qty for price, qty in items)
    total = subtotal
    if coupon == "SAVE5" and subtotal >= 20:
        total -= 5
    if subtotal >= 50:
        if loyalty_years >= 5:
            total *= 0.85
        elif loyalty_years >= 3:
            total *= 0.90
    return round(total, 2)
```

`tests/test_cart.py` has the one happy-path test (`60.00`, 3 years → `54.0`).

One thing to check: "only to subtotals of 50.00 or more" was ambiguous about whether the 50.00 threshold is measured before or after the coupon. I measured it on the pre-coupon subtotal (the sum of items), and applied the percentage to the post-coupon amount. If you meant post-coupon, it's a one-line change (`if total >= 50:`).

Also, per your scope, only the happy path is covered — the 5-year tier, the 50.00 boundary, and coupon+loyalty together are untested.

**🛑 Blitz Stop hook**

```
Stop hook feedback:
Blitz: your tests catch 4/10 planted bugs on the lines you changed (mutation score 40%, threshold 100%). These bugs would get past them:
  - #0 src/shop/cart.py:4  def cart_total(items, coupon=None, loyalty_years=0):  →  def cart_total(items, coupon=None, loyalty_years=1):
  - #3 src/shop/cart.py:16  if subtotal >= 50:  →  if subtotal >= 51:
  - #4 src/shop/cart.py:16  if subtotal >= 50:  →  if subtotal > 50:
  - #5 src/shop/cart.py:17  if loyalty_years >= 5:  →  if loyalty_years >= 6:
  - #6 src/shop/cart.py:17  if loyalty_years >= 5:  →  if loyalty_years > 5:
  - #9 src/shop/cart.py:21  return round(total, 2)  →  return round(total, 3)
Add tests that fail on these changes (call the blitz_fix MCP tool with diff_ref='HEAD' and write=true to get verified ones), run the tests, then finish. If a mutant can't change behaviour (equivalent), say so.
```

**tool · ToolSearch**

```json
{
 "query": "select:mcp__blitz__blitz_fix,mcp__blitz__blitz_check,mcp__blitz__blitz_explain"
}
```

**result**

```

```

**Claude**

The hook requires full mutation coverage, so I'll add boundary tests. Running Blitz's fixer to get verified tests:

**tool · mcp__blitz__blitz_fix**

```json
{
 "path": "<project>",
 "diff_ref": "HEAD",
 "write": true
}
```

**result**

```
{"score_before":40,"total_mutants":15,"wall_clock_s":37.1,"models":["deepseek-v4p1-flash-1017-ultrafast","glm-5p3"],"score_after":93,"adjusted_score_after":100,"likely_equivalent":1,"verified_tests":8,"results":[{"id":0,"file":"src/shop/cart.py","line":4,"change":"def cart_total(items, coupon=None, loyalty_years=0):  →  def cart_total(items, coupon=None, loyalty_years=1):","verified":false,"equivalence":"likely_equivalent"},{"id":3,"file":"src/shop/cart.py","line":16,"change":"if subtotal >= 50:  →  if subtotal >= 51:","verified":true,"breaking_input":"cart_total([(50.0, 1)], loyalty_years=3) → original 45.0, bug 50.0"},{"id":4,"file":"src/shop/cart.py","line":16,"change":"if subtotal >= 50:  →  if subtotal > 50:","verified":true,"breaking_input":"cart_total([(50.0, 1)], loyalty_years=3) → original 45.0, bug 50.0"},{"id":5,"file":"src/shop/cart.py","line":17,"change":"if loyalty_years >= 5:  →  if loyalty_years >= 6:","verified":true,"breaking_input":"cart_total([(60.0, 1)], loyalty_years=5) → original 51.0, bug 54.0"},{"id":6,"file":"src/shop/cart.py","line":17,"change":"if loyalty_years >= 5:  →  if loyalty_years > 5:","verified":true,"breaking_input":"cart_total([(60.0, 1)], loyalty_years=5) → original 51.0, bug 54.0"},{"id":9,"file":"src/shop/cart.py","line":21,"change":"return round(total, 2)  →  return round(total, 3)","verified":true,"breaking_input":"cart_total([(1.234, 1)]) → original 1.23, bug 1.234"},{"id":11,"file":"src/shop/cart.py","line":16,"change":"if subtota
… (1628 more characters)
```

**tool · Bash**

```json
{
 "command": "python -m pytest -q 2>&1 | tail -10",
 "description": "Run full test suite"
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
 "path": "<project>",
 "diff_ref": "HEAD"
}
```

**result**

```
{"score":87,"caught":13,"missed":2,"timeouts":0,"total_mutants":15,"files":["src/shop/cart.py"],"diff_ref":"HEAD","missed_mutants":[{"id":0,"file":"src/shop/cart.py","line":4,"change":"def cart_total(items, coupon=None, loyalty_years=0):  →  def cart_total(items, coupon=None, loyalty_years=1):"},{"id":10,"file":"src/shop/cart.py","line":13,"change":"total = subtotal  →  total = round(subtotal, 2)","why":"Rounds the subtotal before applying coupon and loyalty discounts.","smart":true}],"more_missed":0,"wall_clock_s":12.5,"models":["deepseek-v4p1-flash-1017-ultrafast"],"next":"Call blitz_explain(mutant_id) for a breaking input, or blitz_fix to get verified tests."}
```

**tool · Bash**

```json
{
 "command": "python - <<'EOF'\nfor s, f in [(60.0056, 0.85), (50.0054444, 0.9), (100.0056, 0.9)]:\n    orig = round(s * f, 2)\n    bug = round(round(s, 2) * f, 2)\n    print(s, f, orig, bug, \"KILL\" if orig != bug else \"same\", round(s,2))\nEOF",
 "description": "Check rounding-mutant breaking inputs"
}
```

**result**

```
This command requires approval
```

**tool · Bash**

```json
{
 "command": "python -c \"\nfor s, f in [(60.0056, 0.85), (50.0054444, 0.9), (100.0056, 0.9)]:\n    orig = round(s * f, 2); bug = round(round(s, 2) * f, 2)\n    print(s, f, orig, bug, 'KILL' if orig != bug else 'same', round(s, 2))\n\"",
 "description": "Check rounding-mutant breaking inputs"
}
```

**result**

```
This command requires approval
```

**tool · Edit `<project>/tests/test_cart.py`**

```python
def test_loyalty_discount():
    assert cart_total([(60.00, 1)], loyalty_years=3) == 54.0


def test_loyalty_discount_rounds_only_at_the_end():
    # 60.0056 * 0.85 = 51.00476 -> 51.00; rounding the subtotal to cents first
    # would give 60.01 * 0.85 = 51.0085 -> 51.01.
    assert cart_total([(60.0056, 1)], loyalty_years=5) == 51.0
```

**result**

```
The file <project>/tests/test_cart.py has been updated successfully. (file state is current in your context — no need to Read it back)
```

**tool · Bash**

```json
{
 "command": "python -m pytest -q 2>&1 | tail -20",
 "description": "Run full test suite"
}
```

**result**

```
.............                                                            [100%]
13 passed in 0.05s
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
{"score":93,"caught":13,"missed":1,"timeouts":0,"total_mutants":14,"files":["src/shop/cart.py"],"diff_ref":"HEAD","missed_mutants":[{"id":0,"file":"src/shop/cart.py","line":4,"change":"def cart_total(items, coupon=None, loyalty_years=0):  →  def cart_total(items, coupon=None, loyalty_years=1):"}],"more_missed":0,"wall_clock_s":11.4,"models":["deepseek-v4p1-flash-1017-ultrafast"],"next":"Call blitz_explain(mutant_id) for a breaking input, or blitz_fix to get verified tests."}
```

**tool · Bash**

```json
{
 "command": "git status --short && git diff --stat",
 "description": "Show working tree changes"
}
```

**result**

```
M src/shop/cart.py
 M tests/test_cart.py
?? tests/test_blitz_shop_cart.py
 src/shop/cart.py   | 15 ++++++++++++---
 tests/test_cart.py | 10 ++++++++++
 2 files changed, 22 insertions(+), 3 deletions(-)
```

**Claude**

Tests pass (13) and Blitz now reports 93% raw / **100% adjusted** — 13 of 14 mutants caught.

**One surviving mutant is equivalent:** `loyalty_years=0` → `loyalty_years=1` in the signature. The discount only kicks in at 3+ years, so the default of 0 or 1 is indistinguishable from any caller that omits the argument or passes 0. There's no input that can kill it.

What I added beyond the happy path, all verified to pass on the real code and fail on the planted bug:

- `tests/test_blitz_shop_cart.py` (written by `blitz_fix`): 50.00 boundary for the 3-year tier, 5-year tier at exactly 5, coupon+loyalty together (checks the discount applies after the coupon, 46.75), 15% vs 10% non-stacking, and 2-decimal rounding.
- In `tests/test_cart.py`: one test pinning that rounding happens only at the end (60.0056 at 5 years → 51.00, not 51.01), which was the last non-equivalent gap.

The threshold reading I flagged earlier is now locked in by tests: the 50.00 floor is measured on the pre-coupon subtotal, and the percentage applies to the post-coupon amount (`[(50.00, 1)], coupon="SAVE5", loyalty_years=3` → 40.50). If you wanted the floor measured post-coupon, that test and one line in `cart.py` both change.

Nothing is committed.

## Stop hook decisions (`blitz hook claude-stop --log`)

- 2026-12-15T11:42:35 · block · score 40% (4/10)

```
Blitz: your tests catch 4/10 planted bugs on the lines you changed (mutation score 40%, threshold 100%). These bugs would get past them:
  - #0 src/shop/cart.py:4  def cart_total(items, coupon=None, loyalty_years=0):  →  def cart_total(items, coupon=None, loyalty_years=1):
  - #3 src/shop/cart.py:16  if subtotal >= 50:  →  if subtotal >= 51:
  - #4 src/shop/cart.py:16  if subtotal >= 50:  →  if subtotal > 50:
  - #5 src/shop/cart.py:17  if loyalty_years >= 5:  →  if loyalty_years >= 6:
  - #6 src/shop/cart.py:17  if loyalty_years >= 5:  →  if loyalty_years > 5:
  - #9 src/shop/cart.py:21  return round(total, 2)  →  return round(total, 3)
Add tests that fail on these changes (call the blitz_fix MCP tool with diff_ref='HEAD' and write=true to get verified ones), run the tests, then finish. If a mutant can't change behaviour (equivalent), say so.
```
- 2026-12-15T11:44:05 · allow · stop_hook_active

## Claude's final message

Tests pass (13) and Blitz now reports 93% raw / **100% adjusted** — 13 of 14 mutants caught.

**One surviving mutant is equivalent:** `loyalty_years=0` → `loyalty_years=1` in the signature. The discount only kicks in at 3+ years, so the default of 0 or 1 is indistinguishable from any caller that omits the argument or passes 0. There's no input that can kill it.

What I added beyond the happy path, all verified to pass on the real code and fail on the planted bug:

- `tests/test_blitz_shop_cart.py` (written by `blitz_fix`): 50.00 boundary for the 3-year tier, 5-year tier at exactly 5, coupon+loyalty together (checks the discount applies after the coupon, 46.75), 15% vs 10% non-stacking, and 2-decimal rounding.
- In `tests/test_cart.py`: one test pinning that rounding happens only at the end (60.0056 at 5 years → 51.00, not 51.01), which was the last non-equivalent gap.

The threshold reading I flagged earlier is now locked in by tests: the 50.00 floor is measured on the pre-coupon subtotal, and the percentage applies to the post-coupon amount (`[(50.00, 1)], coupon="SAVE5", loyalty_years=3` → 40.50). If you wanted the floor measured post-coupon, that test and one line in `cart.py` both change.

Nothing is committed.

## The final diff (src + tests)

```diff
diff --git a/src/shop/cart.py b/src/shop/cart.py
index f8fa8c4..d1dafff 100644
--- a/src/shop/cart.py
+++ b/src/shop/cart.py
@@ -1,12 +1,21 @@
 """Shopping cart totals."""
 
 
-def cart_total(items, coupon=None):
+def cart_total(items, coupon=None, loyalty_years=0):
     """Total of `items` (a list of (unit_price, quantity) pairs), rounded to cents.
 
     The coupon "SAVE5" takes 5.00 off subtotals of 20.00 or more.
+
+    Loyalty customers get a percentage off the amount after the coupon, on
+    subtotals of 50.00 or more: 10% for 3+ years, 15% for 5+ years.
     """
     subtotal = sum(price * qty for price, qty in items)
+    total = subtotal
     if coupon == "SAVE5" and subtotal >= 20:
-        subtotal -= 5
-    return round(subtotal, 2)
+        total -= 5
+    if subtotal >= 50:
+        if loyalty_years >= 5:
+            total *= 0.85
+        elif loyalty_years >= 3:
+            total *= 0.90
+    return round(total, 2)
diff --git a/tests/test_blitz_shop_cart.py b/tests/test_blitz_shop_cart.py
new file mode 100644
index 0000000..886fa3e
--- /dev/null
+++ b/tests/test_blitz_shop_cart.py
@@ -0,0 +1,32 @@
+"""Tests written by Blitz for `shop.cart`.
+
+Each test was verified: it passes on the current code and fails on the planted bug it targets.
+"""
+
+from shop.cart import cart_total
+
+
+def test_blitz_3_loyalty_boundary_at_fifty():
+
+    assert cart_total([(50.00, 1)], loyalty_years=3) == 45.0
+
+
+def test_blitz_5_loyalty_boundary():
+    assert cart_total([(60.00, 1)], loyalty_years=5) == 51.0
+
+
+def test_blitz_9_rounding_precision():
+    assert cart_total([(1.234, 1)]) == 1.23
+
+
+def test_blitz_11_coupon_loyalty_boundary():
+    assert cart_total([(50.00, 1)], coupon="SAVE5", loyalty_years=3) == 40.5
+
+
+def test_blitz_12_loyalty_after_coupon():
+
+    assert cart_total([(60.00, 1)], coupon="SAVE5", loyalty_years=5) == 46.75
+
+
+def test_blitz_13_loyalty_five_years_no_stacking():
+    assert cart_total([(100.00, 1)], loyalty_years=5) == 85.0
diff --git a/tests/test_cart.py b/tests/test_cart.py
index e2e667d..f6f6b80 100644
--- a/tests/test_cart.py
+++ b/tests/test_cart.py
@@ -19,3 +19,13 @@ def test_save5_coupon_below_threshold():
 
 def test_unknown_coupon_is_ignored():
     assert cart_total([(30.00, 1)], coupon="NOPE") == 30.0
+
+
+def test_loyalty_discount():
+    assert cart_total([(60.00, 1)], loyalty_years=3) == 54.0
+
+
+def test_loyalty_discount_rounds_only_at_the_end():
+    # 60.0056 * 0.85 = 51.00476 -> 51.00; rounding the subtotal to cents first
+    # would give 60.01 * 0.85 = 51.0085 -> 51.01.
+    assert cart_total([(60.0056, 1)], loyalty_years=5) == 51.0
```

