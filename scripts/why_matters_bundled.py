"""Hand-written "Why does this matter?" sentences for every planted bug the bundled examples'
own tests miss (live-data + the recorded replays). Written once, checked against each example's
code, shipped with the page as blitz/static/why-matters.json (key: example|line|before|after).

  .venv/bin/python scripts/why_matters_bundled.py      (run by scripts/build_site.py)

For any other code the sentence comes from the same Nexus call that writes the test (MATTERS:).
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "blitz" / "static" / "why-matters.json"

W = {
    "agent-pr": [
        (3, "if is_member or subtotal >= 50:", "if is_member or subtotal >= 51:", "An order of exactly $50 would be charged $5 shipping, though the PR promises free shipping from $50."),
        (3, "if is_member or subtotal >= 50:", "if is_member or subtotal > 50:", "An order of exactly $50 would be charged $5 shipping, though the PR promises free shipping from $50."),
        (10, "if code == 'SAVE10' and subtotal >= 30:", "if code == 'SAVE10' and subtotal >= 31:", "A $30 order with SAVE10 would get no discount, though the promo is for orders of at least $30."),
        (10, "if code == 'SAVE10' and subtotal >= 30:", "if code == 'SAVE10' and subtotal > 30:", "A $30 order with SAVE10 would get no discount, though the promo is for orders of at least $30."),
        (11, "return subtotal - 10", "return subtotal * 0.9", "SAVE10 would take 10% off instead of $10: a $30 order would get $3 off, not $10 (the agent's $100 test can't tell the two apart)."),
    ],
    "vote": [
        (2, "if age >= 18:", "if age > 18:", "18-year-olds would be told they can't vote, and your tests wouldn't notice."),
        (2, "if age >= 18:", "if age >= 19:", "18-year-olds would be told they can't vote, and your tests wouldn't notice."),
        (2, "if age >= 18:", "if age >= 18 and age < 100:", "Voters aged 100 or older would be told they can't vote."),
        (10, "total = total - 3", "total = price - 3", "Students would get only $3 off instead of $5, because the regular $2 discount is thrown away."),
        (10, "total = total - 3", "total = total + 3", "Students would pay $1 more than the list price instead of getting their $3 discount."),
        (10, "total = total - 3", "total = total - 4", "Students would get $4 off instead of $3, so every student sale loses a dollar."),
    ],
    "cart": [
        (10, "if subtotal > 100:", "if subtotal > 101:", "A $100.50 order would miss the 10% discount promised for orders over $100."),
        (10, "if subtotal > 100:", "if subtotal >= 100:", "An order of exactly $100 would get the 10% discount that's only for orders over $100."),
        (13, "subtotal = subtotal - 10", "subtotal = subtotal + 10", "The coupon would add $10 to the bill instead of taking $10 off."),
        (13, "subtotal = subtotal - 10", "subtotal = subtotal - 1", "The coupon would take only $1 off instead of $10."),
        (13, "subtotal = subtotal - 10", "subtotal = subtotal - 11", "The coupon would take $11 off instead of $10, so every coupon order loses a dollar."),
        (14, "if subtotal > 50:", "if subtotal > 100:", "Orders between $50 and $100 would be charged $5 shipping they should get free."),
        (14, "if subtotal > 50:", "if subtotal > 51:", "A $50.50 order would be charged $5 shipping instead of shipping free."),
        (14, "if subtotal > 50:", "if subtotal >= 50:", "An order of exactly $50 would ship free although free shipping is only for orders over $50."),
        (15, "shipping = 0", "shipping = 1", "Orders that qualify for free shipping would be charged $1 for shipping."),
        (18, "tax = round(subtotal * 0.08, 2)", "tax = round(subtotal * 0.08, 3)", "Tax would be rounded to a tenth of a cent, so totals would show fractions of a cent."),
    ],
    "password": [
        (7, "if len(password) < 8:", "if len(password) < 6:", "6- and 7-character passwords would be accepted although the minimum is 8."),
        (7, "if len(password) < 8:", "if len(password) < 9:", "Valid 8-character passwords would be rejected."),
        (7, "if len(password) < 8:", "if len(password) <= 8:", "Valid 8-character passwords would be rejected."),
        (8, "return False", "return True", "Passwords shorter than 8 characters would be accepted."),
        (9, "if len(password) > 64:", "if len(password) > 65:", "A 65-character password would be accepted although the limit is 64."),
        (9, "if len(password) > 64:", "if len(password) >= 64:", "Valid 64-character passwords would be rejected."),
        (10, "return False", "return True", "Any password over 64 characters would be accepted, even one with no digit or uppercase letter."),
        (11, "if not any(ch.isdigit() for ch in password):", "if not any(ch.isalpha() for ch in password):", "Passwords without a single digit would be accepted."),
        (14, "return False", "return True", "Passwords without an uppercase letter would be accepted."),
        (15, "if password.lower() in COMMON_PASSWORDS:", "if password in COMMON_PASSWORDS:", "Common passwords typed with a capital, like 'Password1', would be accepted."),
        (15, "if password.lower() in COMMON_PASSWORDS:", "if password.upper() in COMMON_PASSWORDS:", "Common passwords such as 'Password1' would be accepted."),
        (16, "return False", "return True", "Common passwords such as 'Password1' would be accepted."),
    ],
    "bank": [
        (2, "def __init__(self, balance=0, daily_limit=500):", "def __init__(self, balance=0, daily_limit=501):", "The default daily limit would be $501 instead of $500."),
        (5, "self.spent_today = 0", "self.spent_today = 1", "A new account would start the day as if $1 was already spent, so a full $500 withdrawal would be refused."),
        (11, "if amount > self.balance:", "if amount >= self.balance:", "Customers couldn't withdraw their exact full balance."),
        (13, "if self.spent_today + amount > self.daily_limit:", "if self.spent_today + amount >= self.daily_limit:", "A withdrawal that reaches exactly the daily limit would be refused."),
        (13, "if self.spent_today + amount > self.daily_limit:", "if self.spent_today + self.balance > self.daily_limit:", "The daily limit would be checked against the balance instead of the withdrawal, blocking customers with more than $500 and letting others go over the limit."),
        (13, "if self.spent_today + amount > self.daily_limit:", "if self.spent_today - amount > self.daily_limit:", "The daily limit would never stop a large withdrawal."),
        (16, "self.spent_today = self.spent_today + amount", "self.spent_today = amount", "Earlier withdrawals would be forgotten, so several smaller withdrawals could go past the daily limit."),
        (16, "self.spent_today = self.spent_today + amount", "self.spent_today = self.spent_today - amount", "Withdrawals would lower the day's total instead of raising it, so the daily limit would never kick in."),
    ],
    "checkout": [
        (6, "export const FREE_SHIPPING_FROM = 50;", "export const FREE_SHIPPING_FROM = 51;", "A $50.50 order would be charged $4.99 shipping it should get free."),
        (14, "if (amount >= 100) return isMember ? 0.15 : 0.1;", "if (amount > 100) return isMember ? 0.15 : 0.1;", "An order of exactly $100 would miss its 10% (members: 15%) discount."),
        (14, "if (amount >= 100) return isMember ? 0.15 : 0.1;", "if (amount >= 101) return isMember ? 0.15 : 0.1;", "Orders from $100 up to $101 would miss their 10% (members: 15%) discount."),
        (15, "if (isMember && amount >= 30) return 0.05;", "if (amount >= 30) return 0.05;", "Non-members would get the members-only 5% discount on orders of $30 or more."),
        (15, "if (isMember && amount >= 30) return 0.05;", "if (isMember && amount > 30) return 0.05;", "A member's order of exactly $30 would miss the 5% member discount."),
        (15, "if (isMember && amount >= 30) return 0.05;", "if (isMember && amount >= 31) return 0.05;", "Members' orders from $30 up to $31 would miss the 5% member discount."),
        (15, "if (isMember && amount >= 30) return 0.05;", "if (isMember || amount >= 30) return 0.05;", "Members would get 5% off even tiny orders, and non-members would get it on every order of $30 or more."),
        (20, 'if (items.length === 0) throw new Error("empty cart");', '// if (items.length === 0) throw new Error("empty cart");', "An empty cart would check out and be charged $4.99 shipping instead of being refused."),
        (23, 'if (opts.promo === "WELCOME5" && total > 20) total -= 5;', 'if (opts.promo === "WELCOME" && total > 20) total -= 5;', "Customers entering the WELCOME5 code would not get their $5 off."),
        (23, 'if (opts.promo === "WELCOME5" && total > 20) total -= 5;', 'if (opts.promo === "WELCOME5" && total > 20) total += 5;', "The WELCOME5 promo would add $5 to the bill instead of taking $5 off."),
        (23, 'if (opts.promo === "WELCOME5" && total > 20) total -= 5;', 'if (opts.promo === "WELCOME5" && total > 20) total -= 6;', "The WELCOME5 promo would take $6 off instead of $5."),
        (23, 'if (opts.promo === "WELCOME5" && total > 20) total -= 5;', 'if (opts.promo === "WELCOME5" && total > 21) total -= 5;', "Orders between $20 and $21 would not get the WELCOME5 discount."),
        (23, 'if (opts.promo === "WELCOME5" && total > 20) total -= 5;', 'if (opts.promo === "WELCOME5" && total >= 20) total -= 5;', "An order of exactly $20 would get the WELCOME5 discount, which is only for orders over $20."),
        (24, "if (total < FREE_SHIPPING_FROM) total += SHIPPING;", "if (subtotal(items) < FREE_SHIPPING_FROM) total += SHIPPING;", "Free shipping would be decided on the price before discounts, so orders that drop under $50 after a discount would still ship free."),
        (24, "if (total < FREE_SHIPPING_FROM) total += SHIPPING;", "if (total <= FREE_SHIPPING_FROM) total += SHIPPING;", "An order of exactly $50 would be charged $4.99 shipping instead of shipping free."),
    ],
    "ratelimit": [
        (10, "Self { capacity, tokens: capacity, refill_per_sec, last_refill: 0 }", "Self { capacity, tokens: capacity, refill_per_sec, last_refill: 1 }", "The first refill would count one second too few, so a drained bucket would recover more slowly."),
        (15, "let added = elapsed * self.refill_per_sec as u64;", "let added = elapsed * self.capacity as u64;", "The bucket would refill at its full capacity every second instead of the configured rate, letting bursts through."),
        (16, "self.tokens = (self.tokens as u64 + added).min(self.capacity as u64) as u32;", "self.tokens = (self.tokens as u64 + added).max(self.capacity as u64) as u32;", "Every refill would make the bucket at least full again, so the rate limit would never block anyone."),
        (17, "self.last_refill = now;", "self.last_refill = self.last_refill;", "Old time would be counted again on every call, so the bucket would keep refilling and almost never limit."),
        (22, "if self.tokens == 0 {", "if self.capacity == 0 {", "Requests would no longer be refused when the bucket is empty: the limiter would crash or wrap around instead."),
        (23, "return false;", "return true;", "Requests would be allowed when the bucket is empty, so the rate limit would never block anyone."),
        (25, "self.tokens -= 1;", "self.tokens += 1;", "Each request would add a token instead of using one, so the rate limit would never block anyone."),
    ],
    "wallet": [
        (1, "MAX_DEPOSIT = 10000", "MAX_DEPOSIT = 10001", "A $10,001 deposit would be accepted although the maximum is $10,000."),
        (2, "MAX_LOGIN_ATTEMPTS = 5", "MAX_LOGIN_ATTEMPTS = 6", "Attackers would get 6 PIN guesses before the account locks instead of 5."),
        (17, "self.failed_logins = 0", "self.failed_logins = 1", "New accounts would lock after only 4 wrong PINs instead of 5."),
        (20, "if self.failed_logins >= MAX_LOGIN_ATTEMPTS:", "# 🛡 check removed: if self.failed_logins >= MAX_LOGIN_ATTEMPTS:", "The account would never lock, so an attacker could guess PINs forever."),
        (20, "if self.failed_logins >= MAX_LOGIN_ATTEMPTS:", "if self.failed_logins > MAX_LOGIN_ATTEMPTS:", "Attackers would get a 6th PIN guess before the account locks."),
        (21, 'raise WalletError("account locked")', "raise WalletError(\"account locked\" + ' ' + str(pin))", "The locked-account error would show the PIN that was typed, leaking it into logs and screens."),
        (23, "self.failed_logins += 1", "self.failed_logins += 2", "Accounts would lock after only 3 wrong PINs instead of 5."),
        (23, "self.failed_logins += 1", "self.failed_logins -= 1", "Wrong PINs would never lock the account, so attackers could guess forever."),
        (23, "self.failed_logins += 1", "self.failed_logins = 1", "The account would never lock however many wrong PINs are tried."),
        (24, 'raise WalletError("wrong pin")', "raise WalletError(\"wrong pin\" + ' ' + str(pin))", "The wrong-PIN error would include the PIN that was typed, leaking it into logs and screens."),
        (25, "self.failed_logins = 0", "self.failed_logins = 1", "Each successful login would leave one failed attempt on record, so customers would be locked out after only 4 wrong PINs."),
        (29, "if amount <= 0 or amount > MAX_DEPOSIT:", "# 🛡 check removed: if amount <= 0 or amount > MAX_DEPOSIT:", "Zero, negative or huge deposits would be accepted, so a deposit of -$500 would quietly drain the balance."),
        (29, "if amount <= 0 or amount > MAX_DEPOSIT:", "if amount < 0 or amount > MAX_DEPOSIT:", "A $0 deposit would be accepted instead of rejected."),
        (29, "if amount <= 0 or amount > MAX_DEPOSIT:", "if amount <= 0 and amount > MAX_DEPOSIT:", "No deposit would ever be rejected, not even a negative or a $1,000,000 one."),
        (29, "if amount <= 0 or amount > MAX_DEPOSIT:", "if amount <= 0 or amount >= MAX_DEPOSIT:", "A deposit of exactly $10,000, the allowed maximum, would be rejected."),
        (29, "if amount <= 0 or amount > MAX_DEPOSIT:", "if amount <= 1 or amount > MAX_DEPOSIT:", "Deposits of $1 or less would be rejected."),
        (35, "if idempotency_key in self.processed:", "# 🛡 check removed: if idempotency_key in self.processed:", "Retrying the same payment would charge the customer twice."),
        (35, "if idempotency_key in self.processed:", "if order_id in self.processed:", "A retried payment would be charged twice, because the duplicate check looks at the wrong key."),
        (37, "if amount > self.balance:", "# 🛡 check removed: if amount > self.balance:", "Customers could pay more than their balance and go negative."),
        (37, "if amount > self.balance:", "if amount >= self.balance:", "Customers couldn't spend their exact full balance."),
        (46, "if already + amount > self.paid.get(order_id, 0):", "# 🛡 check removed: if already + amount > self.paid.get(order_id, 0):", "Refunds larger than what was paid would go through, handing out free money."),
        (46, "if already + amount > self.paid.get(order_id, 0):", "if already + amount > self.paid.get(order_id, 1):", "A $1 refund on an order that was never paid would go through."),
        (46, "if already + amount > self.paid.get(order_id, 0):", "if already - amount > self.paid.get(order_id, 0):", "Refunds larger than the payment would go through."),
        (46, "if already + amount > self.paid.get(order_id, 0):", "if amount > self.paid.get(order_id, 0):", "Several partial refunds could add up to more than was paid."),
        (48, "self.refunded[order_id] = already + amount", "self.refunded[order_id] = already - amount", "Refunds would not be remembered, so the same order could be refunded again and again."),
        (53, 'if not user.get("is_admin"):', '# 🛡 check removed: if not user.get("is_admin"):', "Any user, not just admins, could reverse a payment."),
        (53, 'if not user.get("is_admin"):', 'if not user.get("is_admin", True):', "Users without an is_admin flag would be treated as admins and could reverse payments."),
        (55, "amount = self.paid.pop(order_id, 0)", "amount = self.paid.get(order_id, 0)", "The same payment could be reversed again and again, crediting the money each time."),
        (55, "amount = self.paid.pop(order_id, 0)", "amount = self.paid.pop(order_id, 1)", "Reversing an order that was never paid would credit $1 out of nowhere."),
        (56, "self.balance += amount", "self.balance -= amount", "Reversing a payment would take the money away again instead of giving it back."),
        (60, "fee = round(amount * 0.015, 2)", 'fee = __import__("math").trunc((amount * 0.015) * 10 ** 2) / 10 ** 2', "The withdrawal fee would be cut off instead of rounded, so it could be a cent too low."),
        (60, "fee = round(amount * 0.015, 2)", "fee = round(amount * 0.015, 3)", "The fee would keep fractions of a cent instead of being rounded to cents."),
        (61, "return round(amount - fee, 2)", 'return __import__("math").trunc((amount - fee) * 10 ** 2) / 10 ** 2', "Payouts would be cut off instead of rounded, short-changing customers by up to a cent."),
        (61, "return round(amount - fee, 2)", "return round(amount + fee, 2)", "Withdrawals would add the fee to the payout instead of subtracting it, paying out more than was withdrawn."),
        (61, "return round(amount - fee, 2)", "return round(amount - fee, 3)", "Payouts would keep fractions of a cent instead of being rounded to cents."),
    ],
}


def key(example, line, before, after):
    return f"{example}|{line}|{before.strip()}|{after.strip()}"


def build():
    data = {key(ex, line, b, a): s for ex, rows in W.items() for line, b, a, s in rows}
    OUT.write_text(json.dumps({"note": "hand-written for the bundled examples; other code gets the sentence "
                                       "from the same Nexus call that writes the test",
                               "by_mutant": data}, indent=1, ensure_ascii=False))
    return data


if __name__ == "__main__":
    print(len(build()), "sentences ->", OUT.relative_to(ROOT))
