# MCP Tool Design

Status: approved for later milestones with the requirements below. All tools act on the configured league and season. ESPN operations are read-only and analytics run in memory.

## Transport and registration

Use stdio and the official Python MCP SDK. Codex launches the installed server as a local subprocess. Its server entry invokes a user-managed launcher that provides the ESPN variables only to the server process. See the [local launch and verification guide](local-mcp.md). Reserve stdout for protocol messages and stderr for sanitized logs. Negotiate protocol support at initialization and verify `tools/list` and `tools/call` through the SDK and the actual Codex client. Register a tool once its contract passes tests. Every tool must publish a natural-language description in `tools/list` covering when to use it, known coverage limits, and how to interpret relevant fields, partial results or scoring basis. Test these descriptions alongside schemas. For example, describe `get_player_projections` as a weekly comparison aid whose missing rows indicate unavailable ESPN projections and whose points are comparable only on the same scoring basis. [Codex MCP configuration](https://developers.openai.com/codex/mcp) [MCP stdio transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)

## Shared schemas

Publish typed JSON Schema input and output using Pydantic models. Inputs are objects with unknown keys rejected. League and team IDs are positive integers. ESPN player IDs are signed nonzero integers, including negative D/ST IDs; `week` is a positive NFL scoring week validated against the selected ESPN season. Lists of IDs or weeks are unique and nonempty when supplied. Results use a typed object envelope:

| Field | Type and meaning |
|---|---|
| `league_id`, `configured_team_id`, `season` | Positive integers |
| `status` | `ok`, `partial`, or `unavailable` |
| `data` | Tool-specific object or null when no usable result exists |
| `sources` | List of objects with `provider`, `dataset`, UTC `retrieved_at`, and nullable UTC `upstream_as_of` |
| `issues` | List of objects with `code`, `path` and safe `message` for missing, stale or truncated evidence |

Normal successes and evidence gaps use `structuredContent` with a JSON text representation for compatibility. Use null for unknown scalars. An empty list means the query succeeded and found no items within its stated coverage. Capped lists include `truncated` and coverage details. Points are finite JSON numbers and actuals and projections carry their own scoring basis. Team and player references carry IDs and display names. [MCP tools and structured output](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)

## League tools

| Tool | Input object fields | Data object fields |
|---|---|---|
| `get_league_settings` | None | `team_count`, `scoring_rules[]` (stat, points, modifiers), `slots[]` (slot, count, role), `playoffs` (round weeks, qualifying teams, bye count, seeding rules), `current_week` |
| `get_my_roster` | None | `roster` for configured team |
| `get_team_roster` | `team_id` | `roster` for requested team |
| `get_all_rosters` | None | `rosters[]`, `coverage` |
| `get_standings` | None | `teams[]` (team, rank, wins, losses, ties, points for and against, playoff seed when available) |
| `get_matchups` | `week` | `week`, `matchup_period`, `matchups[]` (teams, scores, score scope, status or bye) |
| `get_transactions` | `limit` (default 25, max 50) | `transactions[]` (type, timestamp, known teams and player movements), `coverage`, `truncated` |

A roster carries a team reference and `entries[]` with player reference, assigned slot, starter/bench/reserve role and known eligible slots.

## Player tools

| Tool | Input object fields | Data object fields |
|---|---|---|
| `search_players` | One or more of `name`, `position`, `nfl_team`; `limit` (default 25, max 50) | `players[]` (reference, position, NFL team), `coverage`, `truncated` |
| `get_player_stats` | `player_id`, optional `weeks[]`; omitted requests available configured-season weeks | `player`, `weeks[]` (week, actual points, scoring basis, available stat values) |
| `get_player_projections` | `player_id`, `weeks[]` | `player`, `weeks[]` (week, projected points, scoring basis) |
| `get_player_injury_status` | `player_id` | `player`, `designation`, `reported_at` |
| `get_player_schedule` | `player_id`, `weeks[]` | `player`, `nfl_team`, `weeks[]` (week, opponent, kickoff, game/bye/unknown status) |
| `get_free_agents` | Optional `position`, `limit` (default 25, max 50) | `players[]` (reference, NFL team, position, availability status), `coverage`, `truncated` |

## Bounded player retrieval evaluation

Use the existing multi-player `compare_players` contract to combine up to 10 players in one MCP call. ESPN's community adapter demonstrates a player-card view with multiple IDs in one filter, so one upstream request may serve compatible datasets. Measure fixture and authorized live results at the player-intelligence milestone. Check request counts, response size, data parity, and how omissions, throttling and request limits behave. Reuse one result within a call and report missing players by ID. Keep the current tool catalog unless a demonstrated client workflow still requires repeated calls and tests show that bounded batching preserves coverage. Prefer extending an existing contract over introducing overlapping tools. [ESPN player-card filter implementation](https://github.com/cwendt94/espn-api/blob/master/espn_api/requests/espn_requests.py)

## Analytical tools

| Tool | Input object fields | Data object fields |
|---|---|---|
| `compare_players` | `player_ids[]` (2–10), `weeks[]` | `players[]` with requested weekly actuals, projections and scoring basis where available |
| `optimize_lineup` | `week`, optional `team_id` defaulting to configured team | `week`, `lineup` (slot assignments and projected total), `excluded_players[]`, `optimality_scope` |
| `simulate_trade` | `partner_team_id`, `send_player_ids[]`, `receive_player_ids[]`, optional `weeks[]` defaulting to the resolved current scoring week | `teams[]` (before/after rosters, positional depth, rule conflicts), `weeks[]` (before/after lineups and nullable deltas), available injury and schedule context |

Optimize using exact slot assignment with one athlete per starting slot and a deterministic tie break by canonical slot order and player ID. Preserve known locked assignments when the requested week is in progress. If rules or lock state cannot establish validity, report unavailable. With incomplete projections, return an assignment only if it fully fills all required slots using verified eligible, scored players, label it optimal within the scored subset, and disclose exclusions. A full-roster optimum requires verified comparable projections for all relevant candidates. Missing scores never become zero.

Trades validate current ownership, disjoint sets and a distinct partner against a shared roster snapshot. Report any post-trade capacity conflict and required moves without inventing drops. Weekly deltas require comparable valid before/after assignments and sufficient projection coverage to support the comparison. Handcuff and upside discussion can use available evidence in Codex. No authoritative depth chart relationship, numerical upside forecast or playoff odds is implied.

## Errors

Use MCP protocol errors for malformed protocol requests and unknown tools. The three Milestone 2 tools reject any supplied argument with a sanitized execution error. Return sanitized execution errors with `isError: true` and JSON text containing `configured_team_id`, `code`, `message`, `retryable` and sanitized `diagnostics` for invalid domain input, denied access, network failure, throttling or unexpected upstream schema changes. Keep normal evidence gaps in the typed envelope. Verify that the selected SDK preserves this distinction and returns schema-valid structured successes through Codex.
