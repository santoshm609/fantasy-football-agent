# Implementation Plan

Status: design approved with the decisions below. Milestone 1 was approved after live verification. Milestone 2 is authorized. Milestone 3 onward remains subject to review. See [architecture](architecture.md), [ESPN integration](espn-integration.md) and [MCP contracts](mcp-design.md).

Use Red, Green, Refactor for each milestone. Start with a failing behavioral test, implement the minimum needed, refactor after it passes and run the full suite after each implementation. Mock all external reads in unit and protocol tests. Live checks use locally supplied credentials and read-only calls. Record field coverage and limitations without storing private payloads.

| Order | Deliverable | First tests and exit condition |
|---|---|---|
| 1. Verify ESPN assumptions | Minimal read adapter and configuration after approval. Verify the configured league against the ESPN UI. | Start with failed config, secret redaction, timeout and settings-mapping tests. Capture only scrubbed fixture shapes. Verify access, team membership, scoring weights, lineup slot counts and available playoff period fields. Record gaps before adding consumers. See the [local verification procedure](espn-integration.md#milestone-1-verification). |
| 2. Ship the first usable slice | Local stdio process with `get_league_settings`, `get_my_roster` and `get_standings`. | Test schema discovery, descriptions, structured calls, typed missing values, tool errors, and stdout discipline. Exit when local Codex invokes each tool, values match the configured ESPN league, and repeatable mocked tests pass. |
| 3. Add start/sit evidence | Team and all rosters, weekly matchups, player search, stats, projections, injury status, schedule and `optimize_lineup`. | Test current fantasy/NFL period mapping, player ambiguity, missing and inconsistent projections, unknown rules, locks, byes, FLEX eligibility and deterministic ties. Check the optimizer against exhaustive small fixture lineups. Exit when Codex can explain a lineup or its evidence gaps. |
| 4. Add read-only trade analysis | `compare_players` and `simulate_trade` for single- and multi-player proposals. | Test ownership, duplicate players, uneven trades, roster capacity and missing scores. Assert that no input roster is mutated and no ESPN writes are possible. Compare roster depth and legal lineups with fixture expectations. |
| 5. Add waivers and playoff context | Current free agents, best-effort transactions and future-week analysis using verified playoff settings, standings and published schedules. | Test true empty versus unavailable feeds, different waiver states, capped lists, multi-week rounds, unknown seeding/bye rules and missing future projections. Exit when Codex can compare available waiver candidates and explain playoff tradeoffs using the evidence that exists. |

## V1 acceptance and feasibility

- League connection and ESPN parity are feasible if the read adapter can access and normalize the configured league. Verify settings, rosters and standings live, with discrepancies documented.
- Protocol discovery and invocation are feasible locally. Exercise every registered tool through an automated MCP test and smoke-test Codex against the initial league.
- Player data without screenshots is feasible for successfully retrieved fields. Verify stats, projections, schedule and designation independently so a working player lookup cannot mask missing feeds.
- Trade simulation is feasible in memory. Projection deltas require correctly scored, comparable data and verifiable lineup constraints.
- League-aware recommendations are feasible with partial evidence. ESPN alone cannot reliably promise future-week projections, full transaction history, injury forecasts, authoritative handcuffs, waiver outcomes or playoff odds. Qualitative future-week analysis using available schedules, standings and rules is accepted when projections are missing.
- Disclosure and test coverage are feasible for every implemented tool. Verify missing data and retrieval timestamps end to end. Deliberately unsupported capabilities remain visible in the design and tool descriptions.

## Approved product decisions

- ESPN is the only external provider for the initial MVP. Keep the provider boundary small and allow future implementations to supply normalized data.
- Playoff recommendations may be qualitative when future projections are unavailable. Report numeric deltas as unavailable when the evidence cannot support them.
- Return a limited lineup recommendation only when it fills every required slot, complies with verified rules and applicable locks, and explicitly states projection exclusions and the scope of optimality.
- Evaluate bounded player batches using the existing contracts during the player-intelligence milestone. Keep the tool catalog focused on distinct workflows.

## Future enhancement backlog

- Deterministic playoff scenario analysis for clinching, possible seeds and the remaining matchup outcomes that affect them. Implement only after verifying ESPN's tiebreaker order, division winner treatment, seeding, schedule and matchup rules. Validate against known outcomes, distinguish unresolved point-based ties from settled scenarios and expose the assumptions behind each conditional result.
