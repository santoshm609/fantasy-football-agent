"""Fetch and normalize ESPN NFL league settings using read-only HTTPS."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Annotated, Optional, TypeVar

import requests
from pydantic import BaseModel, Field, FiniteFloat, NonNegativeInt, PositiveInt, ValidationError
from requests.adapters import BaseAdapter

from .config import EspnConfig
from .domain import (
    LeagueSettings, LineupSlot, PlayerId, PlayerRef, PlayoffSettings, Roster, RosterEntry,
    ScoringRule, SlotRole, Standing, Standings, TeamRef,
)

_ORIGIN = "https://lm-api-reads.fantasy.espn.com"
_POSITIVE = Annotated[int, Field(strict=True, gt=0)]
_NONNEGATIVE = Annotated[int, Field(strict=True, ge=0)]
_POINTS = Annotated[FiniteFloat, Field(strict=True)]

_SLOT_NAMES = {
    0: "QB", 1: "TQB", 2: "RB", 3: "RB/WR", 4: "WR", 5: "WR/TE", 6: "TE",
    7: "OP", 8: "DT", 9: "DE", 10: "LB", 11: "DL", 12: "CB", 13: "S",
    14: "DB", 15: "DP", 16: "D/ST", 17: "K", 18: "P", 19: "HC", 20: "BE",
    21: "IR", 23: "FLEX", 24: "ER", 25: "Rookie",
}


class EspnError(RuntimeError):
    def __init__(
        self, code: str, message: str, *, retryable: bool = False,
        retry_delay: Optional[float] = None, diagnostics: Optional[list[dict]] = None,
    ):
        super().__init__(message)
        self.code = code
        self.retryable = retryable
        self.retry_delay = retry_delay
        self.diagnostics = diagnostics or []


class _Team(BaseModel):
    id: _POSITIVE


class _Player(BaseModel):
    id: PlayerId
    name: Optional[str] = Field(default=None, alias="fullName")
    eligible_slots: Optional[list[_NONNEGATIVE]] = Field(default=None, alias="eligibleSlots")


class _PlayerPoolEntry(BaseModel):
    player: Optional[_Player] = None


class _RosterEntry(BaseModel):
    player_id: Optional[PlayerId] = Field(default=None, alias="playerId")
    slot_id: Optional[_NONNEGATIVE] = Field(default=None, alias="lineupSlotId")
    pool: Optional[_PlayerPoolEntry] = Field(default=None, alias="playerPoolEntry")


class _TeamRoster(BaseModel):
    entries: Optional[list[_RosterEntry]] = None


class _Overall(BaseModel):
    wins: Optional[_NONNEGATIVE] = None
    losses: Optional[_NONNEGATIVE] = None
    ties: Optional[_NONNEGATIVE] = None
    points_for: Optional[_POINTS] = Field(default=None, alias="pointsFor")
    points_against: Optional[_POINTS] = Field(default=None, alias="pointsAgainst")


class _Record(BaseModel):
    overall: Optional[_Overall] = None


class _LeagueTeam(_Team):
    name: Optional[str] = None
    location: Optional[str] = None
    nickname: Optional[str] = None


class _RosterTeam(_LeagueTeam):
    roster: object = None


class _StandingTeam(_LeagueTeam):
    record: Optional[_Record] = None
    rank: Optional[_NONNEGATIVE] = Field(default=None, alias="rankFinal")
    calculated_rank: Optional[_NONNEGATIVE] = Field(default=None, alias="rankCalculatedFinal")
    seed: Optional[_NONNEGATIVE] = Field(default=None, alias="playoffSeed")


class _ScoringItem(BaseModel):
    stat_id: _NONNEGATIVE = Field(alias="statId")
    points: Optional[_POINTS] = None
    position_overrides: Optional[dict[NonNegativeInt, _POINTS]] = Field(
        default=None, alias="pointsOverrides"
    )


class _Scoring(BaseModel):
    kind: Optional[str] = Field(default=None, alias="scoringType")
    items: Optional[list[_ScoringItem]] = Field(default=None, alias="scoringItems")
    playoff_tiebreaker: Optional[str] = Field(default=None, alias="playoffMatchupTieRule")


class _Roster(BaseModel):
    counts: Optional[dict[NonNegativeInt, _NONNEGATIVE]] = Field(
        default=None, alias="lineupSlotCounts"
    )


class _Schedule(BaseModel):
    qualifying_teams: Optional[_NONNEGATIVE] = Field(default=None, alias="playoffTeamCount")
    regular_periods: Optional[_NONNEGATIVE] = Field(default=None, alias="matchupPeriodCount")
    periods: Optional[dict[PositiveInt, list[_POSITIVE]]] = Field(
        default=None, alias="matchupPeriods"
    )
    seeding_rule: Optional[str] = Field(default=None, alias="playoffSeedingRule")


class _Settings(BaseModel):
    name: Optional[str] = None
    size: Optional[_POSITIVE] = None
    scoring: _Scoring = Field(default_factory=_Scoring, alias="scoringSettings")
    roster: _Roster = Field(default_factory=_Roster, alias="rosterSettings")
    schedule: _Schedule = Field(default_factory=_Schedule, alias="scheduleSettings")


class _LeagueIdentity(BaseModel):
    id: _POSITIVE
    season: _POSITIVE = Field(alias="seasonId")


class _League(_LeagueIdentity):
    week: Optional[_NONNEGATIVE] = Field(default=None, alias="scoringPeriodId")
    settings: _Settings
    teams: list[_Team]


class _RosterLeague(_LeagueIdentity):
    teams: list[_RosterTeam]


class _StandingsLeague(_LeagueIdentity):
    teams: list[_StandingTeam]


def _slot_role(slot_id: Optional[int]) -> Optional[SlotRole]:
    if slot_id is None:
        return None
    if 0 <= slot_id < 20 or slot_id == 23:
        return "starter"
    elif slot_id == 20:
        return "bench"
    elif slot_id in (21, 24):
        return "reserve"
    return None


def _slot(slot_id: int, count: int) -> LineupSlot:
    return LineupSlot(slot_id=slot_id, count=count, name=_SLOT_NAMES.get(slot_id), role=_slot_role(slot_id))


def _team_ref(team: _LeagueTeam) -> TeamRef:
    name = team.name or " ".join(part for part in (team.location, team.nickname) if part)
    return TeamRef(team_id=team.id, name=name or None)


def _roster_entry(entry: _RosterEntry, path: tuple) -> RosterEntry:
    player = entry.pool.player if entry.pool else None
    player_id = entry.player_id or (player.id if player else None)
    if player_id is None or (player is not None and player_id != player.id):
        raise EspnError(
            "schema_validation", "ESPN returned an invalid player identity for roster.",
            diagnostics=[{"path": [*path, "playerId"], "type": (
                "missing_player_identity" if player_id is None else "conflicting_player_identity"
            )}],
        )
    return RosterEntry(
        player=PlayerRef(player_id=player_id, name=player.name if player else None),
        slot_id=entry.slot_id,
        slot_name=_SLOT_NAMES.get(entry.slot_id) if entry.slot_id is not None else None,
        role=_slot_role(entry.slot_id),
        eligible_slot_ids=player.eligible_slots if player else None,
    )


def _missing(model: BaseModel, prefix: str) -> list[str]:
    return [f"{prefix}.{field}" for field, value in model.model_dump().items() if value is None]


def _retry_after(value: Optional[str], now: datetime) -> Optional[float]:
    if not value:
        return None
    if value.isascii() and value.isdecimal():
        return float(value)
    try:
        deadline = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if deadline.tzinfo is None:
        return None
    return max(0.0, (deadline - now).total_seconds())


def _normalize(league: _League, retrieved_at: datetime) -> LeagueSettings:
    settings = league.settings
    scoring, roster, schedule = settings.scoring, settings.roster, settings.schedule
    rounds = None
    if schedule.periods is not None and schedule.regular_periods is not None:
        rounds = {period: weeks for period, weeks in sorted(schedule.periods.items())
                  if period > schedule.regular_periods}

    result = LeagueSettings(
        retrieved_at=retrieved_at,
        league_id=league.id,
        season=league.season,
        name=settings.name,
        team_count=settings.size,
        scoring_type=scoring.kind,
        scoring_rules=None if scoring.items is None else [
            ScoringRule(stat_id=item.stat_id, points=item.points,
                        position_overrides=item.position_overrides)
            for item in scoring.items
        ],
        slots=None if roster.counts is None else [
            _slot(slot_id, count) for slot_id, count in sorted(roster.counts.items()) if count
        ],
        current_week=league.week or None,
        playoffs=PlayoffSettings(
            qualifying_teams=schedule.qualifying_teams,
            regular_season_periods=schedule.regular_periods,
            round_weeks=rounds,
            seeding_rule=schedule.seeding_rule,
            matchup_tiebreaker=scoring.playoff_tiebreaker,
        ),
        missing_fields=[],
    )
    result.missing_fields.extend(
        field for field in ("name", "team_count", "scoring_type", "scoring_rules",
                            "slots", "current_week", "upstream_as_of")
        if getattr(result, field) is None
    )
    result.missing_fields.extend(
        f"playoffs.{field}" for field, value in result.playoffs.model_dump().items()
        if value is None
    )
    for slot in result.slots or []:
        if slot.role is None:
            result.missing_fields.append(f"slots.{slot.slot_id}.role")
    for index, rule in enumerate(result.scoring_rules or []):
        if rule.points is None:
            result.missing_fields.append(f"scoring_rules.{index}.points")
    return result


_HTTP_ERRORS = {
    401: ("access_denied", "ESPN denied access. Check your league access and local cookies.", False),
    403: ("access_denied", "ESPN denied access. Check your league access and local cookies.", False),
    404: ("league_not_found", "ESPN did not find that league and season.", False),
    429: ("rate_limited", "ESPN rate-limited the request. Wait before trying again.", True),
}


_LeagueT = TypeVar("_LeagueT", bound=_LeagueIdentity)
_TeamT = TypeVar("_TeamT", bound=_Team)


_SchemaT = TypeVar("_SchemaT", bound=BaseModel)
# These schema fields contain response-controlled dictionary keys.
_DYNAMIC_MAPS = {"lineupSlotCounts", "pointsOverrides", "matchupPeriods"}


def _validate(
    schema: type[_SchemaT], value: object, dataset: str, prefix: tuple = (),
) -> _SchemaT:
    try:
        return schema.model_validate(value)
    except ValidationError as error:
        diagnostics = []
        for issue in error.errors(include_input=False, include_context=False, include_url=False)[:20]:
            location = issue["loc"]
            path = [
                "*" if index and location[index - 1] in _DYNAMIC_MAPS else part
                for index, part in enumerate(location)
            ]
            diagnostics.append({"path": [*prefix, *path], "type": issue["type"]})
    raise EspnError(
        "schema_validation", f"ESPN returned an unexpected schema for {dataset}.",
        diagnostics=diagnostics,
    )


class EspnLeagueReader:
    def __init__(self, config: EspnConfig, *, adapter: Optional[BaseAdapter] = None):
        self._config = config
        self._adapter = adapter

    @property
    def configured_team_id(self) -> int:
        return self._config.team_id

    def get_settings(self) -> LeagueSettings:
        league, retrieved_at = self._read(_League, "league settings", "mSettings", "mTeam")
        self._configured_team(league.teams)
        return _normalize(league, retrieved_at)

    def get_my_roster(self) -> Roster:
        league, retrieved_at = self._read(_RosterLeague, "roster", "mRoster", "mTeam")
        team = self._configured_team(league.teams)
        team_ref = _team_ref(team)
        gaps = ["upstream_as_of", *_missing(team_ref, "team")]
        entries = None
        path = ("teams", league.teams.index(team), "roster")
        roster = None if team.roster is None else _validate(_TeamRoster, team.roster, "roster", path)
        if roster is None or roster.entries is None:
            gaps.append("entries")
        else:
            entries = [
                _roster_entry(entry, (*path, "entries", index))
                for index, entry in enumerate(roster.entries)
            ]
            for index, entry in enumerate(entries):
                prefix = f"entries.{index}"
                gaps.extend(_missing(entry, prefix))
                gaps.extend(_missing(entry.player, f"{prefix}.player"))
        return Roster(
            league_id=league.id, season=league.season, retrieved_at=retrieved_at,
            team=team_ref, entries=entries, missing_fields=gaps,
        )

    def get_standings(self) -> Standings:
        league, retrieved_at = self._read(_StandingsLeague, "standings", "mStandings", "mTeam")
        self._configured_team(league.teams)
        teams = []
        gaps = ["upstream_as_of"]
        for index, team in enumerate(league.teams):
            overall = team.record.overall if team.record else None
            standing = Standing(
                team=_team_ref(team), rank=team.rank or team.calculated_rank or None,
                playoff_seed=team.seed or None, **overall.model_dump() if overall else {},
            )
            teams.append(standing)
            gaps.extend(_missing(standing, f"teams.{index}"))
            gaps.extend(_missing(standing.team, f"teams.{index}.team"))
        return Standings(
            league_id=league.id, season=league.season, retrieved_at=retrieved_at,
            teams=teams, missing_fields=gaps,
        )

    def _configured_team(self, teams: list[_TeamT]) -> _TeamT:
        for team in teams:
            if team.id == self._config.team_id:
                return team
        raise EspnError("team_not_found", "ESPN_TEAM_ID does not belong to the configured league.")

    def _read(
        self, schema: type[_LeagueT], dataset: str, *views: str
    ) -> tuple[_LeagueT, datetime]:
        config = self._config
        url = f"{_ORIGIN}/apis/v3/games/ffl/seasons/{config.year}/segments/0/leagues/{config.league_id}"
        cookies = {}
        if config.espn_s2 is not None and config.swid is not None:
            cookies = {
                "espn_s2": config.espn_s2.get_secret_value(),
                "SWID": config.swid.get_secret_value(),
            }

        transport_error = None
        try:
            with requests.Session() as session:
                session.trust_env = False
                if self._adapter is not None:
                    session.mount("https://", self._adapter)
                    session.mount("http://", self._adapter)
                response = session.get(
                    url, params={"view": views}, cookies=cookies,
                    timeout=(3.0, 8.0), allow_redirects=False,
                )
        except requests.exceptions.Timeout:
            transport_error = EspnError("timeout", "The ESPN request timed out.", retryable=True)
        except requests.exceptions.ConnectionError:
            transport_error = EspnError("network_error", "Could not connect to ESPN.", retryable=True)
        except requests.exceptions.RequestException:
            transport_error = EspnError("request_failed", "The ESPN request failed.")
        if transport_error is not None:
            raise transport_error

        retrieved_at = datetime.now(timezone.utc)
        status = response.status_code
        if status in _HTTP_ERRORS:
            code, message, retryable = _HTTP_ERRORS[status]
            raise EspnError(
                code, message, retryable=retryable,
                retry_delay=_retry_after(response.headers.get("Retry-After"), retrieved_at) if status == 429 else None,
            )
        if 300 <= status < 400:
            raise EspnError("unexpected_redirect", "ESPN redirected the request. Check local access.")
        if status >= 500:
            raise EspnError(
                "upstream_unavailable", "ESPN is temporarily unavailable.",
                retryable=status in (502, 503, 504),
                retry_delay=_retry_after(response.headers.get("Retry-After"), retrieved_at) if status == 503 else None,
            )
        if status != 200:
            raise EspnError("request_failed", "ESPN rejected the request.")

        try:
            body = response.json()
        except ValueError:
            decoded = False
        else:
            decoded = True
        if not decoded:
            raise EspnError("invalid_json", f"ESPN returned invalid JSON for {dataset}.")

        identity = _validate(_LeagueIdentity, body, dataset)
        if identity.id != config.league_id:
            raise EspnError(
                "league_identity_mismatch", f"ESPN returned a different league for {dataset}.",
            )
        if identity.season != config.year:
            raise EspnError(
                "season_mismatch", f"ESPN returned a different season for {dataset}.",
            )
        return _validate(schema, body, dataset), retrieved_at
