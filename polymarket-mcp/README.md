# Polymarket MCP Server (read-only)

Exposes Polymarket's **public** market data as MCP tools — no API key, no
wallet, no signing. There is no order-placement tool in here on purpose:
this server cannot execute trades, move funds, or authenticate as you in
any way. It only reads data anyone can already see on polymarket.com.

Install as a Claude Code plugin (2.1.275 or later):

```
/plugin install polymarket --marketplace charliescarborough1/mcp-servers
```

## Tools it exposes

| Tool | Source | What it does |
|---|---|---|
| `search_markets(query)` | Gamma API | Keyword search across events/markets |
| `list_events(...)` | Gamma API | List events (filter by tag, volume, active/closed) |
| `list_markets(...)` | Gamma API | List individual markets |
| `list_tags()` | Gamma API | List category tags (sports, nba, politics, ...) |
| `get_orderbook(token_id)` | CLOB API | Live bids/asks for a specific outcome token |
| `get_price(token_id, side)` | CLOB API | Best current buy/sell price |
| `get_midpoint(token_id)` | CLOB API | Midpoint between best bid/ask |
| `get_spread(token_id)` | CLOB API | Current bid-ask spread |
| `get_price_history(token_id, interval)` | CLOB API | Historical price series |
| `get_market_trades(condition_id)` | Data API | Recent public trades |
| `get_market_holders(condition_id)` | Data API | Top holders/positions |

`token_id` values come from a market's `clobTokenIds` field (returned by
`search_markets` / `list_markets` — one token ID per outcome, e.g. Yes/No).

## Setup

You need [uv](https://docs.astral.sh/uv/). Nothing else to install: `uvx` fetches and runs the server.

**Claude Code**

```bash
claude mcp add polymarket -- uvx --from "git+https://github.com/charliescarborough1/mcp-servers#subdirectory=polymarket-mcp" polymarket-mcp
```

**Claude Desktop** (`claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "polymarket": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/charliescarborough1/mcp-servers#subdirectory=polymarket-mcp",
        "polymarket-mcp"
      ]
    }
  }
}
```

If Claude Desktop can't find `uvx`, use its full path (run `which uvx`). Restart the client afterwards.

## Why no trading tool

Order placement on Polymarket requires an EIP-712-signed message from your
wallet's private key (or an API key/secret/passphrase derived from it).
Wiring that into an MCP server would let an AI assistant sign and submit
live financial transactions on your behalf — something worth keeping a
manual, deliberate step regardless of what tooling exists around it.

If you want to build the trading side yourself: Polymarket's official
`py-clob-client` SDK (`pip install py-clob-client`) handles order signing
and submission directly against your own wallet. You'd run and approve
each order yourself, separate from any assistant tooling.
