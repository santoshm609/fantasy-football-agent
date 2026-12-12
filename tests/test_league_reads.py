import pytest

from fantasy_agent.config import EspnConfig
from fantasy_agent.espn import EspnError, EspnLeagueReader
from fantasy_agent.service import LeagueService
from test_espn import MockAdapter, payload, response


def league_payload():
    body = payload()
    body["teams"] = [
        {
            "id": 7, "name": "Synthetic Owls", "owners": ["private-owner"],
            "rankCalculatedFinal": 0, "playoffSeed": 2,
            "record": {"overall": {"wins": 4, "losses": 1, "ties": 0, "pointsFor": 555.25}},
            "roster": {"entries": [
                {"playerId": 101, "lineupSlotId": 23, "playerPoolEntry": {"player": {
                    "id": 101, "fullName": "Synthetic Player", "eligibleSlots": [2, 23, 20],
                }}},
                {"playerId": 102, "lineupSlotId": 21},
                {"playerId": 103, "lineupSlotId": 20},
            ]},
        },
        {"id": 8, "location": "Synthetic", "nickname": "Foxes", "rankFinal": 1},
    ]
    return body


def service_for(handler):
    config = EspnConfig(league_id=123, team_id=7, year=2026,
                        espn_s2="synthetic-cookie", swid="{synthetic-swid}")
    return LeagueService(EspnLeagueReader(config, adapter=MockAdapter(handler)))


def test_roster_keeps_assignments_and_only_reported_eligibility():
    def respond(request, **kwargs):
        assert request.method == "GET" and "view=mRoster" in request.url
        return response(200, body=league_payload())

    result = service_for(respond).get_my_roster()
    assert result.team.name == "Synthetic Owls"
    assert [entry.role for entry in result.entries] == ["starter", "reserve", "bench"]
    assert result.entries[0].eligible_slot_ids == [2, 23, 20]
    assert result.entries[1].eligible_slot_ids is None
    assert "entries.1.eligible_slot_ids" in result.missing_fields
    assert "private-owner" not in result.model_dump_json()


def test_standings_preserve_zero_and_do_not_infer_rank():
    def respond(request, **kwargs):
        assert request.method == "GET" and "view=mStandings" in request.url
        return response(200, body=league_payload())

    result = service_for(respond).get_standings()
    owls, foxes = result.teams
    assert (owls.rank, owls.playoff_seed, owls.ties, owls.points_against) == (None, 2, 0, None)
    assert foxes.rank == 1 and foxes.team.name == "Synthetic Foxes"
    assert "teams.0.rank" in result.missing_fields


@pytest.mark.parametrize("entries", [None, []])
def test_roster_distinguishes_missing_from_empty(entries):
    body = league_payload()
    body["teams"][0]["roster"]["entries"] = entries
    result = service_for(lambda *a, **k: response(200, body=body)).get_my_roster()
    assert result.entries == entries
    assert ("entries" in result.missing_fields) == (entries is None)


def test_roster_rejects_wrong_team():
    body = league_payload()
    body["teams"].pop(0)
    with pytest.raises(EspnError, match="ESPN_TEAM_ID"):
        service_for(lambda *a, **k: response(200, body=body)).get_my_roster()


@pytest.mark.parametrize(
    "status, retry_after, attempts, error_code",
    [(503, "0", 2, None), (429, "999", 1, "rate_limited"),
     (403, None, 1, "access_denied"), (503, "0", 2, "upstream_unavailable")],
)
def test_service_bounds_retries(status, retry_after, attempts, error_code):
    import asyncio

    from fantasy_agent.service import read_with_retry

    calls = []

    def respond(request, **kwargs):
        calls.append(request)
        if len(calls) == 2 and error_code is None:
            return response(200, body=league_payload())
        return response(status, headers={"Retry-After": retry_after} if retry_after else {})

    operation = service_for(respond).get_standings
    if error_code is None:
        assert asyncio.run(read_with_retry(operation)).teams
    else:
        with pytest.raises(EspnError) as error:
            asyncio.run(read_with_retry(operation))
        assert error.value.code == error_code
    assert len(calls) == attempts


def test_roster_preserves_signed_defense_id():
    body = league_payload()
    entry = body["teams"][0]["roster"]["entries"][0]
    entry.update(playerId=-16003, lineupSlotId=16)
    entry["playerPoolEntry"]["player"]["id"] = -16003
    result = service_for(lambda *a, **k: response(200, body=body)).get_my_roster()
    assert result.entries[0].player.player_id == -16003


def test_roster_schema_error_reports_only_path_and_type():
    body = league_payload()
    body["teams"][0]["roster"]["entries"][0]["playerPoolEntry"]["player"]["eligibleSlots"] = ["synthetic-private"]
    with pytest.raises(EspnError) as exc:
        service_for(lambda *a, **k: response(200, body=body)).get_my_roster()
    error = exc.value
    assert error.code == "schema_validation"
    assert "roster" in str(error) and "synthetic-private" not in str(error)
    assert error.diagnostics == [{
        "path": ["teams", 0, "roster", "entries", 0, "playerPoolEntry", "player", "eligibleSlots", 0],
        "type": "int_type",
    }]
    assert error.__context__ is None


def test_invalid_mapping_key_is_redacted():
    body = league_payload()
    body["settings"]["rosterSettings"]["lineupSlotCounts"] = {"synthetic-private": 1}
    with pytest.raises(EspnError) as exc:
        service_for(lambda *a, **k: response(200, body=body)).get_league_settings()
    assert exc.value.diagnostics[0]["path"] == [
        "settings", "rosterSettings", "lineupSlotCounts", "*", "[key]",
    ]


def test_other_team_roster_is_outside_the_read():
    body = league_payload()
    body["teams"][1]["roster"] = "malformed"
    result = service_for(lambda *a, **k: response(200, body=body)).get_my_roster()
    assert result.team.team_id == 7


@pytest.mark.parametrize("invalid_id", [0, True, "-16003"])
def test_roster_rejects_invalid_player_id(invalid_id):
    body = league_payload()
    body["teams"][0]["roster"]["entries"][0]["playerId"] = invalid_id
    with pytest.raises(EspnError) as exc:
        service_for(lambda *a, **k: response(200, body=body)).get_my_roster()
    assert exc.value.code == "schema_validation"
    assert exc.value.diagnostics[0]["path"][-1] == "playerId"


def test_roster_rejects_conflicting_player_ids():
    body = league_payload()
    body["teams"][0]["roster"]["entries"][0]["playerId"] = 999
    with pytest.raises(EspnError) as exc:
        service_for(lambda *a, **k: response(200, body=body)).get_my_roster()
    assert exc.value.diagnostics == [{
        "path": ["teams", 0, "roster", "entries", 0, "playerId"],
        "type": "conflicting_player_identity",
    }]
