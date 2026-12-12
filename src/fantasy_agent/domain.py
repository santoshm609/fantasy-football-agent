"""Normalized data returned by the league settings reader."""

from typing import Annotated, Literal, Optional

from pydantic import AfterValidator, AwareDatetime, BaseModel, Field, FiniteFloat, NonNegativeInt, PositiveInt


class ScoringRule(BaseModel):
    stat_id: NonNegativeInt
    points: Optional[FiniteFloat] = None
    position_overrides: Optional[dict[NonNegativeInt, FiniteFloat]] = None


SlotRole = Literal["starter", "bench", "reserve"]


class LineupSlot(BaseModel):
    slot_id: NonNegativeInt
    name: Optional[str]
    count: PositiveInt
    role: Optional[SlotRole]


class PlayoffSettings(BaseModel):
    qualifying_teams: Optional[NonNegativeInt] = None
    regular_season_periods: Optional[NonNegativeInt] = None
    round_weeks: Optional[dict[PositiveInt, list[PositiveInt]]] = None
    bye_count: Optional[NonNegativeInt] = None
    seeding_rule: Optional[str] = None
    matchup_tiebreaker: Optional[str] = None


class LeagueRead(BaseModel):
    """Provenance and gaps for a normalized league read."""

    source: Literal["ESPN"] = "ESPN"
    retrieved_at: AwareDatetime
    upstream_as_of: Optional[AwareDatetime] = None
    league_id: PositiveInt
    season: PositiveInt
    missing_fields: list[str]


class LeagueSettingsData(BaseModel):
    name: Optional[str]
    team_count: Optional[PositiveInt]
    scoring_type: Optional[str]
    scoring_rules: Optional[list[ScoringRule]]
    slots: Optional[list[LineupSlot]]
    current_week: Optional[PositiveInt]
    playoffs: PlayoffSettings


class LeagueSettings(LeagueRead, LeagueSettingsData):
    """League rules with the metadata for their retrieval."""


class TeamRef(BaseModel):
    team_id: PositiveInt
    name: Optional[str] = None


def _nonzero_player_id(value: int) -> int:
    if value == 0:
        raise ValueError("A player ID must be nonzero.")
    return value


PlayerId = Annotated[
    int, Field(strict=True, json_schema_extra={"not": {"const": 0}}),
    AfterValidator(_nonzero_player_id),
]


class PlayerRef(BaseModel):
    player_id: PlayerId
    name: Optional[str] = None


class RosterEntry(BaseModel):
    player: PlayerRef
    slot_id: Optional[NonNegativeInt] = None
    slot_name: Optional[str] = None
    role: Optional[SlotRole] = None
    eligible_slot_ids: Optional[list[NonNegativeInt]] = None


class Roster(LeagueRead):
    team: TeamRef
    entries: Optional[list[RosterEntry]]


class Standing(BaseModel):
    team: TeamRef
    rank: Optional[PositiveInt] = None
    playoff_seed: Optional[PositiveInt] = None
    wins: Optional[NonNegativeInt] = None
    losses: Optional[NonNegativeInt] = None
    ties: Optional[NonNegativeInt] = None
    points_for: Optional[FiniteFloat] = None
    points_against: Optional[FiniteFloat] = None


class Standings(LeagueRead):
    teams: list[Standing]
