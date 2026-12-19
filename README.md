# MCP servers

Small [Model Context Protocol](https://modelcontextprotocol.io) servers that run on your own machine.

| Server | What it does | Needs |
| --- | --- | --- |
| [polymarket-mcp](polymarket-mcp/) | Public Polymarket market data: search, prices, order books, history | Nothing |
| [sleeper-front-office](sleeper-front-office/) | Your Sleeper fantasy football rosters, matchups, and player lookups | Your Sleeper username and league IDs |
| [gemini-bridge](gemini-bridge/) | Sends large files, logs, and clipboard text to Gemini | Node 18+, a Gemini API key |
| [gemini-lookup](gemini-lookup/) | Grounded web search and local file lookups through Gemini | A Gemini API key |

The Polymarket and Sleeper servers only read data. The two Gemini servers **send what you point them at to Google**, including local files.

## Install as Claude Code plugins

```sh
claude plugin marketplace add charliescarborough1/mcp-servers
claude plugin install polymarket@small-mcp-servers
```

Swap `polymarket` for `sleeper-front-office`, `gemini-bridge`, or `gemini-lookup`. Claude Code asks for any settings a plugin needs when you enable it. All except `gemini-bridge` need [uv](https://docs.astral.sh/uv/).

Each folder also has instructions for setting a server up by hand.

## License

[MIT](LICENSE)
