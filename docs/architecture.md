# System Architecture

Status: approved with the recorded product decisions. Milestone 1 was approved after live settings verification. Implementation authorization now covers Milestone 2. See the [product requirements](../requirements.md) and [engineering guidelines](../AGENTS.md).

## Components and data flow

1. Codex launches a local Python MCP process over stdio. It discovers tools and supplies typed arguments. Codex uses returned evidence to explain recommendations and limitations.
2. The MCP layer validates requests, invokes the appropriate service and returns typed results with provenance. League and season are set at process startup.
3. The league service obtains data through one ESPN adapter. The adapter makes bounded HTTPS GET requests and maps upstream payloads to Pydantic domain models. Keep provider identifiers opaque outside the adapter. Distinguish fantasy teams from NFL teams, and ESPN matchup periods from NFL scoring weeks.
4. Pure analytics functions consume normalized values, enforce resolved league rules and return deterministic comparisons, lineups and trade simulations. They receive snapshots explicitly and never write back to ESPN.

One call shares fetched snapshots where possible. Related reads may arrive at different times, so each source gets a UTC retrieval timestamp and an upstream as-of timestamp when available. Retrieval time measures when the service read the data. Missing fields, truncation and unverified rules travel with the result. Startup validates configuration locally and defers network access until a tool requires it.

## Proposed repository layout

| Path | Responsibility |
|---|---|
| `pyproject.toml` | Package metadata, supported Python range and dependencies |
| `src/fantasy_agent/config.py` | Environment validation and credentials |
| `src/fantasy_agent/domain.py` | League, roster, player and availability models |
| `src/fantasy_agent/espn.py` | ESPN transport, response mapping and provider errors |
| `src/fantasy_agent/service.py` | Read orchestration and context assembly |
| `src/fantasy_agent/analytics.py` | Pure roster, lineup and trade calculations |
| `src/fantasy_agent/server.py` | MCP tool registration and error translation |
| `tests/` | Unit tests, scrubbed fixtures and protocol tests |
| `docs/` | Design and decision records |

## Dependencies and configuration

Use Python 3.11+, Pydantic v2 for domain validation and pytest for tests. The initial design proposed HTTPX. Milestone 1 selected Requests because it was available in the local test environment while HTTPX installation was blocked by network restrictions. Requests supports explicit connect/read timeouts, disabled redirects and a mocked transport. The adapter owns the HTTP dependency, and no other component depends on it. See the [timeout and retry policy](espn-integration.md#timeouts-and-retries). Milestone 2 uses the official Python MCP SDK and stdio, with one service coordinating read attempts and a 25-second response deadline. Dependency ranges are declared in `pyproject.toml`. A resolved lock remains pending installation in the target environment. Direct HTTP reads keep the request surface small and expose missing fields and HTTP errors. The community ESPN wrapper informs field discovery. ESPN is the sole external data provider for the initial MVP. Keep HTTP and ESPN field mappings in the adapter so another provider can later supply normalized models. Introduce an interface only when a second implementation needs one. Start without a shared cache, database, solver service, frontend or separately billed LLM API. [Official MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)

Require positive integer `ESPN_LEAGUE_ID`, `ESPN_TEAM_ID` and `ESPN_YEAR`; validate the supported season during league retrieval and check that the team belongs to the league. The configuration model enforces positive integer IDs, paired cookies and valid cookie characters across construction and updates. An empty pair in the environment is treated as unset. Load settings from the environment, keep cookies in memory and exclude local secret storage from version control. ESPN settings determine size, scoring, slots and playoff rules. Missing rules remain unknown.

## Feasibility and scope

Local MCP and deterministic computation are feasible independently of ESPN using fixtures. Live parity depends on authorization, verified field mappings and ESPN availability. Recommendations are feasible with disclosed evidence gaps. See [ESPN data feasibility](espn-integration.md), [contracts](mcp-design.md) and [approved product decisions](implementation-plan.md#approved-product-decisions). V1 excludes writes, notifications, deployment, persistent storage, additional providers and standalone LLM orchestration.
