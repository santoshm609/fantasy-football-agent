# Fantasy Agent

Fantasy Agent gives an MCP-capable assistant read-only access to an ESPN Fantasy Football league. It makes league rules, roster assignments, and standings available for questions that would otherwise require switching between ESPN pages or copying data into a conversation.

**Current release scope:** Milestone 2 MVP. One configured ESPN league and team per local server process. Codex is the initial MCP client.

## What works today

- Read scoring rules, lineup slot counts, and available playoff settings.
- Read the configured team's current roster, including ESPN-reported slot assignments and eligibility when available.
- Read league standings with available team records, points, ranks, and playoff seeds.
- Return typed results with source information, UTC retrieval timestamps, explicit missing fields, and sanitized errors.

### MCP tools

The [Model Context Protocol](https://modelcontextprotocol.io/) lets a client discover the server's tools and call them with structured inputs and outputs. The client interprets the returned data and writes the answer. The server handles ESPN access and normalization locally and requires no separate paid LLM API.

All three tools take an empty JSON object (`{}`). The server selects the league, season, and team from its startup configuration.

| Tool | Responsibility |
| --- | --- |
| `get_league_settings` | Return scoring rules, roster slot counts, the current scoring week, and available playoff configuration. |
| `get_my_roster` | Return the configured team's current roster, including starter, bench, and reserve assignments where known. |
| `get_standings` | Return team records, points for and against, and available ESPN ranks and playoff seeds. |

Try asking your MCP client:

- “How many RB, WR, and FLEX slots does my league use?”
- “Who is in my starting lineup, on my bench, and in IR?”
- “What is my team's record, and how many points has it scored?”
- “How many teams qualify for the playoffs, and which weeks are the rounds?”

## Architecture

```mermaid
flowchart LR
    User[User] --> Client[Codex or local MCP client]
    Client <-->|MCP over stdio| Server[Python MCP server]
    Server --> Service[League service]
    Service --> Adapter[ESPN adapter]
    Adapter -->|Read-only HTTPS GET| ESPN[ESPN Fantasy Football]
    Adapter --> Models[Pydantic domain models]
    Models --> Service
    Config[Server-only environment] --> Adapter
```

**Stack:** Python 3.11+, the official MCP Python SDK, Pydantic v2, Requests, and pytest. The league service bounds retries, the adapter maps ESPN responses to domain models, and the MCP layer publishes schemas and sanitizes tool errors.

| Path | Contents |
| --- | --- |
| `src/fantasy_agent/config.py` | Environment validation and credential handling |
| `src/fantasy_agent/domain.py` | Typed league settings, roster, and standings models |
| `src/fantasy_agent/espn.py` | Read-only HTTP adapter and normalization |
| `src/fantasy_agent/service.py` | League reads, timeouts, and retry coordination |
| `src/fantasy_agent/server.py` | MCP tools and stdio entry point |
| `tests/` | Synthetic fixtures, mocked HTTP tests, and MCP protocol tests |
| `docs/` | Architecture, implementation plan, and local verification guides |

## Local setup

From the repository root, using Python 3.11 or newer:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[test]'
```

Use [`.env.example`](.env.example) as the template for a private configuration file stored outside the repository. The application reads environment variables. The private launcher below loads the file for the server process.

| Variable | Value |
| --- | --- |
| `ESPN_LEAGUE_ID` | Your ESPN fantasy league ID |
| `ESPN_TEAM_ID` | Your fantasy team ID within that league |
| `ESPN_YEAR` | The ESPN fantasy season, such as `2026` |
| `ESPN_S2` | Your own ESPN session's `espn_s2` cookie for private leagues |
| `ESPN_SWID` | The matching `SWID` cookie for private leagues |

For a public league, leave both cookie variables blank. For a private league, supply both. Keep the configuration file owner-readable only (mode `0600`). Keep credentials out of client configuration, command arguments, prompts, logs, and version control.

## Connect an MCP client

Create a private executable launcher outside the repository (mode `0700`). The paths below are placeholders. Use a trusted local file containing shell assignments, or adapt the launcher to obtain the same variables from your local secret store.

```sh
#!/bin/sh
set +x
set -eu
set -a
. '/absolute/private/path/to/espn-environment'
set +a
exec '/absolute/path/to/fantasy-agent/.venv/bin/python' -I -m fantasy_agent.server
```

For Codex, add this entry to your user-level MCP configuration:

```toml
[mcp_servers.fantasy_agent]
command = "/absolute/private/path/to/launch-fantasy-agent"
tool_timeout_sec = 30
```

Start a fresh local Codex session and use `/mcp` to check discovery. Other local stdio MCP clients can launch the same executable. The [local MCP guide](docs/local-mcp.md) includes a standalone SDK client and a sanitized roster diagnostic.

The launcher passes credentials only to the server process. Use a sandbox or OS access controls to keep the configuration file outside agent shell access. Tool output can contain private league data even when credentials are kept separate.

## Run tests

```sh
.venv/bin/python -m pytest -q
```

The current suite has **68 passing tests**, including stdio discovery and invocation. Automated tests mock ESPN HTTP responses and use synthetic data. Authenticated ESPN checks are manual.

### Continuous integration

The [GitHub Actions workflow](.github/workflows/ci.yml) runs on pushes to `master` or `develop` and on pull requests targeting either branch. It tests Python 3.11, 3.12, 3.13, and 3.14 on GitHub-hosted Ubuntu runners. Each job installs `.[test]` from `pyproject.toml`, uses the pip download cache, verifies the MCP SDK can be imported, and runs the full pytest suite with skip reasons shown.

CI uses synthetic fixtures and mocked ESPN responses, including in the MCP stdio tests. The workflow grants read-only repository contents access and supplies no ESPN credentials.

## Limitations and roadmap

**Current limitations.** ESPN's fantasy web endpoints are undocumented and may change. The server reports missing fields instead of inferring them, including unknown playoff bye counts, upstream freshness, and unavailable ranks or player eligibility. Retrieval time records when the server read the response. Individual reads can reflect different snapshots. The server only reads ESPN data.

**Planned work.** Expand team and matchup reads, add player information and verified scoring inputs for lineup recommendations, then add trade simulation, waiver analysis, and qualitative playoff context. Deterministic clinching and seeding scenarios are a future enhancement contingent on verified league rules. Transactions, projections, lineup optimization, and recommendations are outside the current tool set.

## Design documentation

- [System architecture](docs/architecture.md)
- [ESPN integration and data availability](docs/espn-integration.md)
- [MCP tool design](docs/mcp-design.md)
- [Implementation plan and roadmap](docs/implementation-plan.md)
- [Local MCP setup and diagnostics](docs/local-mcp.md)
- [Product requirements](requirements.md) and [engineering guidelines](AGENTS.md)
