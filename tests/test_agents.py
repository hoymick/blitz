"""`blitz agents install` configs and the Claude Code Stop hook."""

import json
import subprocess
import tomllib

from blitz import agents
from blitz.cli import main
from tests.test_project import proj  # noqa: F401 - fixture


def test_claude_config_merges_and_adds_skill_and_hook(tmp_path):
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}}))
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps({"permissions": {"allow": ["Bash(ls)"]}}))
    changes = agents.plan("claude", tmp_path, command="/opt/blitz", hook=True, threshold=70)
    mcp = json.loads(changes[".mcp.json"])
    assert mcp["mcpServers"]["other"] == {"command": "x"}
    assert mcp["mcpServers"]["blitz"] == {"command": "/opt/blitz", "args": ["mcp"]}
    settings = json.loads(changes[".claude/settings.json"])
    assert settings["permissions"] == {"allow": ["Bash(ls)"]}
    [group] = settings["hooks"]["Stop"]
    assert group["hooks"][0]["command"] == "/opt/blitz hook claude-stop --threshold 70"
    assert changes[".claude/skills/blitz/SKILL.md"].startswith("---\nname: blitz\n")
    # idempotent: installing twice doesn't duplicate the hook
    agents.write(tmp_path, changes)
    again = agents.plan("claude", tmp_path, command="/opt/blitz", hook=True, threshold=70)
    assert agents.diff(tmp_path, again) == ""


def test_codex_opencode_cursor_configs(tmp_path):
    (tmp_path / ".codex").mkdir()
    (tmp_path / ".codex" / "config.toml").write_text('model = "x"\n\n[mcp_servers.blitz]\ncommand = "old"\n')
    codex = tomllib.loads(agents.plan("codex", tmp_path, command="blitz")[".codex/config.toml"])
    assert codex["model"] == "x"
    assert codex["mcp_servers"]["blitz"]["command"] == "blitz"
    assert codex["mcp_servers"]["blitz"]["args"] == ["mcp"]
    assert codex["mcp_servers"]["blitz"]["env_vars"] == ["FIREWORKS_API_KEY"]
    assert codex["mcp_servers"]["blitz"]["tool_timeout_sec"] >= 600

    oc = json.loads(agents.plan("opencode", tmp_path, command="blitz")["opencode.json"])
    assert oc["mcp"]["servers"]["blitz"] == {"type": "local", "command": ["blitz", "mcp"]}
    cur = json.loads(agents.plan("cursor", tmp_path, command="blitz")[".cursor/mcp.json"])
    assert cur["mcpServers"]["blitz"] == {"type": "stdio", "command": "blitz", "args": ["mcp"]}


def test_install_cli_shows_diff_and_needs_yes(tmp_path, capsys):
    assert main(["agents", "install", "cursor", "--root", str(tmp_path), "--command", "blitz"]) == 1
    assert not (tmp_path / ".cursor" / "mcp.json").exists()
    assert main(["agents", "install", "cursor", "--root", str(tmp_path), "--command", "blitz", "--yes"]) == 0
    assert json.loads((tmp_path / ".cursor" / "mcp.json").read_text())["mcpServers"]["blitz"]["command"] == "blitz"
    assert "FIREWORKS_API_KEY" not in (tmp_path / ".cursor" / "mcp.json").read_text()


def _git(root, *args):
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t", "PATH": "/usr/bin:/bin:/usr/local/bin"}
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, env=env)


def test_stop_hook_blocks_once_when_changed_lines_are_untested(proj):  # noqa: F811
    _git(proj, "init", "-q")
    _git(proj, "add", "-A")
    _git(proj, "commit", "-q", "-m", "init")
    # an agent adds a loyalty discount (in a NEW, untracked file) with no test for it
    (proj / "src" / "shipcalc" / "loyalty.py").write_text(
        "def loyalty_discount(total, years):\n    if years >= 3:\n        return round(total * 0.9, 2)\n    return total\n")

    out = agents.claude_stop_hook(json.dumps({"stop_hook_active": False}), proj, threshold=80)
    assert out["decision"] == "block"
    assert "src/shipcalc/loyalty.py" in out["reason"] and "blitz_fix" in out["reason"]
    # second stop in a row: let Claude finish (no infinite loop)
    assert agents.claude_stop_hook(json.dumps({"stop_hook_active": True}), proj) is None


def test_stop_hook_is_silent_without_changes(proj):  # noqa: F811
    _git(proj, "init", "-q")
    _git(proj, "add", "-A")
    _git(proj, "commit", "-q", "-m", "init")
    assert agents.claude_stop_hook("{}", proj) is None


def test_env_file_stores_only_the_path(tmp_path):
    envf = tmp_path / "keys.env"
    envf.write_text("FIREWORKS_API_KEY=fw_secret_do_not_copy\n")
    for agent, rel in (("claude", ".mcp.json"), ("codex", ".codex/config.toml"), ("opencode", "opencode.json")):
        text = agents.plan(agent, tmp_path, command="blitz", env_file=envf)[rel]
        assert str(envf) in text and "fw_secret" not in text
    codex = agents.plan("codex", tmp_path, command="blitz", env_file=envf)
    agents.write(tmp_path, codex)
    again = tomllib.loads(agents.plan("codex", tmp_path, command="blitz2", env_file=envf)[".codex/config.toml"])
    assert again["mcp_servers"]["blitz"]["command"] == "blitz2"
    assert again["mcp_servers"]["blitz"]["env"]["BLITZ_ENV_FILE"] == str(envf)
