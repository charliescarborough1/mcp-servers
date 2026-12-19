# Sleeper Front Office

A read-only MCP server for your Sleeper NFL fantasy leagues. It needs no Sleeper password or API key: it only makes `GET` requests to Sleeper's public API.

Requires [uv](https://docs.astral.sh/uv/), Python 3.11 or newer, and macOS or Linux.

Install as a Claude Code plugin (2.1.275 or later):

```
/plugin install sleeper-front-office --marketplace charliescarborough1/mcp-servers
```

## Tools

| Tool | Returns |
| --- | --- |
| `my_teams()` | Record, rank, points for, current opponent, and starting lineup flags across your leagues. |
| `get_roster(league, team?)` | Starters by slot, bench, IR, taxi, and injury statuses. Omit `team` for your roster, or give a team name, manager name, or roster number. |
| `player_lookup(name)` | Fuzzy player matches with team, position, age, experience, injury status, and who rosters them in your leagues. |
| `where_do_i_own(name)` | Which of your rosters have a player, and where they sit. |
| `refresh(league?)` | Reloads current data for one league or all of them. |

Sleeper's public API has no bye schedule, projections, or trade values.

## Set up

1. Save [`config.example.toml`](config.example.toml) somewhere as `config.toml`, then add your Sleeper username and league IDs. A league ID is the number in its URL, `sleeper.com/leagues/<ID>`. Give each league a short nickname. IDs change when a league rolls over to a new season.

2. Add the server to Claude Code, using the full path to your config:

```sh
claude mcp add sleeper -- uvx --from "git+https://github.com/charliescarborough1/mcp-servers#subdirectory=sleeper-front-office" sleeper-front-office --config /full/path/to/config.toml
```

For Claude Desktop, put the same command in `claude_desktop_config.json`, with `uvx` as `command` and everything after it as `args`.

On a Mac you can instead clone the repo and register both clients at once. From this folder, with `config.toml` in place:

```sh
uv sync --locked
uv run --locked sleeper-front-office-register
```

## Try asking

- How are my teams doing, and who am I facing this week?
- Show my starters and flag anyone listed as out or doubtful.
- Which of my rosters have Justin Jefferson?

## Host it yourself (optional)

To use it as a custom connector in claude.ai, deploy your own copy to Google Cloud Run from a clone, with `config.toml` in this folder:

```sh
./deploy-cloud-run.sh <gcp-project-id> [region]
```

- The script keeps one instance running all the time, **which Google bills you for**.
- The connector URL contains a secret token and there is no other login. Anyone with the URL can use your server, so keep it private.

## Data and tests

Data is cached on disk (`~/Library/Caches/Sleeper Front Office` on macOS; override with `SLEEPER_FRONT_OFFICE_CACHE`). Players, settings, and users are kept for 24 hours; rosters and matchups for three minutes.

```sh
uv run --locked python -m unittest discover -s tests -v
```
