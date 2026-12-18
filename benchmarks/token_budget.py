"""An enforced per-arm token budget for the benchmarks (installed as blitz.ai.TOKEN_GUARD).

Every request reserves, atomically under a lock, an estimate of its prompt tokens plus the
`max_tokens` it is allowed to generate; `max_tokens` is sent to the API, so a reply can never be
longer than what the budget still holds. Parallel calls (Blitz's swarm) therefore cannot jointly
overshoot: each sees only what is left after the others' reservations. When the call returns,
the actual usage is charged and the unused part of the reservation is released. A request that
cannot fit at least MIN_OUTPUT tokens of reply is refused (TokenBudgetExhausted).

The prompt estimate is conservative (3 characters per token at first, then the worst ratio
observed on this arm's own calls, +5 %), so the only way to exceed the budget is a tokenizer
surprise larger than that margin; any such overshoot is recorded in `overshoot`, never hidden.
A call that times out is charged its whole reservation (its usage is unknown).
"""

import threading

MIN_OUTPUT = 256        # a reply budget below this can't hold a test: refuse the call instead
MAX_OUTPUT = 4096       # per-call reply cap, the same for every arm


class TokenBudgetExhausted(RuntimeError):
    pass


class TokenLedger:
    def __init__(self, budget, min_output=MIN_OUTPUT, max_output=MAX_OUTPUT):
        self.budget = int(budget)
        self.min_output, self.max_output = min_output, max_output
        self.used = 0            # tokens actually charged (prompt + completion of finished calls)
        self.held = 0            # reservations of calls still in flight
        self.calls = 0
        self.refused = 0
        self.overshoot = 0       # tokens charged beyond the budget (expected 0; recorded if not)
        self.tokens_per_char = 1 / 3.0
        self.lock = threading.Lock()

    def estimate(self, prompt):
        return int(len(prompt) * self.tokens_per_char * 1.05) + 16

    def reserve(self, prompt):
        with self.lock:
            est = self.estimate(prompt)
            room = self.budget - self.used - self.held - est
            if room < self.min_output:
                self.refused += 1
                raise TokenBudgetExhausted(f"token budget {self.budget:,} would be exceeded "
                                           f"(used {self.used:,}, in flight {self.held:,}, this prompt ~{est:,})")
            max_tokens = min(self.max_output, room)
            hold = est + max_tokens
            self.held += hold
            self.calls += 1
            return {"hold": hold, "prompt_est": est, "max_tokens": max_tokens}

    def settle(self, prompt, reservation, prompt_tokens, completion_tokens):
        with self.lock:
            self.held -= reservation["hold"]
            if prompt_tokens is None or completion_tokens is None:
                charged = reservation["hold"]          # usage unknown: charge the reservation
            else:
                charged = int(prompt_tokens) + int(completion_tokens)
                if prompt_tokens and prompt:
                    self.tokens_per_char = max(self.tokens_per_char, prompt_tokens / len(prompt))
            self.used += charged
            if self.used > self.budget:
                self.overshoot = self.used - self.budget

    def abort(self, reservation, charge=False):
        with self.lock:
            self.held -= reservation["hold"]
            if charge:
                self.used += reservation["hold"]
                if self.used > self.budget:
                    self.overshoot = self.used - self.budget

    def summary(self):
        return {"token_budget": self.budget, "tokens_charged": self.used, "calls_dispatched": self.calls,
                "calls_refused_by_budget": self.refused, "overshoot": self.overshoot,
                "max_output_per_call": self.max_output}
