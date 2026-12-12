# ESPN Integration

Status: approved with ESPN as the sole external data provider for the initial MVP. Source inspection establishes candidate reads. League settings and the three Milestone 2 MCP tools have been verified with a configured ESPN league.

## Read strategy and authentication

Use ESPN's fantasy football web data through one adapter. Start with the current-season league resource keyed by year and league ID and request only the required views. Treat the routes and fields as undocumented integration details, with no assumed stability, completeness or rate-limit guarantee. Compare normalized results with the ESPN UI during approved smoke testing. Historical seasons are outside the proposed MVP guarantee. The community integration shows league settings, team, roster, matchup, standings, player and pro schedule reads. [Community request implementation](https://github.com/cwendt94/espn-api/blob/master/espn_api/requests/espn_requests.py)

Public reads can omit cookies if ESPN grants access. For private leagues, use authorization from the user's own ESPN session. Map `ESPN_S2` to `espn_s2` and `ESPN_SWID` to `SWID`. Send cookies only to the approved HTTPS ESPN fantasy origin, disable automatic redirects, and keep log output free of headers, payloads and raw exceptions. Renew expired cookies manually through the user's own session. No password collection or login automation. [Community cookie and access handling](https://github.com/cwendt94/espn-api/blob/master/espn_api/requests/espn_requests.py)

## Data feasibility

| Data or requirement | Feasibility and handling |
|---|---|
| League settings | Likely via `mSettings`. Validate scoring weights, slot counts and eligibility mapping. A multi-week fantasy round can span several scoring weeks. Verify custom seeding and byes against ESPN. Report unknown bye counts or rules explicitly. |
| My, team and all rosters | Likely via `mTeam` and `mRoster`. Resolve the configured team and preserve ESPN starter, bench and reserve slot membership. Treat MVP rosters as current snapshots. |
| Standings | Likely via `mStandings`. Report ESPN ranks where available, with record and points. Avoid inferring seeding from wins or points alone. |
| Matchups | Likely via matchup/scoreboard views. Resolve scoring week to matchup period, preserve byes and distinguish period totals from weekly scores. Future scores may be absent. |
| Recent transactions | Best effort via the league communication or transaction views. Event types, trade items, windows and access vary. Treat missing feeds differently from a verified empty result. |
| Player search | Feasible over a verified player pool, using ID, normalized name, position and current NFL team. Report coverage when a candidate feed is capped or incomplete. |
| Player statistics | Conditional on returned season/week rows and stat coverage. Label actuals and interpretation of each score. No complete cross-season archive guarantee. |
| Player projections | Conditional by player, scoring week and league scoring compatibility. ESPN cannot be relied on for complete future/playoff projections or custom scoring coverage. Keep unavailable values null. |
| Injury status | Best effort. Surface ESPN's designation and timestamp when supplied. No guaranteed freshness, return date, game-day availability or medical forecast. |
| Player schedule | Likely for published NFL games through the pro team schedule and current team mapping. Distinguish confirmed bye from absent data. Future team changes and schedule revisions can change the outlook. |
| Free agents | Likely for current league availability through player-pool views and filters. Preserve free agent versus on-waivers where available. No historical availability guarantee, claim-success promise or forced completion of a capped list. |

The league source demonstrates player-pool, matchup and recent-activity methods. Its team and player models inform mapping. ESPN's support pages establish configurable scoring and playoff rules, without establishing availability in the web data. [Community league source](https://github.com/cwendt94/espn-api/blob/master/espn_api/football/league.py) [Community player source](https://github.com/cwendt94/espn-api/blob/master/espn_api/football/player.py) [ESPN scoring formats](https://support.espn.com/hc/en-us/articles/360003914032-Scoring-Formats) [ESPN playoff scoring](https://support.espn.com/hc/en-us/articles/360001140611-Playoff-Scoring-Tiebreakers) [ESPN seeding](https://support.espn.com/hc/en-us/articles/4669389557140-Regular-Season-Tiebreakers)

## Verified fields and open questions

- **Playoff byes.** ESPN documents byes in its playoff bracket. The inspected football settings mapping exposes qualifying team count, period mappings and seeding rules. It provides no verified, explicit first-round bye count. Maintain `playoffs.bye_count` as null and report it in `missing_fields`. Compare against the championship bracket in the configured league. A future matchup implementation could report explicit bye outcomes if ESPN supplies bracket and round context. Do not derive a count from league size, qualifying teams, empty opponents or NFL bye weeks. [ESPN playoff schedule](https://support.espn.com/hc/en-us/articles/115003883552-Playoff-Schedule) [Settings mapping](https://github.com/cwendt94/espn-api/blob/master/espn_api/base_settings.py)
- **Lineup eligibility.** The settings mapping reads `rosterSettings.lineupSlotCounts` for capacity. The football player mapping separately reads `eligibleSlots` from player data and `lineupSlotId` for current assignment. Verify player eligibility in roster or player responses before using it, along with the league's active slots, reserve restrictions and locks. Milestone 1 requests settings and team IDs, so it reports capacity and leaves player eligibility unverified. [Football settings mapping](https://github.com/cwendt94/espn-api/blob/master/espn_api/football/settings.py) [Football player mapping](https://github.com/cwendt94/espn-api/blob/master/espn_api/football/player.py)

## Timeouts and retries

Milestone 1 makes one GET with a 3-second connection timeout and an 8-second read inactivity timeout. These are phase limits and provide no hard wall-clock deadline. Transient transport failures, HTTP 429 and upstream 5xx are surfaced as retryable. The smoke test makes no automatic retries.

The approved tool-level policy allows at most two GET attempts per read within the caller's overall deadline. Retry once for a transient connect failure, timeout, HTTP 429, or HTTP 502, 503 or 504. Honor a valid Retry-After delay on 429 or 503. Otherwise wait 250 ms before the second attempt. Return the original sanitized retryable error if the delay and another attempt cannot fit in the remaining budget. Authentication, redirects, other HTTP errors and invalid response schemas stop the read. Milestone 2 enforces a 25-second tool response deadline. A retry starts only when time remains for the delay and an 11-second connection/read allowance. A synchronous HTTP worker can finish after the response deadline. Its response is discarded in that case, and no additional retry starts.

## Failures and tests

Report denied access and redirects separately. Unexpected non-JSON success responses are invalid upstream data. Distinguish missing league/season resources, unsupported views and malformed required fields. A missing optional feed can produce partial evidence. Missing critical rules preclude a lineup result. Never convert a failed fetch to an empty list.

Mock HTTP in unit tests. Cover cookie scope, GET-only requests, redaction, timeouts, auth failures, rate limiting, HTML responses, partial payloads and schema drift. Use minimal scrubbed or synthetic payloads and keep real sessions, account details and captures out of the repo. Live comparison is opt-in after approval. Verify settings, rosters, ranks, week mapping, available projections and waiver status against the UI at roughly the same time.

## Milestone 1 verification

The reader requests `mSettings` and `mTeam` together. Team data is used only to confirm that the configured team belongs to the league. The normalized settings include scoring weights and per-position overrides, active lineup slots, the reported scoring period and playoff round weeks when ESPN supplies a period map. Provider stat and slot IDs remain available for comparison. Player eligibility is deferred. Bye count remains unknown until the configured league supplies verifiable evidence.

1. From the repository root, use Python 3.11 or newer to create a virtual environment and install the package.

   ```sh
   python3 -m venv .venv
   .venv/bin/python -m pip install -e '.[test]'
   .venv/bin/python -m pytest
   ```

2. Create an owner-only configuration file outside the repository using [the example template](../.env.example). Use a trusted local editor and supply your league ID, fantasy team ID, and season. For a private league, use your own ESPN session's `espn_s2` and `SWID` values, preserving the SWID braces. Leave both cookies blank for a public league. Use shell single quotes around values.

3. Run this command in a local shell with tracing disabled. Replace the placeholder with the path to the trusted configuration file you created.

   ```sh
   (
     set +x
     set -a
     . '/absolute/private/path/to/espn-environment' || exit
     set +a
     .venv/bin/python - <<'PYCODE'
   from fantasy_agent.config import ConfigError, EspnConfig
   from fantasy_agent.espn import EspnError, EspnLeagueReader

   try:
       result = EspnLeagueReader(EspnConfig.from_env()).get_settings()
   except (ConfigError, EspnError) as error:
       raise SystemExit(str(error)) from None
   print(result.model_dump_json(indent=2))
   PYCODE
   )
   ```

4. Compare the output against ESPN's League Settings page for the same season. Check team count, the reception scoring rule, FLEX count, qualifying teams, playoff weeks and any reported tiebreakers. Review `missing_fields`. A null bye count means the adapter did not verify it. Refresh the cookies locally if access is denied, and check the league ID, team ID and year when the configured league cannot be found. Share only scrubbed findings.


## Milestone 2 data mapping

- Settings uses `mSettings` and `mTeam`. Live verification confirmed the settings mapping. Upstream freshness and bye count remain unknown when ESPN does not supply verified values.
- My roster uses `mRoster` and `mTeam`. The adapter selects the configured team before validating roster entries and preserves ESPN assignment and eligibility as distinct fields. ESPN uses signed nonzero player IDs, including negative D/ST IDs. [ESPN-derived roster example](https://github.com/k5cents/fflr) Missing entries are null and an explicit empty list denotes an empty roster.
- Standings uses `mStandings` and `mTeam`. Records and points use `record.overall`. Rank reflects positive `rankFinal` or `rankCalculatedFinal` values, while seed reflects `playoffSeed`. The adapter preserves response order and leaves unavailable ranks null.
