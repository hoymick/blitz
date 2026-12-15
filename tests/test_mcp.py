"""MCP server for coding agents: tools over an in-memory MCP client (AI stubbed)."""

import re

import pytest

pytest.importorskip("mcp")

from mcp import Client  # noqa: E402

from blitz import ai, fixer  # noqa: E402
from blitz_mcp import tools  # noqa: E402
from blitz_mcp.server import mcp  # noqa: E402
from tests.test_project import proj  # noqa: E402,F401 - fixture


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def stub_ai(monkeypatch):
    """A fake Nexus: always proposes the weight-20 boundary test for the asked mutant."""
    def fake_chat(prompt, step, temperature=None, model=None, group=None):
        m = re.search(r"test_blitz_(\d+)", prompt)
        mid = m.group(1) if m else "0"
        return (f"REASON: nobody tests exactly 20 kg.\n```python\nfrom shipcalc.fees import shipping_fee\n\n"
                f"def test_blitz_{mid}_at_20():\n    assert shipping_fee(20) == 45\n```\n",
                {"step": step, "group": group or step, "model": "stub", "ms": 1, "tokens": {}})

    monkeypatch.setattr(fixer.ai, "chat", fake_chat)
    monkeypatch.setattr(ai, "is_enabled", lambda: True)


@pytest.fixture(autouse=True)
def _clear_sessions():
    yield
    for key in list(tools._sessions):
        tools._drop_session(key)


@pytest.mark.anyio
async def test_server_lists_three_tools_with_schemas():
    async with Client(mcp, raise_exceptions=True) as c:
        listed = {t.name: t for t in (await c.list_tools()).tools}
    assert set(listed) == {"blitz_check", "blitz_fix", "blitz_explain"}
    props = listed["blitz_check"].input_schema["properties"]
    assert {"path", "diff_ref", "smart", "max_files"} <= set(props) and "ctx" not in props
    assert listed["blitz_explain"].input_schema["required"] == ["mutant_id"]


@pytest.mark.anyio
async def test_check_then_explain_gives_breaking_input(proj, stub_ai):  # noqa: F811
    progress = []

    async def on_progress(p, total, message):
        progress.append(message)

    async with Client(mcp, raise_exceptions=True) as c:
        res = await c.call_tool("blitz_check", {"path": str(proj), "smart": False},
                                progress_callback=on_progress)
        assert not res.is_error
        out = res.structured_content
        assert out["total_mutants"] == 14 and out["missed"] == out["total_mutants"] - out["caught"]
        boundary = next(m for m in out["missed_mutants"] if m["change"].endswith("if weight_kg >= 20:"))
        assert boundary["file"] == "src/shipcalc/fees.py"
        assert any("Baseline" in (m or "") for m in progress)

        res = await c.call_tool("blitz_explain", {"mutant_id": boundary["id"]})
        ex = res.structured_content
    assert ex["breaking_input"] == {"call": "shipping_fee(20)", "original": "45", "bug": "60"}
    assert "test_blitz_" in ex["verified_test"] and ex["why_tests_miss_it"]


def test_fix_writes_verified_tests_into_project(proj, stub_ai):  # noqa: F811
    out = tools.fix(str(proj), swarm=1, write=True, smart=False)
    assert out["verified_tests"] >= 1 and out["score_after"] > out["score_before"]
    assert out["written"] == ["tests/test_blitz_shipcalc_fees.py"]
    written = (proj / "tests" / "test_blitz_shipcalc_fees.py").read_text()
    assert "shipping_fee(20) == 45" in written
    fixed = next(r for r in out["results"] if r["verified"])
    assert fixed["breaking_input"].startswith("shipping_fee(20)")


@pytest.mark.anyio
async def test_errors_are_tool_errors_not_crashes(tmp_path):
    async with Client(mcp, raise_exceptions=True) as c:
        res = await c.call_tool("blitz_check", {"path": str(tmp_path / "nope")})
        assert res.is_error and "Not a directory" in res.content[0].text
        res = await c.call_tool("blitz_explain", {"mutant_id": 1})
        assert res.is_error and "blitz_check first" in res.content[0].text
