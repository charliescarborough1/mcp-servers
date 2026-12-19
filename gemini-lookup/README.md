# gemini-lookup

One MCP tool that hands lookups to Google Gemini, so bulky research doesn't fill your main model's context.

| Parameter | Description |
| --- | --- |
| `query` | What to find |
| `lookup_source` | `web` (default) for a Google Search grounded answer, or `file` |
| `file_path` | Absolute path to a local text file, when `lookup_source` is `file` |

**Privacy:** with `file`, the server reads any file your user account can read and sends its contents to Google. Only use it with clients you trust, and keep it away from secrets.

Install as a Claude Code plugin (2.1.275 or later):

```
/plugin install gemini-lookup --marketplace charliescarborough1/mcp-servers
```

## Set up

You need [uv](https://docs.astral.sh/uv/) and a [Gemini API key](https://aistudio.google.com/apikey).

```bash
claude mcp add gemini-lookup --env GEMINI_API_KEY=your-key -- uvx --from "git+https://github.com/charliescarborough1/mcp-servers#subdirectory=gemini-lookup" gemini-lookup
```

Set `GEMINI_MODEL` to use a model other than the default, `gemini-3.6-flash`.
