# How Blitz works

## The problem

AI now writes code faster than anyone can write tests for it. Test suites go
green while hiding real gaps: the boundary age of 18 that's never checked, the
coupon branch that never runs, the exact-balance withdrawal nobody tried.
Coverage numbers miss this, because a line can run without any test checking
what it does. Mutation testing finds these gaps by asking: *if this line were
wrong, would any test notice?*

## How it works

```
 Your code + your tests
          │
          ▼
 ┌─────────────────────┐      ┌──────────────────────────────┐
 │ AST mutator         │      │ 🧠 Smart mutants (Nexus Auto)│
 │ >= ↔ >, + ↔ -, ...  │      │ realistic bugs: off-by-one,  │
 │ one change/mutant   │      │ wrong variable, swapped args │
 └─────────┬───────────┘      └──────────────┬───────────────┘
           └───────────────┬─────────────────┘
                           ▼
          pytest per mutant, in a fresh temp dir,
          10 s timeout, 8 in parallel, streamed live (SSE)
                           │
              caught ✅ / missed ❌ / timeout ⏱
                           │
                           ▼  "⚡ Write missing tests"
   🐝 swarm: N agents per missed mutant, all in parallel
   (temperature 0.2→0.9, different angles: boundary, exact
   equality, error case, minimal input, property-style)
                           │
                           ▼
   Verify every candidate: passes on original AND fails on mutant;
   reject tests that inspect/patch the implementation
   → winner = simplest deterministic verified test 🏆
                           │
                           ▼
   Explain: breaking input (run on original vs mutant) +
   equivalence check for survivors (proposed input is executed)
                           │
                           ▼
   Re-score every mutant with the winners → raw + adjusted score
   e.g. Password checker (an example written for Blitz) 39% → 100%
```

## Examples

The picker has six demos. Each has tests that pass but are weak in a
realistic way:

- **Shopping cart** (default): only one happy-path cart is tested. The
  discount threshold, coupon, free-shipping boundary and tax rounding are
  never checked.
- **Voting age**: the boundary age 18 and the student discount are never
  checked.
- **Password checker**: tests use one strong and one obviously weak
  password, so the length limits, digit, uppercase and common-password
  rules are never checked one at a time.
- **Bank account**: the exact-balance and exact-daily-limit cases are never
  tested.
- **Wallet & refunds (fintech, 🛡 Security)**: payments, refunds, an idempotency key,
  admin-only reversal and a login lockout. The tests pass, but they never try a second refund, a
  replayed payment, a non-admin, a sixth login attempt, or check what an error message reveals.
- **Checkout (TypeScript, Vitest)**: two orders are tested, so the 100.00 discount tier, the
  member discount, the promo threshold and the free-shipping boundary are never pinned down.

## Screenshots

The landing page:

![Blitz landing page](landing-hero.png)

The swarm racing: 5 agents per missed bug, each lane writing and verifying its own test
(Password checker, replayed from a real run):

![Blitz swarm lanes racing](swarm-racing.png)

After the fix (an example written for Blitz): 28% → 100%, 65 attempts in 22.0s of wall-clock (238.7s of summed call time: parallel fan-out). The Nexus panel
groups calls by step with p50/p95 and tok/s:

![Blitz workspace after a swarm fix](app-after-swarm.png)

One fixed bug: the lanes (🏆 = the winner), the reason, the breaking input run on original vs
bug, and the verified test:

![A fixed mutant card](fixed-card.png)

TypeScript + Vitest: the Checkout example (written for Blitz), 48% → 100% with smart mutants, the swarm and breaking
inputs (real web run):

![Blitz on a TypeScript example](typescript.png)

⚔️ Race: the recorded live-demo race on Password checker. Blitz swarm 78.6s vs one sequential
agent 136.5s, 8/8 verified each:

![Race mode](race.png)

Inside a coding agent: the real recorded Claude Code run, with the Stop hook and `blitz_fix`:

![Works inside your coding agent](agents-section.png)


---
[← Back to the README](../README.md)
