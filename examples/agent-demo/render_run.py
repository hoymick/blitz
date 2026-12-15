"""Render a recorded Claude Code stream-json transcript into RUN.md (real run, nothing invented).

Usage: render_run.py --work DIR --seconds N   (called by record.sh)
"""

import argparse
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK, TRANSCRIPT, OUT, DIFF = "TASK.md", "transcript.jsonl", "RUN.md", "agent.diff"


def short(text, n=1200):
    text = str(text).strip()
    return text if len(text) <= n else text[:n] + f"\n… ({len(text) - n} more characters)"


def scrub(text, work):
    """Replace machine-specific paths with placeholders."""
    text = str(text).replace("/private" + str(work), "<project>").replace(str(work), "<project>")
    text = re.sub(r"/(?:Users|home)/[^/\s\"']+/[^\s\"']*?/blitz/\.venv/bin/blitz", "blitz", text)
    text = re.sub(r"(?:/private)?/(?:var/folders|tmp)/[^\s\"'`]+?/shop", "<project>", text)
    text = text.replace("/private<project>", "<project>")
    return text


KEEP_EVENTS = {"assistant", "user", "result"}
DROP_KEYS = {"session_id", "uuid", "parent_tool_use_id", "request_id", "modelUsage", "permission_denials",
             "fast_mode_state", "written_at"}


def sanitize_transcript(path, work):
    """Keep only the conversation (no init event: it lists the recording machine's plugins,
    MCP servers and config) and replace machine paths with placeholders."""
    out = []
    for line in Path(path).read_text().splitlines():
        if not line.strip():
            continue
        ev = json.loads(line)
        if ev.get("type") not in KEEP_EVENTS:
            continue
        ev = {k: v for k, v in ev.items() if k not in DROP_KEYS}
        text = scrub(json.dumps(ev, ensure_ascii=False), work)
        text = re.sub(r"/(?:Users|home)/[^/\s\"']+", "~", text)
        out.append(text)
    Path(path).write_text("\n".join(out) + "\n")


def tool_result_text(content):
    if isinstance(content, list):
        return "\n".join(c.get("text", "") for c in content if isinstance(c, dict))
    return str(content)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--seconds", type=int, default=None)
    ap.add_argument("--threshold", type=int, default=None)
    args = ap.parse_args()
    work = Path(args.work)

    sanitize_transcript(HERE / TRANSCRIPT, work)
    events = [json.loads(l) for l in (HERE / TRANSCRIPT).read_text().splitlines() if l.strip()]
    steps, final, hooks, blitz_calls = [], None, [], []
    for ev in events:
        t = ev.get("type")
        if t == "assistant":
            for c in ev.get("message", {}).get("content", []):
                if c.get("type") == "text" and c.get("text", "").strip():
                    steps.append(("Claude", c["text"]))
                elif c.get("type") == "tool_use":
                    name = c.get("name", "")
                    if name.startswith("mcp__blitz__"):
                        blitz_calls.append(name.removeprefix("mcp__blitz__"))
                    inp = c.get("input", {})
                    if name in ("Edit", "Write"):
                        body = inp.get("new_string") or inp.get("content") or ""
                        steps.append((f"tool · {name} `{inp.get('file_path', '')}`", f"```python\n{short(body, 1500)}\n```"))
                    else:
                        steps.append((f"tool · {name}", f"```json\n{short(json.dumps(inp, indent=1), 600)}\n```"))
        elif t == "user":
            content = ev.get("message", {}).get("content", [])
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            for c in content:
                if c.get("type") == "tool_result":
                    text = tool_result_text(c.get("content"))
                    steps.append(("result", f"```\n{short(text, 1500)}\n```"))
                elif c.get("type") == "text" and "Blitz" in c.get("text", ""):
                    hooks.append(c["text"])
                    steps.append(("🛑 Blitz Stop hook", f"```\n{short(c['text'], 2000)}\n```"))
        elif t == "system" and "hook" in str(ev.get("subtype", "")):
            text = json.dumps(ev)
            if "Blitz" in text or "blitz" in text:
                body = ev.get("output") or ev.get("stdout") or ev.get("reason") or text
                hooks.append(str(body))
                steps.append(("🛑 Blitz Stop hook", f"```\n{short(body, 2000)}\n```"))
        elif t == "result":
            final = ev

    after = json.loads((HERE / ".after.json").read_text()) if (HERE / ".after.json").exists() else None
    pytest_out = (HERE / ".pytest.txt").read_text().strip().splitlines()[-1:] if (HERE / ".pytest.txt").exists() else []
    diff = (HERE / DIFF).read_text() if (HERE / DIFF).exists() else ""

    hook_log = [json.loads(l) for l in (HERE / ".hook.jsonl").read_text().splitlines()] \
        if (HERE / ".hook.jsonl").exists() else []
    first = next((h for h in hook_log if "score" in h), None)
    before_score = first["score"] if first else None

    lines = [
        "# Real run: Claude Code closes its own test gaps with Blitz",
        "",
        "Recorded with `examples/agent-demo/record.sh` (Claude Code headless, `claude -p`, stream-json). "
        "Everything below comes from that run's transcript and measurements. Paths are shortened; nothing "
        "else is edited.",
        "",
        "## Task given to Claude",
        "",
        "> " + (HERE / TASK).read_text().strip().replace("\n", "\n> "),
        "",
        "## Numbers",
        "",
        "| | |",
        "|---|---|",
        f"| Stop hook threshold | {args.threshold}% |" if args.threshold is not None else "",
        (f"| Mutation score on the changed lines when Claude first tried to stop (Stop hook, "
         f"{first['seconds']}s, no AI) | **{before_score}%** ({first['caught']}/{first['total']}) → "
         f"{first['decision']} |") if first else "| Stop hook | no decision logged |",
        f"| Mutation score on the changed lines at the end (`blitz check --diff HEAD`) | **{after['score']}%** "
        f"({after['caught']}/{after['total']} planted bugs caught) |" if after else "| After | n/a |",
        f"| Blitz MCP calls by Claude | {', '.join(blitz_calls) or 'none'} |",
        f"| Project test suite at the end | {pytest_out[0] if pytest_out else 'n/a'} |",
        f"| Wall-clock | {args.seconds}s |" if args.seconds else "",
        f"| Claude turns | {final.get('num_turns')} |" if final else "",
        "",
        "## Transcript",
        "",
    ]
    for who, text in steps:
        lines += [f"**{scrub(who, work)}**", "", scrub(text, work), ""]
    if hook_log:
        lines += ["## Stop hook decisions (`blitz hook claude-stop --log`)", ""]
        for h in hook_log:
            lines += [f"- {h['at']} · {h['decision']}" + (f" · score {h['score']}% ({h['caught']}/{h['total']})"
                      if "score" in h else "") + (f" · {h['skipped']}" if h.get("skipped") else "")]
            if h.get("reason"):
                lines += ["", "```", scrub(h["reason"], work), "```"]
        lines += [""]
    if final and final.get("result"):
        lines += ["## Claude's final message", "", scrub(final["result"], work), ""]
    if diff:
        lines += ["## The final diff (src + tests)", "", "```diff", scrub(diff, work).strip(), "```", ""]
    (HERE / OUT).write_text("\n".join(l for l in lines if l is not None) + "\n")
    for tmp in (".after.json", ".pytest.txt", ".hook.jsonl"):
        (HERE / tmp).unlink(missing_ok=True)


if __name__ == "__main__":
    main()
