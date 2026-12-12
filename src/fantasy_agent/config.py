"""Read and validate ESPN configuration without exposing input values."""

import os
import re
from copy import deepcopy
from typing import Annotated, Any, Mapping, Optional

from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, model_validator

_POSITIVE_ID = Annotated[int, Field(strict=True, gt=0)]
_COOKIE_VALUE = re.compile(r"[\x21\x23-\x2b\x2d-\x3a\x3c-\x5b\x5d-\x7e]+")


class ConfigError(ValueError):
    """Invalid or incomplete ESPN environment settings."""


def _positive_int(env: Mapping[str, str], name: str) -> int:
    value = env.get(name, "")
    if not re.fullmatch(r"[0-9]{1,18}", value) or int(value) == 0:
        raise ConfigError(f"{name} must be a positive integer.")
    return int(value)


class EspnConfig(BaseModel):
    model_config = ConfigDict(frozen=True, hide_input_in_errors=True, extra="forbid")

    league_id: _POSITIVE_ID
    team_id: _POSITIVE_ID
    year: _POSITIVE_ID
    espn_s2: Optional[SecretStr] = Field(default=None, repr=False, exclude=True)
    swid: Optional[SecretStr] = Field(default=None, repr=False, exclude=True)

    @model_validator(mode="after")
    def _check_credentials(self) -> "EspnConfig":
        if self.espn_s2 is not None and self.swid is None:
            raise ValueError("ESPN_SWID is required when ESPN_S2 is set.")
        if self.swid is not None and self.espn_s2 is None:
            raise ValueError("ESPN_S2 is required when ESPN_SWID is set.")
        for name, secret in (("ESPN_S2", self.espn_s2), ("ESPN_SWID", self.swid)):
            if secret is not None and not _COOKIE_VALUE.fullmatch(secret.get_secret_value()):
                raise ValueError(f"{name} contains invalid cookie characters.")
        return self

    @classmethod
    def model_construct(
        cls, _fields_set: Optional[set[str]] = None, **values: Any
    ) -> "EspnConfig":
        # Configuration must stay validated even through Pydantic's trusted-data API.
        config = cls.model_validate(values)
        if _fields_set is not None:
            object.__setattr__(config, "__pydantic_fields_set__", set(_fields_set))
        return config

    def model_copy(
        self, *, update: Optional[Mapping[str, Any]] = None, deep: bool = False
    ) -> "EspnConfig":
        if update is None:
            return super().model_copy(deep=deep)
        values = dict(self)
        if deep:
            values = deepcopy(values)
        return self.model_construct(self.model_fields_set | update.keys(), **{**values, **update})

    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]] = None) -> "EspnConfig":
        values = os.environ if env is None else env
        ids = {
            "league_id": _positive_int(values, "ESPN_LEAGUE_ID"),
            "team_id": _positive_int(values, "ESPN_TEAM_ID"),
            "year": _positive_int(values, "ESPN_YEAR"),
        }
        s2 = values.get("ESPN_S2") or None
        swid = values.get("ESPN_SWID") or None
        try:
            return cls(
                **ids,
                espn_s2=SecretStr(s2) if s2 is not None else None,
                swid=SecretStr(swid) if swid is not None else None,
            )
        except ValidationError as error:
            message = error.errors(include_input=False, include_context=False)[0]["msg"]
        raise ConfigError(message.removeprefix("Value error, "))
