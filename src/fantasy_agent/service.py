"""League queries available to the local MCP server."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

from .domain import LeagueRead, LeagueSettings, Roster, Standings
from .espn import EspnError, EspnLeagueReader

ReadT = TypeVar("ReadT", bound=LeagueRead)


@dataclass(frozen=True)
class LeagueService:
    reader: EspnLeagueReader

    @property
    def configured_team_id(self) -> int:
        return self.reader.configured_team_id

    def get_league_settings(self) -> LeagueSettings:
        return self.reader.get_settings()

    def get_my_roster(self) -> Roster:
        return self.reader.get_my_roster()

    def get_standings(self) -> Standings:
        return self.reader.get_standings()


async def read_with_retry(operation: Callable[[], ReadT]) -> ReadT:
    """Run a tool read within its response budget, with at most one retry."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + 25
    try:
        async with asyncio.timeout_at(deadline):
            try:
                return await asyncio.to_thread(operation)
            except EspnError as error:
                delay = error.retry_delay if error.retry_delay is not None else 0.25
                if not error.retryable or deadline - loop.time() < delay + 11:
                    raise
                await asyncio.sleep(delay)
            return await asyncio.to_thread(operation)
    except TimeoutError:
        pass
    raise EspnError("timeout", "The ESPN tool read timed out.", retryable=True)
