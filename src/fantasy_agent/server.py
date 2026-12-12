"""Local stdio MCP entry point for the three league reads."""

import asyncio
import json
import logging
import sys
from collections.abc import Callable
from typing import Generic, Literal, TypeVar

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp.shared.exceptions import McpError
from pydantic import AwareDatetime, BaseModel, ConfigDict, PositiveInt, ValidationError

from .config import ConfigError, EspnConfig
from .domain import LeagueRead, LeagueSettingsData, RosterEntry, Standing, TeamRef
from .espn import EspnError, EspnLeagueReader
from .service import LeagueService, read_with_retry

DataT = TypeVar("DataT", bound=BaseModel)


class EmptyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Source(BaseModel):
    provider: Literal["ESPN"]
    dataset: str
    retrieved_at: AwareDatetime
    upstream_as_of: AwareDatetime | None


class Issue(BaseModel):
    code: Literal["missing_data"] = "missing_data"
    path: str
    message: str = "ESPN did not provide a verified value."


class Result(BaseModel, Generic[DataT]):
    league_id: PositiveInt
    configured_team_id: PositiveInt
    season: PositiveInt
    status: Literal["ok", "partial", "unavailable"]
    data: DataT | None
    sources: list[Source]
    issues: list[Issue]


class RosterData(BaseModel):
    team: TeamRef
    entries: list[RosterEntry] | None


class MyRosterData(BaseModel):
    roster: RosterData


class StandingsData(BaseModel):
    teams: list[Standing]


def _tool_error(
    configured_team_id: int, code: str, message: str, retryable: bool = False,
    diagnostics: list[dict] | None = None,
) -> types.ServerResult:
    body = json.dumps({
        "configured_team_id": configured_team_id, "code": code, "message": message,
        "retryable": retryable, "diagnostics": diagnostics or [],
    })
    return types.ServerResult(types.CallToolResult(
        isError=True, content=[types.TextContent(type="text", text=body)],
    ))


def build_server(service: LeagueService) -> Server:
    server = Server("fantasy-agent")
    definitions: dict[str, tuple[
        str, str, type[BaseModel], Callable[[], LeagueRead],
    ]] = {
        "get_league_settings": (
            "Use before interpreting lineup limits, scoring or playoffs. Returns the configured ESPN "
            "league's reported rules. Null rules, including bye count, remain unverified.",
            "league_settings", LeagueSettingsData, service.get_league_settings,
        ),
        "get_my_roster": (
            "Use to inspect the configured fantasy team's current roster. Assigned slots identify "
            "starters, bench and reserves. Eligibility is shown only when ESPN reports it, and "
            "an unavailable roster is distinct from an empty one.",
            "roster", MyRosterData, service.get_my_roster,
        ),
        "get_standings": (
            "Use to compare the configured league's team records and points. Ranks and playoff seeds "
            "are separate reported values, may be absent, and do not establish clinching.",
            "standings", StandingsData, service.get_standings,
        ),
    }

    @server.list_tools()
    async def list_tools() -> list[types.Tool]:
        return [
            types.Tool(
                name=name, description=description,
                inputSchema=EmptyInput.model_json_schema(),
                outputSchema=Result[data_type].model_json_schema(mode="serialization"),
                annotations=types.ToolAnnotations(readOnlyHint=True, openWorldHint=True),
            )
            for name, (description, _, data_type, _) in definitions.items()
        ]

    async def call_tool(request: types.CallToolRequest) -> types.ServerResult:
        name = request.params.name
        if name not in definitions:
            raise McpError(types.ErrorData(code=types.INVALID_PARAMS, message="Unknown tool."))
        try:
            EmptyInput.model_validate(request.params.arguments or {})
        except ValidationError:
            return _tool_error(service.configured_team_id, "invalid_input", "This tool takes no arguments.")

        _, dataset, data_type, read = definitions[name]
        try:
            snapshot = await read_with_retry(read)
            values = snapshot.model_dump()
            data = data_type.model_validate(
                {"roster": values} if data_type is MyRosterData else values
            )
            prefix = "data.roster." if data_type is MyRosterData else "data."
            issues = [
                Issue(path="sources.0.upstream_as_of" if field == "upstream_as_of" else prefix + field)
                for field in snapshot.missing_fields
            ]
            envelope = Result[data_type](
                league_id=snapshot.league_id, season=snapshot.season,
                configured_team_id=service.configured_team_id,
                status="partial" if issues else "ok", data=data,
                sources=[Source(
                    provider=snapshot.source, dataset=dataset,
                    retrieved_at=snapshot.retrieved_at, upstream_as_of=snapshot.upstream_as_of,
                )],
                issues=issues,
            )
            return types.ServerResult(types.CallToolResult(
                structuredContent=envelope.model_dump(mode="json"),
                content=[types.TextContent(type="text", text=envelope.model_dump_json())],
            ))
        except EspnError as error:
            return _tool_error(
                service.configured_team_id, error.code, str(error), error.retryable, error.diagnostics,
            )
        except Exception:
            return _tool_error(service.configured_team_id, "internal_error", "The league read could not be completed.")

    # Direct registration keeps unknown tools as protocol errors and avoids SDK
    # validation messages that can echo caller-provided argument names or values.
    server.request_handlers[types.CallToolRequest] = call_tool
    return server


async def serve(service: LeagueService) -> None:
    server = build_server(service)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def main() -> int:
    logging.disable(logging.CRITICAL)
    try:
        config = EspnConfig.from_env()
    except ConfigError as error:
        print(f"Fantasy Agent configuration error: {error}", file=sys.stderr)
        return 1

    try:
        asyncio.run(serve(LeagueService(EspnLeagueReader(config))))
    except KeyboardInterrupt:
        return 0
    except Exception:
        print("Fantasy Agent MCP server stopped unexpectedly.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
