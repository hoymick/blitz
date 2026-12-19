"""Demo examples for the Blitz UI.

Each example is a realistic small module plus tests that PASS on the
original code but are weak in a realistic way (untested boundaries,
untested branches, single happy path). The point: a green test suite can
still hide real holes.

The default example is the shopping cart.
"""

EXAMPLES = [
    {
        "id": "agent-pr",
        "blurb": 'An AI coding agent\'s pull request: free shipping for members and a SAVE10 promo, '
                 'with the agent\'s own tests ("All tests pass ✅ ready to merge").',
        "missed_line": 3,
        "missed_note": 'subtotal >= 50 → subtotal > 50 survives',
        "name": "AI agent's PR",
        "default": False,
        "agent": {
            "title": "feat(checkout): free shipping for members + SAVE10 promo code",
            "message": "Implemented free shipping for members and for orders from $50, plus the SAVE10 promo "
                       "($10 off orders of at least $30). Added 5 unit tests covering members, big orders, small "
                       "orders, the promo and unknown codes.\n\nAll tests pass ✅ ready to merge",
            "note": "A synthetic pull request written for this demo in the style of an AI coding agent "
                    "(not a real agent's output).",
        },
        "code": '''def shipping_cost(subtotal, is_member=False):
    """Shipping for an order: free for members, and free for everyone from $50."""
    if is_member or subtotal >= 50:
        return 0
    return 5


def apply_promo(subtotal, code):
    """SAVE10 takes $10 off orders of at least $30; other codes do nothing."""
    if code == "SAVE10" and subtotal >= 30:
        return subtotal - 10
    return subtotal
''',
        "tests": '''from code_under_test import apply_promo, shipping_cost


def test_member_gets_free_shipping():
    assert shipping_cost(20, is_member=True) == 0


def test_big_order_gets_free_shipping():
    assert shipping_cost(80) == 0


def test_small_order_pays_shipping():
    assert shipping_cost(20) == 5


def test_promo_applies():
    assert apply_promo(100, "SAVE10") == 90


def test_unknown_code_does_nothing():
    assert apply_promo(100, "HELLO") == 100
''',
    },
    {
        "id": "cart",
        "blurb": 'Discount, coupon, free shipping and tax, tested with one happy-path cart.',
        "missed_line": 10,
        "missed_note": 'subtotal > 100 → subtotal >= 100 survives',
        "name": "Shopping cart",
        "default": True,
        "code": '''def cart_total(items, coupon=False):
    """Total price for a cart of (name, price, qty) tuples.

    10% off orders over $100, $10 off with a coupon, free shipping
    over $50 (otherwise $5), plus 8% tax rounded to cents.
    """
    subtotal = 0
    for name, price, qty in items:
        subtotal = subtotal + price * qty
    if subtotal > 100:
        subtotal = subtotal * 0.9
    if coupon:
        subtotal = subtotal - 10
    if subtotal > 50:
        shipping = 0
    else:
        shipping = 5
    tax = round(subtotal * 0.08, 2)
    return subtotal + shipping + tax
''',
        "tests": '''from code_under_test import cart_total


def test_happy_path_cart():
    items = [("mug", 12, 2), ("pen", 3, 1)]
    assert cart_total(items) == 34.16
''',
    },
    {
        "id": "vote",
        "blurb": 'A voting-age check and a student discount; the boundary age 18 is never tested.',
        "missed_line": 2,
        "missed_note": 'age >= 18 → age > 18 survives',
        "name": "Voting age",
        "default": False,
        "code": '''def can_vote(age):
    if age >= 18:
        return True
    return False


def discount(price, is_student):
    total = price - 2
    if is_student:
        total = total - 3
    return total
''',
        "tests": '''from code_under_test import can_vote, discount


def test_can_vote():
    assert can_vote(30) is True
    assert can_vote(10) is False


def test_discount():
    assert discount(10, False) == 8
''',
    },
    {
        "id": "password",
        "blurb": 'Length, digit, uppercase and common-password rules, tested with two passwords.',
        "missed_line": 7,
        "missed_note": 'len < 8 → len <= 8 survives',
        "name": "Password checker",
        "default": False,
        "code": '''COMMON_PASSWORDS = ("password1", "qwerty123", "letmein99")


def password_ok(password):
    """A good password: 8-64 chars, a digit, an uppercase letter,
    and not one of the common passwords."""
    if len(password) < 8:
        return False
    if len(password) > 64:
        return False
    if not any(ch.isdigit() for ch in password):
        return False
    if not any(ch.isupper() for ch in password):
        return False
    if password.lower() in COMMON_PASSWORDS:
        return False
    return True
''',
        "tests": '''from code_under_test import password_ok


def test_strong_password():
    assert password_ok("Str0ngPass!") is True


def test_obviously_weak_password():
    assert password_ok("abcdefgh") is False
''',
    },
    {
        "id": "bank",
        "blurb": 'Deposit, withdraw, transfer and a daily limit; exact-balance cases are skipped.',
        "missed_line": 11,
        "missed_note": 'amount > balance → amount >= balance survives',
        "name": "Bank account",
        "default": False,
        "code": '''class BankAccount:
    def __init__(self, balance=0, daily_limit=500):
        self.balance = balance
        self.daily_limit = daily_limit
        self.spent_today = 0

    def deposit(self, amount):
        self.balance = self.balance + amount

    def withdraw(self, amount):
        if amount > self.balance:
            raise ValueError("insufficient funds")
        if self.spent_today + amount > self.daily_limit:
            raise ValueError("daily limit exceeded")
        self.balance = self.balance - amount
        self.spent_today = self.spent_today + amount

    def transfer(self, other, amount):
        self.withdraw(amount)
        other.deposit(amount)
''',
        "tests": '''from code_under_test import BankAccount


def test_deposit_and_withdraw():
    acct = BankAccount(100)
    acct.deposit(50)
    assert acct.balance == 150
    acct.withdraw(30)
    assert acct.balance == 120


def test_insufficient_funds():
    acct = BankAccount(10)
    try:
        acct.withdraw(100)
        assert False, "should have raised"
    except ValueError:
        pass


def test_transfer():
    a = BankAccount(100)
    b = BankAccount()
    a.transfer(b, 20)
    assert a.balance == 80
    assert b.balance == 20
''',
    },
    {
        "id": "checkout",
        "blurb": 'TypeScript + Vitest: tiered discounts, a promo code and shipping, tested with two orders.',
        "missed_line": 14,
        "missed_note": 'subtotal >= 100 → subtotal > 100 survives',
        "name": "Checkout (TypeScript, Vitest)",
        "language": "typescript",
        "default": False,
        "code": '''export interface Item {
  price: number;
  qty: number;
}

export const FREE_SHIPPING_FROM = 50;
export const SHIPPING = 4.99;

export function subtotal(items: Item[]): number {
  return items.reduce((sum, item) => sum + item.price * item.qty, 0);
}

export function discountRate(amount: number, isMember: boolean): number {
  if (amount >= 100) return isMember ? 0.15 : 0.1;
  if (isMember && amount >= 30) return 0.05;
  return 0;
}

export function checkout(items: Item[], opts: { member?: boolean; promo?: string } = {}): number {
  if (items.length === 0) throw new Error("empty cart");
  let total = subtotal(items);
  total = total - total * discountRate(total, opts.member ?? false);
  if (opts.promo === "WELCOME5" && total > 20) total -= 5;
  if (total < FREE_SHIPPING_FROM) total += SHIPPING;
  return Math.round(total * 100) / 100;
}
''',
        "tests": '''import { test, expect } from "vitest";
import { checkout } from "./code_under_test";

test("a small order pays shipping", () => {
  expect(checkout([{ price: 10, qty: 2 }])).toBe(24.99);
});

test("a big order gets a discount", () => {
  expect(checkout([{ price: 200, qty: 1 }])).toBe(180);
});
''',
    },
    {
        "id": "wallet",
        "blurb": 'Fintech: payments, refunds, an idempotency key, admin-only reversal and a login lockout; only happy paths are tested.',
        "missed_line": 46,
        "missed_note": 'removing the "refund ≤ paid" check survives',
        "name": "Wallet & refunds (fintech)",
        "security": True,
        "default": False,
        "code": 'MAX_DEPOSIT = 10_000\nMAX_LOGIN_ATTEMPTS = 5\n\n\nclass WalletError(Exception):\n    pass\n\n\nclass Wallet:\n    def __init__(self, owner, pin):\n        self.owner = owner\n        self.pin = pin\n        self.balance = 0\n        self.paid = {}            # order_id -> amount paid\n        self.refunded = {}        # order_id -> amount refunded\n        self.processed = set()    # idempotency keys already applied\n        self.failed_logins = 0\n\n    def login(self, pin):\n        if self.failed_logins >= MAX_LOGIN_ATTEMPTS:\n            raise WalletError("account locked")\n        if pin != self.pin:\n            self.failed_logins += 1\n            raise WalletError("wrong pin")\n        self.failed_logins = 0\n        return True\n\n    def deposit(self, amount):\n        if amount <= 0 or amount > MAX_DEPOSIT:\n            raise WalletError("invalid amount")\n        self.balance += amount\n        return self.balance\n\n    def pay(self, order_id, amount, idempotency_key):\n        if idempotency_key in self.processed:\n            return self.balance\n        if amount > self.balance:\n            raise WalletError("insufficient funds")\n        self.balance -= amount\n        self.paid[order_id] = self.paid.get(order_id, 0) + amount\n        self.processed.add(idempotency_key)\n        return self.balance\n\n    def refund(self, order_id, amount):\n        already = self.refunded.get(order_id, 0)\n        if already + amount > self.paid.get(order_id, 0):\n            raise WalletError("refund exceeds payment")\n        self.refunded[order_id] = already + amount\n        self.balance += amount\n        return self.balance\n\n    def reverse(self, user, order_id):\n        if not user.get("is_admin"):\n            raise PermissionError("admins only")\n        amount = self.paid.pop(order_id, 0)\n        self.balance += amount\n        return amount\n\n    def withdraw_fee(self, amount):\n        fee = round(amount * 0.015, 2)\n        return round(amount - fee, 2)\n',
        "tests": 'import pytest\n\nfrom code_under_test import Wallet, WalletError\n\n\ndef test_deposit_and_pay():\n    w = Wallet("ana", pin="4821")\n    w.deposit(100)\n    assert w.pay("order-1", 40, idempotency_key="k1") == 60\n\n\ndef test_refund():\n    w = Wallet("ana", pin="4821")\n    w.deposit(100)\n    w.pay("order-1", 40, idempotency_key="k1")\n    assert w.refund("order-1", 40) == 100\n\n\ndef test_login():\n    w = Wallet("ana", pin="4821")\n    assert w.login("4821") is True\n    with pytest.raises(WalletError):\n        w.login("0000")\n\n\ndef test_admin_can_reverse():\n    w = Wallet("ana", pin="4821")\n    w.deposit(50)\n    w.pay("order-9", 20, idempotency_key="k9")\n    assert w.reverse({"is_admin": True}, "order-9") == 20\n',
    },
    {
        "id": "ratelimit",
        "blurb": 'Rust (cargo test): a token bucket rate limiter; burst, refill and the reject path are barely tested.',
        "missed_line": 21,
        "missed_note": 'tokens.min(capacity) → tokens.max(capacity) survives (burst cap)',
        "name": "Rate limiter (Rust, beta)",
        "language": "rust",
        "default": False,
        "code": 'pub struct TokenBucket {\n    capacity: u32,\n    tokens: u32,\n    refill_per_sec: u32,\n    last_refill: u64,\n}\n\nimpl TokenBucket {\n    pub fn new(capacity: u32, refill_per_sec: u32) -> Self {\n        Self { capacity, tokens: capacity, refill_per_sec, last_refill: 0 }\n    }\n\n    pub fn refill(&mut self, now: u64) {\n        let elapsed = now.saturating_sub(self.last_refill);\n        let added = elapsed * self.refill_per_sec as u64;\n        self.tokens = (self.tokens as u64 + added).min(self.capacity as u64) as u32;\n        self.last_refill = now;\n    }\n\n    pub fn allow(&mut self, now: u64) -> bool {\n        self.refill(now);\n        if self.tokens == 0 {\n            return false;\n        }\n        self.tokens -= 1;\n        true\n    }\n}\n',
        "tests": '#[test]\nfn allows_up_to_capacity() {\n    let mut b = TokenBucket::new(3, 1);\n    assert!(b.allow(0));\n    assert!(b.allow(0));\n    assert!(b.allow(0));\n}\n\n#[test]\nfn refills_over_time() {\n    let mut b = TokenBucket::new(1, 2);\n    assert!(b.allow(0));\n    assert!(b.allow(1));\n}\n',
    },
]


def get_examples():
    return EXAMPLES
