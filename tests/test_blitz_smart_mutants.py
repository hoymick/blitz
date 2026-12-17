"""Tests written by Blitz for `blitz.smart_mutants` (dogfood run, 2026-12-15), reviewed by hand.

The AI client is stubbed: `generate_smart_mutants` takes the chat function as an argument.
Blitz wrote 23 verified tests here; many targeted neighbouring mutants with the same input, so
they are consolidated below. Dropped in review: one test that subclassed `str` to fake
`find`/`rfind` (it tested the implementation, not behaviour).
"""

import json

from blitz.smart_mutants import MAX_SMART, _extract_json, generate_smart_mutants


def replying(entries):
    """A fake Nexus chat function that always returns `entries` as JSON."""
    def chat_fn(prompt, step=None):
        return (entries if isinstance(entries, str) else json.dumps(entries)), {"step": step}
    return chat_fn


def test_blitz_extract_json_array():
    assert _extract_json("[1, 2]") == [1, 2]
    payload = '[{"line": 1, "before": "x", "after": "y", "why": "z"}]'
    assert _extract_json(payload) == [{"line": 1, "before": "x", "after": "y", "why": "z"}]


def test_blitz_keeps_at_most_max_smart_proposals():
    code = "def add(a, b):\n    return a + b\n"
    afters = ["a - b", "a * b", "b - a", "a", "b", "a + a", "b + b"]
    entries = [{"line": 2, "before": "    return a + b", "after": f"    return {a}", "why": "bug"}
               for a in afters]
    mutants, call, error = generate_smart_mutants(code, replying(entries))
    assert error is None and call == {"step": "smart mutants"}
    assert len(mutants) == MAX_SMART == 6
    assert [m["id"] for m in mutants] == [0, 1, 2, 3, 4, 5]


def test_blitz_accepted_mutant_has_all_fields():
    code = "def f(x):\n    return x + 1\n"
    entries = [{"line": 2, "before": "    return x + 1", "after": "    return x + 2", "why": "off-by-one"}]
    [m], _, error = generate_smart_mutants(code, replying(entries))
    assert error is None
    assert m == {"id": 0, "line": 2, "before": "    return x + 1", "after": "    return x + 2",
                 "why": "off-by-one", "smart": True, "code": "def f(x):\n    return x + 2\n"}


def test_blitz_ids_start_at_start_id():
    code = "def f(a, b):\n    return a + b\n"
    entries = [{"line": 1, "before": "def f(a, b):", "after": "def f(a, c):", "why": "name"},
               {"line": 2, "before": "    return a + b", "after": "    return a - b", "why": "operator"}]
    mutants, _, _ = generate_smart_mutants(code, replying(entries), start_id=10)
    assert [m["id"] for m in mutants] == [10, 11]


def test_blitz_line_numbers_are_one_based():
    [m], _, _ = generate_smart_mutants("x = 1\n", replying(
        [{"line": 1, "before": "x = 1", "after": "x = 2", "why": "value"}]))
    assert (m["line"], m["before"], m["after"], m["code"]) == (1, "x = 1", "x = 2", "x = 2\n")
    [m], _, _ = generate_smart_mutants("def f():\n    return 1\n", replying(
        [{"line": 1, "before": "def f():", "after": "def g():", "why": "name"}]))
    assert m["code"] == "def g():\n    return 1\n"


def test_blitz_rejects_lines_past_the_end():
    one_line = [{"line": 2, "before": "x = 1", "after": "x = 2", "why": "off-by-one"}]
    assert generate_smart_mutants("x = 1\n", replying(one_line))[0] == []
    two_lines = [{"line": 3, "before": "    return 1", "after": "    return 2", "why": "bad"}]
    assert generate_smart_mutants("def f():\n    return 1\n", replying(two_lines))[0] == []


def test_blitz_skips_invalid_entries_without_error():
    mutants, call, error = generate_smart_mutants("x = 1\n", replying("[42]"))
    assert (mutants, error, call) == ([], None, {"step": "smart mutants"})
    entries = [{"line": 1, "before": "value = 1", "after": 123, "why": "bad"}]
    assert generate_smart_mutants("value = 1\n", replying(entries))[:3:2] == ([], None)


def test_blitz_rejects_a_no_op_but_keeps_a_real_change():
    code = "def add(a, b):\n    return a + b\n"
    entries = [{"line": 2, "before": "    return a + b", "after": "    return a + b", "why": "no change"},
               {"line": 2, "before": "    return a + b", "after": "    return a - b", "why": "operator"}]
    [m], _, _ = generate_smart_mutants(code, replying(entries))
    assert m["after"] == "    return a - b"


def test_diff_mode_prompt_names_the_changed_lines():
    from blitz.smart_mutants import build_prompt
    prompt = build_prompt("x = 1\n", focus_lines=[3, 4, 5, 9])
    assert "ONLY propose bugs on these lines (the ones that just changed): 3-5, 9." in prompt
    assert "ONLY propose" not in build_prompt("x = 1\n")
