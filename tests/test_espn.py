import json
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import requests
from requests.adapters import BaseAdapter
import pytest

from fantasy_agent.config import EspnConfig
from fantasy_agent.espn import EspnError, EspnLeagueReader


def payload():
    return {
        "id": 123,
        "seasonId": 2026,
        "scoringPeriodId": 12,
        "teams": [{"id": 7}],
        "settings": {
            "name": "Fixture league",
            "size": 10,
            "scoringSettings": {
                "scoringType": "H2H_POINTS",
                "scoringItems": [
                    {"statId": 41, "points": 1.0, "pointsOverrides": {"16": 0}},
                    {"statId": 20, "points": -2},
                ],
            },
            "rosterSettings": {"lineupSlotCounts": {"23": 1, "0": 1, "20": 6, "21": 1, "2": 0}},
            "scheduleSettings": {
                "playoffTeamCount": 6,
                "playoffSeedingRule": "TOTAL_POINTS_SCORED",
                "matchupPeriodCount": 14,
                "matchupPeriods": {"14": [14], "15": [15, 16], "16": [17, 18]},
            },
        },
    }


def response(status, *, body=None, text="", headers=None):
    result = requests.Response()
    result.status_code = status
    result.headers.update(headers or {})
    result._content = (json.dumps(body) if body is not None else text).encode()
    return result


class MockAdapter(BaseAdapter):
    def __init__(self, handler):
        self.handler = handler

    def send(self, request, **kwargs):
        result = self.handler(request, **kwargs)
        result.request = request
        result.url = request.url
        result.raw = FakeRaw()
        return result

    def close(self):
        pass


class FakeRaw:
    def close(self):
        pass


def read(handler, *, private=False):
    env = {"ESPN_LEAGUE_ID": "123", "ESPN_TEAM_ID": "7", "ESPN_YEAR": "2026"}
    if private:
        env.update(ESPN_S2="mock-s2", ESPN_SWID="{mock-swid}")
    return EspnLeagueReader(EspnConfig.from_env(env), adapter=MockAdapter(handler)).get_settings()


@pytest.mark.parametrize("private", [False, True])
def test_normalizes_settings_in_one_get(private):
    calls = []

    def respond(request, **kwargs):
        calls.append(request)
        assert request.method == "GET"
        url = urlsplit(request.url)
        assert url.scheme == "https"
        assert url.hostname == "lm-api-reads.fantasy.espn.com"
        assert url.path.endswith("/seasons/2026/segments/0/leagues/123")
        assert parse_qs(url.query)["view"] == ["mSettings", "mTeam"]
        assert kwargs["timeout"][1] > 0
        if private:
            assert set(request.headers["cookie"].split("; ")) == {"espn_s2=mock-s2", "SWID={mock-swid}"}
        else:
            assert "cookie" not in request.headers
        return response(200, body=payload())

    result = read(respond, private=private)
    assert len(calls) == 1
    assert (result.name, result.team_count, result.current_week) == ("Fixture league", 10, 12)
    assert result.scoring_rules[0].position_overrides == {16: 0}
    assert result.scoring_rules[1].points == -2
    assert [(slot.name, slot.count, slot.role) for slot in result.slots] == [
        ("QB", 1, "starter"), ("BE", 6, "bench"), ("IR", 1, "reserve"),
        ("FLEX", 1, "starter"),
    ]
    assert result.playoffs.round_weeks == {15: [15, 16], 16: [17, 18]}
    assert result.playoffs.bye_count is None
    assert "playoffs.bye_count" in result.missing_fields
    assert result.retrieved_at.utcoffset() == timedelta(0)
    assert "mock-s2" not in result.model_dump_json()


def test_missing_settings_fields_are_explicit():
    body = payload()
    body["settings"] = {"rosterSettings": {"lineupSlotCounts": {"99": 1}}}
    body.pop("scoringPeriodId")
    result = read(lambda _, **kwargs: response(200, body=body))
    assert result.scoring_rules is None and result.current_week is None
    assert result.slots[0].slot_id == 99 and result.slots[0].role is None
    assert {"scoring_rules", "slots.99.role", "current_week"} <= set(result.missing_fields)


@pytest.mark.parametrize(
    "update, code",
    [
        ({"teams": [{"id": 4}]}, "team_not_found"),
        ({"settings": []}, "schema_validation"),
        ({"seasonId": 2025}, "season_mismatch"),
        ({"id": 999}, "league_identity_mismatch"),
        ({"teams": [{"id": True}]}, "schema_validation"),
    ],
)
def test_rejects_invalid_payload(update, code):
    with pytest.raises(EspnError) as error:
        read(lambda _, **kwargs: response(200, body={**payload(), **update}))
    assert error.value.code == code


@pytest.mark.parametrize(
    "status, code, retryable",
    [(302, "unexpected_redirect", False), (401, "access_denied", False),
     (403, "access_denied", False), (404, "league_not_found", False),
     (429, "rate_limited", True), (503, "upstream_unavailable", True)],
)
def test_http_errors_discard_upstream_details(status, code, retryable):
    calls = []

    def respond(request, **kwargs):
        calls.append(request)
        return response(status, headers={"Location": "https://example.invalid"}, text="mock-s2")

    with pytest.raises(EspnError) as error:
        read(respond, private=True)
    assert (error.value.code, error.value.retryable) == (code, retryable)
    assert len(calls) == 1 and "mock-s2" not in str(error.value)


@pytest.mark.parametrize("body", ["<html>mock-s2</html>", "not json"])
def test_non_json_is_safe(body):
    with pytest.raises(EspnError) as error:
        read(lambda _, **kwargs: response(200, text=body), private=True)
    assert error.value.code == "invalid_json"
    assert error.value.__context__ is None


def test_timeout_is_safe():
    def respond(request, **kwargs):
        raise requests.exceptions.ReadTimeout("mock-s2", request=request)

    with pytest.raises(EspnError) as error:
        read(respond, private=True)
    assert (error.value.code, error.value.retryable) == ("timeout", True)
    assert error.value.__context__ is None


def test_rejects_non_numeric_scoring_weight():
    body = payload()
    body["settings"]["scoringSettings"]["scoringItems"][0]["points"] = "mock-s2"
    with pytest.raises(EspnError) as error:
        read(lambda _, **kwargs: response(200, body=body), private=True)
    assert error.value.code == "schema_validation"
    assert "mock-s2" not in str(error.value)
    assert error.value.__context__ is None


def test_network_failure_is_retryable():
    def respond(request, **kwargs):
        raise requests.exceptions.ConnectionError("mock-s2", request=request)

    with pytest.raises(EspnError) as error:
        read(respond, private=True)
    assert (error.value.code, error.value.retryable) == ("network_error", True)
    assert "mock-s2" not in str(error.value)
