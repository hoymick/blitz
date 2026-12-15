"""Fixer verification logic, with a stubbed AI client (no network)."""

from blitz import fixer
from blitz.mutator import generate_mutants

CODE = "def can_vote(age):\n    if age >= 18:\n        return True\n    return False\n"
TESTS = (
    "from code_under_test import can_vote\n\n\n"
    "def test_can_vote():\n"
    "    assert can_vote(30) is True\n"
    "    assert can_vote(10) is False\n"
)


def boundary_mutant():
    mutants, _ = generate_mutants(CODE)
    return next(m for m in mutants if m["after"].strip() == "if age > 18:")


def reply(mid, body, reason="Your tests never check age 18."):
    return (
        f"REASON: {reason}\n\n```python\n"
        f"def test_blitz_{mid}():\n"
        f"    from code_under_test import can_vote\n\n"
        f"    {body}\n```\n"
    )


def stub(replies):
    """A chat_fn returning canned replies in order, recording prompts."""
    prompts = []

    def chat_fn(prompt, step):
        prompts.append(prompt)
        text = replies[len(prompts) - 1]
        return text, {"step": step, "model": "stub-model", "ms": 1, "tokens": {}}

    chat_fn.prompts = prompts
    return chat_fn


def test_parse_reply_strips_fences():
    reason, code = fixer.parse_reply(reply(3, "assert can_vote(18) is True"))
    assert reason == "Your tests never check age 18."
    assert code.startswith("def test_blitz_3():")
    assert "```" not in code


def test_verified_on_first_attempt():
    m = boundary_mutant()
    chat = stub([reply(m["id"], "assert can_vote(18) is True")])
    result = fixer.fix_mutant(CODE, TESTS, m, chat)
    assert result["verified"] is True
    assert result["attempts"] == 1
    assert result["model_used"] == "stub-model"
    assert result["reason"] == "Your tests never check age 18."


def test_rejects_test_that_does_not_catch_mutant_then_retries():
    m = boundary_mutant()
    chat = stub([
        reply(m["id"], "assert can_vote(30) is True"),   # passes on mutant too
        reply(m["id"], "assert can_vote(18) is True"),
    ])
    result = fixer.fix_mutant(CODE, TESTS, m, chat)
    assert result["verified"] is True
    assert result["attempts"] == 2
    assert "still passes on the MUTANT" in chat.prompts[1]  # error fed back


def test_rejects_test_that_fails_on_original():
    m = boundary_mutant()
    chat = stub([
        reply(m["id"], "assert can_vote(18) is False"),  # wrong on original
        reply(m["id"], "assert can_vote(18) is False"),
    ])
    result = fixer.fix_mutant(CODE, TESTS, m, chat)
    assert result["verified"] is False
    assert result["attempts"] == 2  # max 2 attempts
    assert "ORIGINAL" in chat.prompts[1]


def test_rejects_reply_without_named_test():
    m = boundary_mutant()
    chat = stub(["no code here", "still nothing"])
    result = fixer.fix_mutant(CODE, TESTS, m, chat)
    assert result["verified"] is False
    assert result["attempts"] == 2


def test_ai_failure_is_reported_not_raised():
    m = boundary_mutant()

    def broken(prompt, step):
        raise RuntimeError("network down")

    result = fixer.fix_mutant(CODE, TESTS, m, broken)
    assert result["verified"] is False
    assert "network down" in result["detail"]


def test_full_flow_rescores_with_verified_tests(monkeypatch):
    mutants, _ = generate_mutants(CODE)

    def fake_chat(prompt, step, **_):
        mid = int(prompt.split("test_blitz_")[1].split("`")[0])
        return reply(mid, "assert can_vote(18) is True"), {
            "step": step, "model": "stub-model", "ms": 1, "tokens": {}}

    monkeypatch.setattr(fixer.ai, "chat", fake_chat)
    events = []
    missed = [m for m in mutants if m["after"].strip() in ("if age > 18:", "if age >= 19:")]
    fixer.stream_fix(CODE, TESTS, [{"id": m["id"]} for m in missed], 50, emit=events.append)
    done = events[-1]
    assert done["type"] == "done"
    assert done["score_before"] == 50
    assert done["score_after"] == 100
    assert all(r["verified"] for r in done["results"])
    assert "def test_blitz_" in done["new_tests_text"]
    assert "def test_can_vote" in done["new_tests_text"]
    states = {e["state"] for e in events if e["type"] == "state"}
    assert {"writing", "verifying"} <= states
