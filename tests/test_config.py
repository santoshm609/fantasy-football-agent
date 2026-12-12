import pytest
from pydantic import ValidationError

from fantasy_agent.config import ConfigError, EspnConfig

PUBLIC = {"ESPN_LEAGUE_ID": "123", "ESPN_TEAM_ID": "7", "ESPN_YEAR": "2026"}


def test_public_configuration():
    config = EspnConfig.from_env(PUBLIC)
    assert (config.league_id, config.team_id, config.year) == (123, 7, 2026)
    assert config.espn_s2 is None and config.swid is None


def test_credentials_are_hidden():
    config = EspnConfig.from_env(
        {**PUBLIC, "ESPN_S2": "synthetic-session", "ESPN_SWID": "{synthetic-id}"}
    )
    assert "synthetic" not in repr(config)
    assert "synthetic" not in config.model_dump_json()


@pytest.mark.parametrize(
    "values, field",
    [
        ({"ESPN_YEAR": ""}, "ESPN_YEAR"),
        ({"ESPN_LEAGUE_ID": "0"}, "ESPN_LEAGUE_ID"),
        ({"ESPN_TEAM_ID": "synthetic-secret"}, "ESPN_TEAM_ID"),
        ({"ESPN_S2": "synthetic-secret"}, "ESPN_SWID"),
        ({"ESPN_SWID": "synthetic-secret"}, "ESPN_S2"),
        ({"ESPN_S2": "synthetic-secret; x=y", "ESPN_SWID": "{}"}, "ESPN_S2"),
    ],
)
def test_invalid_configuration_errors_are_safe(values, field):
    with pytest.raises(ConfigError, match=field) as error:
        EspnConfig.from_env({**PUBLIC, **values})
    assert "synthetic-secret" not in str(error.value)
    assert error.value.__context__ is None


def test_reads_process_environment(monkeypatch):
    for name, value in PUBLIC.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("ESPN_S2", "")
    monkeypatch.setenv("ESPN_SWID", "")
    assert EspnConfig.from_env() == EspnConfig.from_env(PUBLIC)


@pytest.mark.parametrize("factory", [
    lambda values: EspnConfig(**values),
    EspnConfig.model_validate,
    lambda values: EspnConfig.model_construct(**values),
    lambda values: EspnConfig.from_env(PUBLIC).model_copy(update=values),
])
@pytest.mark.parametrize("overrides", [
    {"espn_s2": "synthetic-secret"},
    {"swid": "{synthetic-secret}"},
    {"espn_s2": "synthetic-secret; x=y", "swid": "{}"},
    {"team_id": True},
    {"year": 0},
])
def test_construction_paths_enforce_invariants(factory, overrides):
    with pytest.raises(ValidationError) as error:
        factory({**dict(league_id=123, team_id=7, year=2026), **overrides})
    assert "synthetic-secret" not in str(error.value)
