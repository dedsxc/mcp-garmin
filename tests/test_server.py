import asyncio
import json
from unittest.mock import MagicMock

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from garminconnect import GarminConnectTooManyRequestsError

from mcp_garmin import server
from mcp_garmin.client import GarminAuthenticationError


def _run(coro):
    return asyncio.run(coro)


async def _list_tools():
    async with Client(server.mcp) as c:
        return await c.list_tools()


async def _call(name, args=None):
    async with Client(server.mcp) as c:
        return await c.call_tool(name, args or {}, raise_on_error=False)


@pytest.fixture
def fake_client(monkeypatch):
    client = MagicMock()
    monkeypatch.setattr(server, "_client", client)
    return client


def test_all_tools_have_annotations():
    tools = _run(_list_tools())
    assert len(tools) >= 100
    for t in tools:
        a = t.annotations
        assert a is not None, t.name
        assert a.readOnlyHint is not None, t.name
        assert a.destructiveHint is not None, t.name
        assert a.idempotentHint is not None, t.name
        assert a.openWorldHint is True, t.name


def test_deletes_are_destructive_and_reads_are_read_only():
    tools = {t.name: t.annotations for t in _run(_list_tools())}
    for name, a in tools.items():
        if name.startswith(("delete_", "remove_")):
            assert a.destructiveHint is True and a.readOnlyHint is False, name
        elif name.startswith(("upload_", "create_", "set_", "add_", "schedule_")):
            assert a.readOnlyHint is False and a.destructiveHint is False, name
        elif name.startswith("get_"):
            assert a.readOnlyHint is True and a.idempotentHint is True, name
    assert tools["delete_activity"].destructiveHint is True
    assert tools["delete_weigh_in"].destructiveHint is True


def test_fmt_json_is_compact():
    assert server._fmt_json({"a": [1, 2]}) == '{"a":[1,2]}'


def test_truncation(monkeypatch):
    monkeypatch.setattr(server, "CHARACTER_LIMIT", 100)
    out = server._truncate(server._fmt_json([{"x": "y" * 50}] * 10))
    assert out.startswith('[{"x":')
    assert "[TRUNCATED" in out
    assert "narrower date range" in out
    assert len(out) < 100 + 300


def test_tool_output_truncated(monkeypatch, fake_client):
    monkeypatch.setattr(server, "CHARACTER_LIMIT", 200)
    fake_client.get_activities.return_value = [{"activityId": i} for i in range(50)]
    fake_client.format_activity_summary.side_effect = lambda a: f"activity {a['activityId']} " + "x" * 40
    res = _run(_call("get_activities", {"limit": 50}))
    assert not res.is_error
    assert "[TRUNCATED" in res.content[0].text


def test_auth_error_maps_to_tool_error(fake_client):
    fake_client.get_stats.side_effect = GarminAuthenticationError("expired")
    res = _run(_call("get_daily_stats", {"cdate": "2026-11-30"}))
    assert res.is_error
    assert "mcp-garmin-init" in res.content[0].text


def test_rate_limit_maps_to_tool_error(fake_client):
    fake_client.get_stats.side_effect = GarminConnectTooManyRequestsError("slow down")
    res = _run(_call("get_daily_stats", {"cdate": "2026-11-30"}))
    assert res.is_error
    assert "429" in res.content[0].text


def test_not_found_maps_to_tool_error():
    exc = Exception("boom")
    exc.response = MagicMock(status_code=404)
    err = server._to_tool_error("get_activity", exc)
    assert isinstance(err, ToolError)
    assert "404" in str(err)


def test_gear_activities_limit_bounds(fake_client):
    fake_client.get_gear_activities.return_value = []
    res = _run(_call("get_gear_activities", {"gear_uuid": "abc"}))
    assert not res.is_error
    fake_client.get_gear_activities.assert_called_once_with("abc", 20)
    res = _run(_call("get_gear_activities", {"gear_uuid": "abc", "limit": 1000}))
    assert res.is_error


def test_download_activity_saves_file(monkeypatch, tmp_path, fake_client):
    monkeypatch.setenv("MCP_DOWNLOAD_DIR", str(tmp_path))
    fake_client.download_activity.return_value = b"<tcx/>"
    res = _run(_call("download_activity", {"activity_id": "123", "dl_fmt": "tcx"}))
    assert not res.is_error
    data = json.loads(res.content[0].text)
    assert data["size_bytes"] == 6
    assert (tmp_path / "activity_123.tcx").read_bytes() == b"<tcx/>"


def test_check_auth_points_to_init(fake_client):
    fake_client.check_auth.return_value = {"authenticated": False, "message": "Invalid or expired session"}
    res = _run(_call("check_auth"))
    assert "mcp-garmin-init" in res.content[0].text
