from dataclasses import dataclass
import os
from pathlib import Path
import re
import sys
import tomllib


class FrontOfficeError(Exception):
    """A problem that can be reported directly to the user."""


@dataclass(frozen=True)
class Config:
    username: str
    leagues: dict[str, str]

    @classmethod
    def load(cls, path: Path) -> "Config":
        try:
            with path.open("rb") as file:
                raw = tomllib.load(file)
        except (OSError, ValueError) as exc:
            raise FrontOfficeError(f"Could not read config at {path}: {exc}") from exc

        username = raw.get("username")
        if not isinstance(username, str) or not username.strip():
            raise FrontOfficeError(f"Set your Sleeper username in {path}.")
        leagues = raw.get("leagues")
        if not isinstance(leagues, dict) or not leagues:
            raise FrontOfficeError(f"Add at least one entry under [leagues] in {path}.")

        by_alias = {}
        for alias, league_id in leagues.items():
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", alias):
                raise FrontOfficeError(f"Invalid league nickname {alias!r} in {path}.")
            if not isinstance(league_id, str) or not re.fullmatch(r"[0-9]+", league_id):
                raise FrontOfficeError(f"Set a quoted numeric league ID for {alias!r} in {path}.")
            key = alias.casefold()
            if key in by_alias or league_id in by_alias.values():
                raise FrontOfficeError(f"Use a unique nickname and league ID for {alias!r} in {path}.")
            by_alias[key] = league_id
        return cls(username.strip(), by_alias)


def cache_directory() -> Path:
    if override := os.environ.get("SLEEPER_FRONT_OFFICE_CACHE"):
        return Path(override).expanduser().resolve()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "Sleeper Front Office"
    root = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(root) / "sleeper-front-office"
