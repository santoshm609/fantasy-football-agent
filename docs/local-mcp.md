# Local MCP Setup and Verification

Use the project's Python 3.11+ environment. Run these installation and synthetic test commands from the repository root.

```sh
.venv/bin/python -m pip install -e '.[test]'
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest -q tests/test_mcp.py
```

The protocol tests start an SDK server subprocess, discover all three tools, invoke them with mocked ESPN responses, and exercise sanitized errors. They require the official SDK dependency. A skipped protocol test means the SDK was unavailable.

## Keep credentials in the MCP process

Create a launcher locally, outside the repository and outside the paths available to Codex shell commands. Run these setup steps yourself. Keep the external credentials and launcher in a private directory and use permissions 0600 for the credential file and 0700 for the directory and executable launcher. The example below assumes your existing credential file uses trusted shell assignment syntax. If you use a local secret store, retrieve the same variables inside the launcher instead.

```sh
#!/bin/sh
set +x
set -eu
set -a
. '/absolute/private/path/to/your/espn-environment'
set +a
exec '/absolute/path/to/fantasy-agent/.venv/bin/python' -I -m fantasy_agent.server
```

The file supplies `ESPN_LEAGUE_ID`, `ESPN_TEAM_ID`, `ESPN_YEAR` and, for private leagues, both `ESPN_S2` and `ESPN_SWID`. Keep credential values out of Codex configuration, tool arguments, command lines and the shell that starts Codex. The launcher exports values only to its own child process and writes no stdout. A file permission of 0600 prevents access by other OS users. To prevent same-user agent shell commands from reading the file, keep Codex shell access sandboxed away from that location or use separate OS access controls. Do not grant unrestricted shell or filesystem access to sessions using private league credentials.

## Manually discover and invoke tools

Run the following yourself from the repository root. Use the launcher path as the argument. The SDK client starts the subprocess and performs initialization before discovery and invocation. Output stays in your terminal and contains normalized league data, which may still be private.

```sh
.venv/bin/python - '/absolute/private/path/to/launch-fantasy-agent' <<'PY'
import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    params = StdioServerParameters(command=sys.argv[1])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            for tool in (await session.list_tools()).tools:
                print(tool.name, tool.description)
                result = await session.call_tool(tool.name, {})
                print(result.model_dump_json(indent=2))

asyncio.run(main())
PY
```

Check the league settings, roster assignment and team records against ESPN. Confirm that the tools report missing source timestamps and any other unverified fields. Share only scrubbed findings.

## Connect Codex

In your user-level Codex configuration, point a local stdio server at the private executable. Add no ESPN environment variables to Codex.

```toml
[mcp_servers.fantasy_agent]
command = "/absolute/private/path/to/launch-fantasy-agent"
tool_timeout_sec = 30
```

Start a fresh local Codex session. Run `codex mcp list` in your terminal or use `/mcp` in the TUI. Then ask Codex to invoke `get_league_settings`, `get_my_roster`, and `get_standings`. Treat tool output as data from a private league when deciding what to use in a conversation. [Codex MCP configuration](https://developers.openai.com/codex/mcp)

## Milestone 2 contracts and synthetic examples

All three tools accept an empty JSON object. Each returns an envelope with `league_id`, `configured_team_id`, `season`, `status`, `data`, `sources` and `issues`. A source includes ESPN, the dataset name, UTC retrieval time, and a nullable upstream timestamp. Fields absent upstream remain null and are identified in `issues`. The examples below show selected fields from the `data` object.

| Tool | Example data excerpt |
| --- | --- |
| `get_league_settings` | `{"team_count":10,"current_week":12,"playoffs":{"qualifying_teams":6,"bye_count":null}}` |
| `get_my_roster` | `{"roster":{"team":{"team_id":7,"name":"Synthetic Owls"},"entries":[{"player":{"player_id":101,"name":"Synthetic Player"},"slot_id":23,"slot_name":"FLEX","role":"starter","eligible_slot_ids":[2,23,20]}]}}` |
| `get_standings` | `{"teams":[{"team":{"team_id":7,"name":"Synthetic Owls"},"rank":null,"playoff_seed":2,"wins":4,"losses":1,"ties":0,"points_for":555.25,"points_against":null}]}` |

A failed ESPN read returns MCP `isError: true` with a safe JSON text message and retry flag. For example, `{"code":"access_denied","message":"ESPN denied access. Check your league access and local cookies.","retryable":false}`.

## Diagnose an authenticated roster read

Run this yourself from the repository root with the path to your existing private launcher. It invokes only the read-only roster tool. On success it prints the status and the number of normalized entries, or null when entries are unavailable. On failure it prints the error code, retry flag and up to 20 schema diagnostics. Each diagnostic contains a field path and error type. Dynamic map keys appear as `*`.

```sh
.venv/bin/python - '/absolute/private/path/to/launch-fantasy-agent' <<'PY'
import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    async with stdio_client(StdioServerParameters(command=sys.argv[1])) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("get_my_roster", {})
            if result.isError:
                failure = json.loads(result.content[0].text)
                report = {key: failure.get(key) for key in ("code", "retryable", "diagnostics")}
                print(json.dumps(report, indent=2))
                return 1
            envelope = result.structuredContent
            entries = envelope["data"]["roster"]["entries"]
            print(json.dumps({
                "status": envelope["status"],
                "entry_count": None if entries is None else len(entries),
            }))
            return 0

raise SystemExit(asyncio.run(main()))
PY
```

After updating the checkout, start a fresh Codex session to reload its MCP server. If the read still fails, share the diagnostic JSON only. `invalid_json` identifies a decoding failure, `schema_validation` identifies malformed fields, and `league_identity_mismatch` or `season_mismatch` indicates a mismatch with the launcher configuration. The diagnostic omits actual and expected identifier values.
