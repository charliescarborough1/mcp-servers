#!/usr/bin/env python3
"""MCP server that hands lookups to Gemini: grounded web search, or questions about a local file."""

import os

from google import genai

try:
    # mcp >= 2.0: FastMCP was renamed to MCPServer
    from mcp.server.mcpserver import MCPServer as _MCPServerClass
except ImportError:
    # mcp < 2.0
    from mcp.server.fastmcp import FastMCP as _MCPServerClass

DEFAULT_MODEL = "gemini-3.6-flash"

mcp = _MCPServerClass("gemini-lookup")


@mcp.tool()
def gemini_lookup(query: str, lookup_source: str = "web", file_path: str = "") -> str:
    """Use Gemini for heavy lookups: a grounded web search, or a question about a large local file.

    - lookup_source: 'web' to search the live web with Google Search grounding, or 'file' to read a local file.
    - file_path: required when lookup_source is 'file' (absolute path).
    - query: what Gemini should find.
    """
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return "Error: set the GEMINI_API_KEY environment variable for this server."
    model = os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL

    if lookup_source == "file":
        if not file_path or not os.path.isfile(file_path):
            return f"Error: File path '{file_path}' not found."
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            data = f.read()
        request = {"contents": [f"Target Extraction Query: {query}\n\nDocument Data:\n{data}"]}
    else:
        request = {"contents": query, "config": {"tools": [{"google_search": {}}]}}

    response = genai.Client(api_key=api_key).models.generate_content(model=model, **request)
    return response.text or "Gemini returned no text."


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
