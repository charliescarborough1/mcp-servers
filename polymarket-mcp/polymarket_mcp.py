#!/usr/bin/env python3
"""
Polymarket MCP server — READ-ONLY market data.

Exposes Polymarket's public Gamma API (market/event discovery) and CLOB API
(orderbook, pricing, spreads, history) as MCP tools.

Deliberately does NOT expose order placement, cancellation, wallet balance
writes, or any authenticated trading endpoint. This server cannot execute
trades, deposit/withdraw funds, or sign anything — it only reads public data.

Run with: polymarket-mcp (installed) or python3 polymarket_mcp.py
Configure in Claude Desktop / Claude Code as a stdio MCP server.
"""

import json
from typing import Any, Optional

import httpx
try:
    # mcp >= 2.0: FastMCP was renamed to MCPServer
    from mcp.server.mcpserver import MCPServer as _MCPServerClass
except ImportError:
    # mcp < 2.0
    from mcp.server.fastmcp import FastMCP as _MCPServerClass

GAMMA_BASE = "https://gamma-api.polymarket.com"
CLOB_BASE = "https://clob.polymarket.com"
DATA_BASE = "https://data-api.polymarket.com"

mcp = _MCPServerClass("polymarket")

_client = httpx.Client(timeout=20.0, headers={"User-Agent": "polymarket-mcp-readonly/1.0"})


def _get(base: str, path: str, params: Optional[dict] = None) -> Any:
    resp = _client.get(f"{base}{path}", params={k: v for k, v in (params or {}).items() if v is not None})
    resp.raise_for_status()
    return resp.json()


def _parse_market(m: dict) -> dict:
    """Gamma API double-encodes outcomes/outcomePrices/clobTokenIds as JSON strings."""
    for field in ("outcomes", "outcomePrices", "clobTokenIds"):
        if field in m and isinstance(m[field], str):
            try:
                m[field] = json.loads(m[field])
            except (json.JSONDecodeError, TypeError):
                pass
    return m


# ---------------------------------------------------------------------------
# Discovery (Gamma API)
# ---------------------------------------------------------------------------

@mcp.tool()
def search_markets(query: str) -> dict:
    """Search Polymarket events/markets by keyword (e.g. team names, topics).

    Returns matching events, each with a nested `markets` array containing
    question text, outcomes, outcome prices, and CLOB token IDs (needed for
    orderbook/price lookups).
    """
    data = _get(GAMMA_BASE, "/public-search", {"q": query})
    for event in data.get("events", []):
        for m in event.get("markets", []):
            _parse_market(m)
    return data


@mcp.tool()
def list_events(
    limit: int = 20,
    active: Optional[bool] = True,
    closed: Optional[bool] = False,
    order: str = "volume",
    ascending: bool = False,
    tag: Optional[str] = None,
) -> list:
    """List Polymarket events with optional filters.

    order: 'volume', 'createdAt', or 'updatedAt'. tag: filter by tag slug
    (e.g. 'sports', 'nba', 'politics').
    """
    data = _get(GAMMA_BASE, "/events", {
        "limit": limit, "active": active, "closed": closed,
        "order": order, "ascending": ascending, "tag": tag,
    })
    for event in data if isinstance(data, list) else []:
        for m in event.get("markets", []):
            _parse_market(m)
    return data


@mcp.tool()
def list_markets(
    limit: int = 20,
    active: Optional[bool] = True,
    closed: Optional[bool] = False,
    order: str = "volume",
    ascending: bool = False,
    slug: Optional[str] = None,
) -> list:
    """List individual Polymarket markets with optional filters.

    Pass `slug` to fetch one specific market by its URL slug.
    """
    data = _get(GAMMA_BASE, "/markets", {
        "limit": limit, "active": active, "closed": closed,
        "order": order, "ascending": ascending, "slug": slug,
    })
    if isinstance(data, list):
        return [_parse_market(m) for m in data]
    return data


@mcp.tool()
def list_tags() -> list:
    """List all Polymarket category tags (e.g. sports, nba, nfl, politics)."""
    return _get(GAMMA_BASE, "/tags")


# ---------------------------------------------------------------------------
# Pricing / orderbook (CLOB API — public endpoints only)
# ---------------------------------------------------------------------------

@mcp.tool()
def get_orderbook(token_id: str) -> dict:
    """Get the live order book (bids/asks) for a CLOB token ID.

    token_id comes from a market's `clobTokenIds` field (see search_markets
    or list_markets) — one ID per outcome (e.g. Yes/No).
    """
    return _get(CLOB_BASE, "/book", {"token_id": token_id})


@mcp.tool()
def get_price(token_id: str, side: str = "buy") -> dict:
    """Get the current best price for a token. side: 'buy' or 'sell'."""
    return _get(CLOB_BASE, "/price", {"token_id": token_id, "side": side})


@mcp.tool()
def get_midpoint(token_id: str) -> dict:
    """Get the midpoint price (between best bid and ask) for a token."""
    return _get(CLOB_BASE, "/midpoint", {"token_id": token_id})


@mcp.tool()
def get_spread(token_id: str) -> dict:
    """Get the current bid-ask spread for a token."""
    return _get(CLOB_BASE, "/spread", {"token_id": token_id})


@mcp.tool()
def get_price_history(
    token_id: str,
    interval: str = "1d",
    fidelity: Optional[int] = None,
) -> dict:
    """Get historical prices for a token.

    interval: e.g. '1h', '6h', '1d', '1w', '1m', 'max'.
    fidelity: resolution in minutes between data points (optional).
    """
    return _get(CLOB_BASE, "/prices-history", {
        "market": token_id, "interval": interval, "fidelity": fidelity,
    })


# ---------------------------------------------------------------------------
# Activity / open interest (Data API — public)
# ---------------------------------------------------------------------------

@mcp.tool()
def get_market_trades(condition_id: str, limit: int = 50) -> Any:
    """Get recent public trades for a market (by conditionId)."""
    return _get(DATA_BASE, "/trades", {"market": condition_id, "limit": limit})


@mcp.tool()
def get_market_holders(condition_id: str, limit: int = 20) -> Any:
    """Get top holders/positions for a market (by conditionId)."""
    return _get(DATA_BASE, "/holders", {"market": condition_id, "limit": limit})


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
