# gemini-bridge

A minimal, zero-dependency Model Context Protocol (MCP) stdio server that lets an AI client offload large, token-heavy workloads (logs, code dumps, long documents, transcripts) to Google Gemini via the Gemini API.

Reading files or the clipboard directly from disk keeps large inputs out of your primary model's context window—only the condensed Gemini response comes back.

Install as a Claude Code plugin (2.1.275 or later):

```
/plugin install gemini-bridge --marketplace charliescarborough1/mcp-servers
```

## Requirements

- **Node.js 18+** (uses built-in `fetch`; no `npm install` needed)
- A Google **Gemini API key** (`GEMINI_API_KEY`)
- **macOS** if you plan to use the optional `use_clipboard` feature (`pbpaste`)

## Setup

In Claude Code, the quickest way is the [plugin](../README.md#install-as-claude-code-plugins), which asks for your API key. To set it up by hand:

1. Clone or download `server.js` to a local directory.
2. Add the server to your MCP client configuration (for example, Claude Desktop's `claude_desktop_config.json` or another MCP-compatible client):

```json
{
  "mcpServers": {
    "gemini-bridge": {
      "command": "node",
      "args": ["/absolute/path/to/server.js"],
      "env": {
        "GEMINI_API_KEY": "your-gemini-api-key",
        "GEMINI_MODEL": "your-gemini-model-id"
      }
    }
  }
}
```

3. Restart your MCP client so it discovers the `gemini_process_workload` tool.

### Quick Verification

You can verify that the server starts and registers its tool with a one-shot piped JSON-RPC request:

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | node server.js
```

## Environment Variables

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `GEMINI_API_KEY` | Yes | *(none)* | Google Gemini API key sent via the `x-goog-api-key` header. |
| `GEMINI_MODEL` | No | `gemini-3.8-flash` | Default Gemini model ID used when `model` is not passed in a tool call. Update this to a valid model ID supported by your Gemini API account. |

## Tool Reference

### `gemini_process_workload`

Sends text from inline content, local files, and/or the clipboard to the Gemini `generateContent` endpoint and returns the model's text response.

At least one of `content`, `file_path`, `file_paths`, or `use_clipboard` must be provided.

| Parameter | Type | Required | Description |
| :--- | :--- | :---: | :--- |
| `prompt` | `string` | Yes | Instruction for Gemini (e.g., summarize, extract errors, compare files). |
| `content` | `string` | No | Raw text to analyze inline. |
| `file_path` | `string` | No | Absolute path (or `~/...`) to a single UTF-8 text file on disk. |
| `file_paths` | `string[]` | No | List of absolute paths (or `~/...`) to multiple text files. Each file is prefixed with its resolved path. |
| `use_clipboard` | `boolean` | No | When `true`, reads the current macOS clipboard via `pbpaste`. |
| `model` | `string` | No | Optional Gemini model ID to override `GEMINI_MODEL` for a single call. |

## Security & Limitations

- **Unrestricted local file reads:** `file_path` and `file_paths` can read any regular text file your OS user has permission to access (up to **20 MB per file**) and send its contents to `generativelanguage.googleapis.com`. Only use this with trusted clients and avoid pointing it at secrets (such as `.env` files or SSH keys).
- **Text files only:** Files containing null bytes (`0x00`) are rejected as binary.
- **macOS-only clipboard:** `use_clipboard` relies on `pbpaste` and returns an error on Linux and Windows.
- **Per-file size cap:** Individual files are limited to 20 MB (`MAX_FILE_BYTES`); passing many large files in `file_paths` at once may still exceed Gemini API request limits.
