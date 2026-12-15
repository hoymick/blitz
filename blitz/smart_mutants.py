"""Level 3 Part B: AI-proposed "smart" mutants.

Asks Nexus Auto for up to 6 realistic bugs a developer might actually
write that the AST rules don't cover (off-by-one in ranges/slices, wrong
variable, swapped arguments, missing edge cases, wrong defaults).

Each proposal is applied by replacing exactly one line, then validated:
it must parse, must actually change the code, and must not duplicate an
AST mutant (or another smart mutant).
"""

import ast
import json
import re

MAX_SMART = 6

_PROMPT_TEMPLATE = """You are an expert {label} developer helping with mutation testing of the module below.

```{fence}
{code}
```

A rule-based mutator already creates these simple mutants: {rules}.

Propose up to {max_smart} additional REALISTIC bugs a developer might actually write by mistake that those rules do NOT cover. Examples: an off-by-one in a range or slice, using the wrong variable, swapped function arguments, a missing edge case like an empty list, a wrong default value.

Return STRICT JSON only — a JSON array, no prose, no markdown fences:

[{{"line": <1-based line number in the module above>, "before": "<the exact original line>", "after": "<the replacement line containing the bug>", "why": "<one short sentence explaining the bug>"}}]

Rules:
- "before" must be exactly that line's text, including indentation.
- "after" replaces exactly that one line and keeps the same indentation.
- The whole module must still be valid {label}.
- Each entry must be a different, plausible bug.
"""


_RULES = {
    "python": "flipped comparison operators (>= <-> >, < <-> <=, == <-> !=), + <-> -, True <-> False, "
              "integer constants changed by 1, and removed `not`",
    "js": "flipped comparison operators (>= <-> >, < <-> <=, === <-> !==, == <-> !=), + <-> -, += <-> -=, "
          "&& <-> ||, true <-> false, integer constants changed by 1, and removed `!`",
}


_SECURITY_ANGLE = """

SECURITY MODE: propose SECURITY bugs only, the kind that lose money or leak data. For example: an
authorization / ownership check that is skipped or weakened, input validation that lets negative,
zero or huge amounts through, a refund or withdrawal limit that is off, a payment that can be
applied twice (idempotency), a login attempt counter that never locks, a secret written into a
log or error message, rounding that leaks cents. Add to each entry:
"kind": one of "auth", "validation", "money", "idempotency", "lockout", "secret_leak", and
"impact": "<what an attacker or customer could do, in plain English, e.g. anyone could refund an order twice>"."""


def _ranges(lines):
    lines = sorted(set(lines))
    out, start = [], None
    for i, n in enumerate(lines):
        if start is None:
            start = n
        if i + 1 == len(lines) or lines[i + 1] != n + 1:
            out.append(f"{start}" if start == n else f"{start}-{n}")
            start = None
    return ", ".join(out)


def build_prompt(code, lang=None, security=False, focus_lines=None):
    label = getattr(lang, "label", "Python")
    prompt = _PROMPT_TEMPLATE.format(code=code.strip(), max_smart=MAX_SMART, label=label,
                                     fence=getattr(lang, "fence", "python"),
                                     rules=_RULES["python" if label == "Python" else "js"])
    if focus_lines:  # diff mode: only the changed lines are mutated, so only ask about those
        prompt += (f"\n\nONLY propose bugs on these lines (the ones that just changed): {_ranges(focus_lines)}. "
                   "Entries on other lines are discarded.")
    return prompt + (_SECURITY_ANGLE if security else "")


def _extract_json(text):
    """Pull a JSON array out of a model reply (fences tolerated)."""
    text = (text or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    start, end = text.find("["), text.rfind("]")
    if start == -1 or end == -1 or end < start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, list) else None


def generate_smart_mutants(code, chat_fn, start_id=0, existing_codes=(), lang=None, security=False,
                           focus_lines=None):
    """Ask the AI for smart mutants.

    Returns (mutants, ai_call_record, error_or_None). A failed call or bad
    JSON yields no mutants plus an error string; the caller keeps going.
    """
    normalize = lang.normalize if lang is not None else (lambda c: ast.unparse(ast.parse(c)))
    reply, call = chat_fn(build_prompt(code, lang, security, focus_lines), step="smart mutants")
    entries = _extract_json(reply)
    if entries is None:
        return [], call, "Nexus did not return valid JSON for smart mutants."

    try:
        baseline_norm = normalize(code)
    except SyntaxError:
        return [], call, "Original code does not parse."

    seen = set(existing_codes) | {baseline_norm}
    lines = code.splitlines()
    ends_with_newline = code.endswith("\n")

    mutants = []
    for entry in entries:
        if len(mutants) >= MAX_SMART:
            break
        if not isinstance(entry, dict):
            continue
        try:
            line_no = int(entry.get("line"))
        except (TypeError, ValueError):
            continue
        before = entry.get("before")
        after = entry.get("after")
        why = entry.get("why") or ""
        if not isinstance(before, str) or not isinstance(after, str) or not after.strip():
            continue
        idx = line_no - 1
        if not (0 <= idx < len(lines)):
            continue
        if lines[idx].rstrip() != before.rstrip():
            continue  # model referenced a line that doesn't match
        if lines[idx].rstrip() == after.rstrip():
            continue  # no actual change
        candidate_lines = list(lines)
        candidate_lines[idx] = after
        candidate = "\n".join(candidate_lines) + ("\n" if ends_with_newline else "")
        try:
            normalized = normalize(candidate)
        except SyntaxError:
            continue  # broken proposal
        if normalized in seen:
            continue  # duplicate of an AST mutant / another smart mutant / original
        seen.add(normalized)
        mutants.append({
            "id": start_id + len(mutants),
            "line": line_no,
            "before": lines[idx].rstrip(),
            "after": after.rstrip(),
            "why": why.strip(),
            "smart": True,
            "code": candidate,
            **({"security": True, "kind": str(entry.get("kind") or "validation"),
                "impact": str(entry.get("impact") or why).strip()} if security else {}),
        })
    return mutants, call, None
