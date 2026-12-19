import argparse
import os
import re
from collections.abc import Callable
from pathlib import Path

from mcp.server import MCPServer
from mcp.types import CallToolResult, TextContent, ToolAnnotations

from .api import SleeperAPI
from .config import Config, FrontOfficeError, cache_directory
from .office import FrontOffice


def build_server(office: FrontOffice) -> MCPServer:
    mcp = MCPServer(
        "Sleeper Front Office",
        version="0.1.0",
        instructions=(
            "Read-only access to configured Sleeper fantasy football leagues. Use the league's "
            "reported format when interpreting rosters. Sleeper's documented public API does not "
            "provide bye schedules, projections or market trade values. State when data is unavailable."
        ),
    )
    annotations = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=True)

    def run(tool: Callable[..., str], *args) -> CallToolResult:
        try:
            result = tool(*args)
        except FrontOfficeError as exc:
            return CallToolResult(content=[TextContent(type="text", text=str(exc))], is_error=True)
        return CallToolResult(content=[TextContent(type="text", text=result)])

    @mcp.tool(annotations=annotations, structured_output=False)
    def my_teams() -> CallToolResult:
        """See your record, standing, points for, current opponent and starting lineup flags across your leagues."""
        return run(office.my_teams)

    @mcp.tool(annotations=annotations, structured_output=False)
    def get_roster(league: str, team: str | None = None) -> CallToolResult:
        """Show starters by slot, bench, IR, taxi and Sleeper injury flags. Use a league nickname. Omit team for yours, or supply a team name, manager display name or roster number."""
        return run(office.get_roster, league, team)

    @mcp.tool(annotations=annotations, structured_output=False)
    def player_lookup(name: str) -> CallToolResult:
        """Find a player by name and show position, NFL team, age, years of experience, injury status and who rosters them in your leagues."""
        return run(office.player_lookup, name)

    @mcp.tool(annotations=annotations, structured_output=False)
    def where_do_i_own(name: str) -> CallToolResult:
        """Find which of your fantasy teams roster this player and where the player sits on each roster."""
        return run(office.where_do_i_own, name)

    @mcp.tool(annotations=annotations, structured_output=False)
    def refresh(league: str | None = None) -> CallToolResult:
        """Force current Sleeper data to refresh for one nickname or all leagues. The player directory is fetched at most every 24 hours."""
        return run(office.refresh, league)

    return mcp


def http_app(mcp: MCPServer, token: str | None):
    """Wrap the MCP endpoint for hosting: serve it at /<token>/mcp and answer /healthz."""
    from starlette.applications import Starlette
    from starlette.responses import PlainTextResponse
    from starlette.routing import Mount, Route

    prefix = f"/{token}" if token else ""
    # Stateless mode: each request stands alone, so any instance can answer and restarts lose nothing.
    inner = mcp.streamable_http_app(
        streamable_http_path=f"{prefix}/mcp", stateless_http=True, json_response=True, host="0.0.0.0",
    )

    async def healthz(_request):
        return PlainTextResponse("ok")

    # Everything except /healthz goes to the MCP app; a wrong or missing token path is a plain 404.
    return Starlette(
        routes=[Route("/healthz", healthz), Mount("/", app=inner)],
        lifespan=inner.router.lifespan_context,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Sleeper Front Office over MCP (stdio or HTTP).")
    parser.add_argument("--config", type=Path, default=Path("config.toml"), help="Sleeper username and league IDs")
    parser.add_argument("--transport", choices=("stdio", "http"), default="stdio")
    parser.add_argument("--host", default="0.0.0.0", help="HTTP bind address")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")), help="HTTP port")
    parser.add_argument("--no-auth", action="store_true", help="Serve HTTP at /mcp with no secret path (local testing only)")
    args = parser.parse_args()
    try:
        config = Config.load(args.config.expanduser())
    except FrontOfficeError as exc:
        parser.exit(2, f"{exc}\n")
    token = os.environ.get("SLEEPER_FRONT_OFFICE_TOKEN", "").strip() or None
    if args.transport == "http":
        if token is None and not args.no_auth:
            parser.exit(2, "Set SLEEPER_FRONT_OFFICE_TOKEN to a long random secret, or pass --no-auth for local testing.\n")
        if token is not None and not re.fullmatch(r"[A-Za-z0-9_-]{24,}", token):
            parser.exit(2, "SLEEPER_FRONT_OFFICE_TOKEN must be at least 24 letters, digits, '-' or '_'.\n")
    api = SleeperAPI(cache_directory())
    try:
        server = build_server(FrontOffice(config, api))
        if args.transport == "http":
            import uvicorn

            uvicorn.run(http_app(server, token), host=args.host, port=args.port, log_level="warning")
        else:
            server.run(transport="stdio")
    finally:
        api.close()


if __name__ == "__main__":
    main()
