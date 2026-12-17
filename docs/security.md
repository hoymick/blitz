# 🛡 Security mode

Ordinary mutants ask *"would your tests notice an off-by-one?"*. Security mode asks *"would your
tests notice if a protection vanished?"*. Switch on **🛡 Security** in `/app` (or pass
`blitz run|fix|check --security`) and Blitz also plants these bugs, each a single change that
parses:

| Kind | Example change | Impact shown on the card |
|---|---|---|
| authorization | `if not user.get("is_admin"): raise …` removed | anyone could call reverse() without the permission it checks |
| idempotency | `if idempotency_key in self.processed: return …` removed | the same request could go through pay() twice (a double charge) |
| money rule | `if already + amount > paid: raise …` removed · `round(x, 2)` → truncation · fee sign flipped | refund() would let a customer refund more than they paid |
| lockout | `if self.failed_logins >= MAX_LOGIN_ATTEMPTS: raise …` removed | attackers could keep trying login() without ever being locked out |
| input validation | `if amount <= 0 or amount > MAX: raise …` removed | deposit() would accept invalid input |
| secret leak | `raise WalletError("wrong pin")` → `… + str(pin)` | the pin would be written into error messages / logs |

Guards are found structurally: an `if` without `else` whose body only raises or returns. They are
classified by the words in their condition. Smart mutants get a security angle too. The result is a
separate **Security score**, and the swarm is told what the bug would let someone do, so it writes
the test a security reviewer would want.

Measured on the **Wallet & refunds (fintech)** example, written for Blitz (its tests pass but only cover happy paths):

| | Mutation score | 🛡 Security score |
|---|---|---|
| Existing tests | 29% (12/41) | **8% (1/12)** |
| After `--fix --swarm 3 --security` (72.7s) | 100% | **100% (12/12)**, every security bug has a verified test |

The same numbers come out of project mode (`blitz check --security` on the wallet as a package).
In the browser with smart mutants on: 26% → 100%, security 6% → 100% (18 security mutants).


---
[← Back to the README](../README.md)
