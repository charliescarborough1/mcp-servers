import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from .api import atomic_write_json, file_lock
from .config import Config, FrontOfficeError


SERVER_NAME = "sleeper-front-office"


def read_client_config(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise FrontOfficeError(f"Could not read {path}: {exc}") from exc


def servers_in(config: dict, path: Path) -> dict:
    servers = config.setdefault("mcpServers", {}) if isinstance(config, dict) else None
    if not isinstance(servers, dict):
        raise FrontOfficeError(f"Expected a JSON object for mcpServers in {path}.")
    return servers


def already_registered(servers: dict, path: Path, entry: dict) -> bool:
    if SERVER_NAME not in servers:
        return False
    existing = servers[SERVER_NAME]
    if isinstance(existing, dict) and all(existing.get(key) == value for key, value in entry.items()):
        if existing.get("type", "stdio") == "stdio":
            return True
    raise FrontOfficeError(f"{path} already has a different {SERVER_NAME!r} entry. Review that entry before registering.")


def register(config_path: Path, *, desktop_path: Path, code_path: Path, claude: str) -> None:
    Config.load(config_path)
    entry = {
        "command": str(Path(sys.executable).absolute()),
        "args": ["-m", "sleeper_front_office.server", "--config", str(config_path)],
    }
    desktop_path.parent.mkdir(parents=True, exist_ok=True)
    with file_lock(desktop_path.with_name(".sleeper-front-office-register.lock")):
        desktop_config = read_client_config(desktop_path)
        desktop_servers = servers_in(desktop_config, desktop_path)
        desktop_registered = already_registered(desktop_servers, desktop_path, entry)
        code_servers = servers_in(read_client_config(code_path), code_path)
        if not already_registered(code_servers, code_path, entry):
            args = [claude, "mcp", "add-json", "--scope", "user", SERVER_NAME, json.dumps({"type": "stdio", **entry})]
            subprocess.run(args, check=True)
        if not desktop_registered:
            desktop_servers[SERVER_NAME] = entry
            atomic_write_json(desktop_path, desktop_config, indent=2)


def main() -> None:
    parser = argparse.ArgumentParser(description="Register Sleeper Front Office in Claude Desktop and Claude Code on a Mac.")
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.exit(2, "Run this registration command on the Mac that runs Claude Desktop.\n")
    claude = shutil.which("claude")
    if claude is None:
        parser.exit(2, "Claude Code's 'claude' command is unavailable in this terminal. Add it to PATH and retry.\n")
    home = Path.home()
    code_dir = os.environ.get("CLAUDE_CONFIG_DIR")
    code_path = (Path(code_dir).expanduser() if code_dir else home) / ".claude.json"
    try:
        register(
            args.config.expanduser().resolve(),
            desktop_path=home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json",
            code_path=code_path,
            claude=claude,
        )
    except (FrontOfficeError, OSError) as exc:
        parser.exit(2, f"{exc}\n")
    except subprocess.CalledProcessError as exc:
        parser.exit(2, f"Claude Code registration failed (exit {exc.returncode}). See its output above.\n")
    print(f"Registered {SERVER_NAME} in Claude Desktop and Claude Code. Reopen Claude Desktop to load it.")


if __name__ == "__main__":
    main()
