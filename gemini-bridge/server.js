#!/usr/bin/env node
// Minimal MCP stdio server: delegates large workloads to Gemini.
// Zero dependencies. Requires Node 18+ (native fetch).
// v1.1: accepts file_path / file_paths so big files are read from disk
//       instead of being pasted through Claude.

const readline = require("readline");
const fs = require("fs");
const os = require("os");
const path = require("path");
const { execFileSync } = require("child_process");

const API_KEY = process.env.GEMINI_API_KEY || "";
const DEFAULT_MODEL = process.env.GEMINI_MODEL || "gemini-3.8-flash";
const MAX_FILE_BYTES = 20 * 1024 * 1024; // per-file safety cap (20 MB of text)

const TOOL = {
  name: "gemini_process_workload",
  description:
    "Send a large body of text (logs, multi-file code dumps, long documents or transcripts) to Google Gemini, which has a 1M+ token context window, and return a condensed answer. Provide the material either inline as `content`, or as one or more absolute file paths on the user's computer via `file_path` / `file_paths` (preferred for big inputs, since the file is read directly from disk and never has to be retyped).",
  inputSchema: {
    type: "object",
    properties: {
      prompt: {
        type: "string",
        description: "What to do with the content (summarize, find errors, extract X, etc.).",
      },
      content: {
        type: "string",
        description: "Raw text to analyze. Optional if file_path or file_paths is given.",
      },
      file_path: {
        type: "string",
        description: "Absolute path (or ~/...) to a text file on the user's computer to analyze.",
      },
      file_paths: {
        type: "array",
        items: { type: "string" },
        description: "Several absolute paths (or ~/...) to text files. Each is labeled with its path.",
      },
      use_clipboard: {
        type: "boolean",
        description: "If true, read the text currently on the user's macOS clipboard and analyze it. Use when the user says they copied something big and wants it processed; this avoids pasting the text through the conversation.",
      },
      model: {
        type: "string",
        description: "Optional Gemini model id. Defaults to " + DEFAULT_MODEL + ".",
      },
    },
    required: ["prompt"],
  },
};

function send(msg) {
  process.stdout.write(JSON.stringify(msg) + "\n");
}

function expand(p) {
  if (p === "~") return os.homedir();
  if (p.startsWith("~/")) return path.join(os.homedir(), p.slice(2));
  return p;
}

function readFileSafe(p) {
  const full = path.resolve(expand(p));
  let st;
  try {
    st = fs.statSync(full);
  } catch (e) {
    throw new Error("Cannot read file: " + full + " (" + e.code + ")");
  }
  if (!st.isFile()) throw new Error("Not a regular file: " + full);
  if (st.size > MAX_FILE_BYTES) {
    throw new Error("File too large (" + st.size + " bytes, limit " + MAX_FILE_BYTES + "): " + full);
  }
  const buf = fs.readFileSync(full);
  if (buf.includes(0)) throw new Error("File looks binary, not text: " + full);
  return { full, text: buf.toString("utf8") };
}

function readClipboard() {
  let out;
  try {
    out = execFileSync("pbpaste", [], { maxBuffer: MAX_FILE_BYTES, encoding: "utf8" });
  } catch (e) {
    throw new Error("Could not read the clipboard (pbpaste failed; macOS only): " + (e.code || e.message));
  }
  if (!out || !out.trim()) throw new Error("The clipboard is empty or has no text.");
  return out;
}

function buildContent({ content, file_path, file_paths, use_clipboard }) {
  const chunks = [];
  if (use_clipboard === true) chunks.push("=== CLIPBOARD ===\n" + readClipboard());
  const paths = [];
  if (typeof file_path === "string" && file_path) paths.push(file_path);
  if (Array.isArray(file_paths)) for (const p of file_paths) if (typeof p === "string" && p) paths.push(p);

  for (const p of paths) {
    const { full, text } = readFileSafe(p);
    chunks.push("=== FILE: " + full + " ===\n" + text);
  }
  if (typeof content === "string" && content) chunks.push(content);

  if (!chunks.length) throw new Error("Provide `content`, `file_path`, `file_paths`, or `use_clipboard`.");
  return chunks.join("\n\n");
}

async function callGemini(args) {
  if (!API_KEY) throw new Error("GEMINI_API_KEY is not set in the MCP server env.");
  const { prompt, model } = args;
  if (typeof prompt !== "string" || !prompt) throw new Error("`prompt` is required.");
  const body = buildContent(args);
  const m = model || DEFAULT_MODEL;
  const url =
    "https://generativelanguage.googleapis.com/v1beta/models/" +
    encodeURIComponent(m) +
    ":generateContent";
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", "x-goog-api-key": API_KEY },
    body: JSON.stringify({
      contents: [{ role: "user", parts: [{ text: prompt + "\n\n--- CONTENT ---\n" + body }] }],
    }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error("Gemini API " + res.status + ": " + JSON.stringify(data.error || data));
  }
  const parts = (data.candidates && data.candidates[0] && data.candidates[0].content && data.candidates[0].content.parts) || [];
  const text = parts.map((p) => p.text || "").join("");
  if (!text) throw new Error("Gemini returned no text: " + JSON.stringify(data).slice(0, 500));
  return text;
}

async function handle(req) {
  const { id, method, params } = req;
  const isNotification = id === undefined || id === null;

  try {
    if (method === "initialize") {
      return send({
        jsonrpc: "2.0",
        id,
        result: {
          protocolVersion: (params && params.protocolVersion) || "2024-11-05",
          capabilities: { tools: {} },
          serverInfo: { name: "gemini-bridge", version: "1.1.0" },
        },
      });
    }
    if (method === "ping") return send({ jsonrpc: "2.0", id, result: {} });
    if (method === "tools/list") return send({ jsonrpc: "2.0", id, result: { tools: [TOOL] } });
    if (method === "tools/call") {
      if (!params || params.name !== TOOL.name) {
        return send({ jsonrpc: "2.0", id, error: { code: -32602, message: "Unknown tool" } });
      }
      try {
        const text = await callGemini(params.arguments || {});
        return send({ jsonrpc: "2.0", id, result: { content: [{ type: "text", text }] } });
      } catch (e) {
        return send({
          jsonrpc: "2.0",
          id,
          result: { isError: true, content: [{ type: "text", text: String(e.message || e) }] },
        });
      }
    }
    if (!isNotification) {
      send({ jsonrpc: "2.0", id, error: { code: -32601, message: "Method not found: " + method } });
    }
  } catch (e) {
    if (!isNotification) send({ jsonrpc: "2.0", id, error: { code: -32603, message: String(e) } });
  }
}

// Track in-flight requests so we only exit after input closes AND all work is done
// (also makes one-shot piped tests work).
let pending = 0;
let inputClosed = false;
function maybeExit() {
  if (inputClosed && pending === 0) process.exit(0);
}

const rl = readline.createInterface({ input: process.stdin, terminal: false });
rl.on("line", (line) => {
  if (!line.trim()) return;
  let req;
  try {
    req = JSON.parse(line);
  } catch {
    return;
  }
  pending++;
  handle(req).finally(() => {
    pending--;
    maybeExit();
  });
});
process.stdin.on("end", () => {
  inputClosed = true;
  maybeExit();
});
