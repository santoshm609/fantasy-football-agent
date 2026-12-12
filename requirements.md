# Fantasy Agent — Product Requirements

## 1. Objective

Build an extensible, league-aware fantasy sports assistant using the Model Context Protocol (MCP), starting with ESPN Fantasy Football.

The system should provide an AI client with access to real fantasy league data and analytical capabilities to generate personalized, data-driven fantasy football recommendations.

## 2. V1 Scope

- ESPN Fantasy Football integration.
- Read-only access to league and player information.
- MCP server exposing structured tools.
- Personalized trade evaluation.
- Lineup recommendations.
- Waiver wire analysis.
- Playoff strategy.

Codex will serve as the initial MCP client. A standalone agent runtime is outside the scope of V1.

## 3. League Configuration

The system must support configurable ESPN leagues rather than hardcoding league-specific information.

### Initial Integration

V1 targets ESPN NFL leagues. Connect to the configured season and support league-specific team counts, scoring rules, FLEX slots, and playoff formats.

League settings should be dynamically retrieved from ESPN wherever possible and treated as the source of truth.

### Authentication and Configuration

The system must support the following configuration parameters:

- ESPN_LEAGUE_ID
- ESPN_TEAM_ID
- ESPN_YEAR
- ESPN_S2
- ESPN_SWID

Private league authentication credentials must be securely stored locally and excluded from version control.

## 4. MCP Tools

### 4.1 League Intelligence

| Tool | Description |
|---|---|
| get_league_settings | Retrieve scoring, roster rules and playoff configuration. |
| get_my_roster | Retrieve the configured user's roster, starters and bench. |
| get_team_roster | Retrieve a specific team's roster. |
| get_all_rosters | Retrieve all rosters within the league. |
| get_standings | Retrieve league standings, records and points. |
| get_matchups | Retrieve fantasy matchups for a specified week. |
| get_transactions | Retrieve recent league transactions. |

### 4.2 Player Intelligence

| Tool | Description |
|---|---|
| search_players | Find players by name, position or NFL team. |
| get_player_stats | Retrieve available historical and weekly player statistics. |
| get_player_projections | Retrieve available projected fantasy points. |
| get_player_injury_status | Retrieve available player injury designations. |
| get_player_schedule | Retrieve upcoming NFL opponents for a player. |
| get_free_agents | Retrieve available players in the fantasy league. |

### 4.3 Analytical Tools

| Tool | Description |
|---|---|
| simulate_trade | Simulate a proposed trade without executing it. |
| compare_players | Compare players using available statistics and projections. |
| optimize_lineup | Identify the highest projected valid starting lineup. |

## 5. Functional Requirements

### 5.1 Trade Evaluation

The system must support:

- Single-player and multi-player trades.
- Before-and-after roster comparisons.
- Projected starting lineup impact.
- Positional depth analysis.
- Handcuff and injury considerations.
- Upcoming schedule considerations.
- Playoff-specific evaluation.

The AI client should provide an evidence-based recommendation, including benefits, risks and limitations.

### 5.2 Start/Sit Recommendations

The system must consider:

- League scoring format.
- Starting lineup constraints.
- Available player projections.
- Recent performance.
- Injury designations.
- Upcoming opponents.

### 5.3 Waiver Wire Analysis

The system must identify available players and support comparisons against players on the user's current roster.

Recommendations should account for positional needs, roster depth and potential upside.

### 5.4 Playoff Strategy

The system must support evaluating players and trades against user-specified future weeks.

Recommendations should account for league standings, playoff configuration and available NFL schedules.

## 6. Non-Functional Requirements

- All ESPN operations must be read-only.
- Tools must return structured, machine-readable responses.
- Responses must identify data sources and retrieval timestamps.
- Missing information must be explicitly identified.
- Player statistics and projections must never be fabricated.
- Deterministic calculations should be performed programmatically.
- External API failures must be handled gracefully.
- Credentials must never appear in logs or tool responses.
- The system must support local execution without paid API services.
- Components must be independently testable.
- The design should accommodate future fantasy platforms and sports.

## 7. Out of Scope

- Executing trades.
- Automatically modifying lineups.
- Submitting waiver claims.
- Frontend application.
- Persistent database.
- Cloud deployment.
- Scheduled notifications.
- Standalone LLM orchestration.
- Additional fantasy sports platforms.

## 8. Acceptance Criteria

V1 is successful when:

- The MCP server connects to the configured ESPN league.
- An MCP client can discover and invoke implemented tools.
- League settings, rosters and standings match ESPN.
- Player information can be retrieved without manually uploading screenshots.
- A proposed trade can be simulated without changing the actual roster.
- The AI client can generate league-aware recommendations using retrieved information.
- Unsupported or unavailable information is clearly disclosed.
- All implemented tools have automated tests.
