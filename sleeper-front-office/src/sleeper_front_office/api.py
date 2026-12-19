from contextlib import contextmanager
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
import time
from typing import Any
from urllib.parse import quote

import httpx

from .config import FrontOfficeError


DAY = 24 * 60 * 60
LIVE_TTL = 3 * 60
SECONDS_BETWEEN_REQUESTS = 1.1
BASE_URL = "https://api.sleeper.app/v1/"


@contextmanager
def file_lock(path: Path):
    with path.open("a+", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield lock


def atomic_write_json(path: Path, payload: Any, *, indent: int | None = None) -> None:
    # Replace only after a complete write. Other processes never read partial JSON.
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(payload, file, ensure_ascii=False, indent=indent)
            file.write("\n")
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


class SleeperAPI:
    def __init__(self, directory: Path, *, transport: httpx.BaseTransport | None = None):
        self.directory = directory
        self.client = httpx.Client(
            base_url=BASE_URL,
            timeout=10.0,
            transport=transport,
            follow_redirects=False,
            headers={"Accept": "application/json", "User-Agent": "SleeperFrontOffice/0.1"},
        )

    def close(self) -> None:
        self.client.close()

    def user(self, username: str, *, force: bool = False) -> dict:
        return self._get(
            f"user/{quote(username, safe='')}", DAY, dict, force=force,
            missing=f"Sleeper user {username!r} was not found. Check the username in config.toml.",
        )

    def league(self, league_id: str, *, force: bool = False) -> dict:
        return self._get(
            f"league/{league_id}", DAY, dict, force=force,
            missing=f"Sleeper league ID {league_id} was not found. Check its ID in config.toml.",
        )

    def users(self, league_id: str, *, force: bool = False) -> list:
        return self._get(f"league/{league_id}/users", DAY, list, force=force)

    def rosters(self, league_id: str, *, force: bool = False) -> list:
        return self._get(f"league/{league_id}/rosters", LIVE_TTL, list, force=force)

    def matchups(self, league_id: str, week: int, *, force: bool = False) -> list:
        return self._get(f"league/{league_id}/matchups/{week}", LIVE_TTL, list, force=force)

    def state(self, *, force: bool = False) -> dict:
        return self._get("state/nfl", LIVE_TTL, dict, force=force)

    def players(self) -> dict:
        # There is deliberately no force option for Sleeper's full directory.
        return self._get("players/nfl", DAY, dict)

    def _get(self, endpoint: str, ttl: int, expected: type, *, force: bool = False, missing: str = ""):
        started = time.time()
        path = self.directory / f"{sha256(endpoint.encode()).hexdigest()}.json"
        try:
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            with file_lock(path.with_suffix(".lock")):
                try:
                    updated = path.stat().st_mtime
                except FileNotFoundError:
                    updated = None
                if updated is not None and (updated >= started or (not force and started - updated < ttl)):
                    try:
                        payload = json.loads(path.read_bytes())
                        return self._validate(payload, expected, endpoint, missing)
                    except (ValueError, FrontOfficeError):
                        if endpoint == "players/nfl":
                            raise FrontOfficeError(
                                "The local player directory is unreadable. Sleeper allows one download "
                                "per day, so try again after the current cache expires."
                            ) from None

                self._pace_requests()
                payload = self._download(endpoint, expected, missing)
                atomic_write_json(path, payload)
                return payload
        except OSError as exc:
            raise FrontOfficeError(f"Could not use the Sleeper cache at {self.directory}: {exc}") from exc

    def _pace_requests(self) -> None:
        # Coordinate request starts across both Claude clients using the same cache.
        with file_lock(self.directory / "request-rate.lock") as lock:
            lock.seek(0)
            try:
                previous = float(lock.read())
            except ValueError:
                previous = 0.0
            elapsed = time.monotonic() - previous
            if 0 <= elapsed < SECONDS_BETWEEN_REQUESTS:
                time.sleep(SECONDS_BETWEEN_REQUESTS - elapsed)
            lock.seek(0)
            lock.truncate()
            lock.write(str(time.monotonic()))

    def _download(self, endpoint: str, expected: type, missing: str):
        try:
            response = self.client.get(endpoint)
        except httpx.RequestError as exc:
            raise FrontOfficeError(f"Could not reach Sleeper for {endpoint}. Check your connection and retry.") from exc
        status = response.status_code
        if status == 404 and missing:
            raise FrontOfficeError(missing)
        if status == 429:
            raise FrontOfficeError(f"Sleeper rate-limited {endpoint}. Wait a minute before retrying.")
        if status >= 500:
            raise FrontOfficeError(f"Sleeper is temporarily unavailable for {endpoint} (HTTP {status}). Try again shortly.")
        if status != 200:
            raise FrontOfficeError(f"Sleeper could not serve {endpoint} (HTTP {status}).")
        try:
            payload = response.json()
        except ValueError as exc:
            raise FrontOfficeError(f"Sleeper returned unreadable JSON for {endpoint}. Try again shortly.") from exc
        return self._validate(payload, expected, endpoint, missing)

    @staticmethod
    def _validate(payload, expected: type, endpoint: str, missing: str):
        if (payload is None or payload == {}) and missing:
            raise FrontOfficeError(missing)
        if not isinstance(payload, expected) or (expected is dict and not payload):
            raise FrontOfficeError(f"Sleeper returned unexpected data for {endpoint}. Try again shortly.")
        return payload
