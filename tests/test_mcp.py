"""Exercise the real SDK client and server across a stdio subprocess."""

import asyncio
import json
import sys

import pytest

pytest.importorskip("mcp", reason="Install the project's MCP SDK dependency first")
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.exceptions import McpError


_FIXTURE_SERVER = """
from fantasy_agent.server import serve
from test_league_reads import league_payload, service_for
from test_espn import response
import asyncio

def respond(request, **kwargs):
    body = league_payload()
    if 'view=mRoster' in request.url:
        if ERROR == "access_denied":
            return response(403, text='synthetic-private-upstream')
        if ERROR == "schema_validation":
            body["teams"][0]["roster"]["entries"][0]["playerId"] = "synthetic-private-upstream"
    return response(200, body=body)

asyncio.run(serve(service_for(respond)))
"""


@pytest.mark.parametrize("error", [None, "access_denied", "schema_validation"])
def test_stdio_discovery_and_calls(error):
    async def exercise():
        from pathlib import Path

        tests_dir = str(Path(__file__).resolve().parent)
        source = _FIXTURE_SERVER.replace("ERROR", repr(error))
        params = StdioServerParameters(
            command=sys.executable,
            args=["-c", source],
            env={"PYTHONPATH": tests_dir},
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as mcp:
                await mcp.initialize()
                listed = await mcp.list_tools()
                tools = {tool.name: tool for tool in listed.tools}
                assert set(tools) == {"get_league_settings", "get_my_roster", "get_standings"}
                for name, tool in tools.items():
                    assert tool.description and len(tool.description) > 80
                    assert tool.inputSchema["additionalProperties"] is False
                    assert tool.outputSchema["type"] == "object"
                    result = await mcp.call_tool(name, {})
                    text = result.content[0].text
                    assert all(marker not in text for marker in (
                        "synthetic-cookie", "synthetic-swid", "private-owner", "synthetic-private-upstream",
                    ))
                    if error and name == "get_my_roster":
                        failure = json.loads(text)
                        assert result.isError and failure["code"] == error
                        assert failure["configured_team_id"] == 7
                        if error == "schema_validation":
                            assert failure["diagnostics"] == [{
                                "path": ["teams", 0, "roster", "entries", 0, "playerId"],
                                "type": "int_type",
                            }]
                        continue
                    assert not result.isError
                    assert result.structuredContent == json.loads(text)
                    envelope = result.structuredContent
                    assert envelope["sources"][0]["provider"] == "ESPN"
                    assert envelope["status"] == "partial"
                    assert envelope["configured_team_id"] == 7
                    if name == "get_league_settings":
                        assert envelope["data"]["team_count"] == 10
                        assert envelope["data"]["playoffs"]["bye_count"] is None
                    elif name == "get_my_roster":
                        assert envelope["data"]["roster"]["entries"][0]["slot_name"] == "FLEX"
                    else:
                        assert envelope["data"]["teams"][0]["wins"] == 4
                bad = await mcp.call_tool("get_standings", {"synthetic-secret": "x"})
                assert bad.isError and json.loads(bad.content[0].text)["code"] == "invalid_input"
                assert "synthetic-secret" not in bad.content[0].text
                with pytest.raises(McpError):
                    await mcp.call_tool("unknown", {})
                await mcp.send_ping()

    asyncio.run(asyncio.wait_for(exercise(), timeout=15))
