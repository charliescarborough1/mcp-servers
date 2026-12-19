from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

import httpx

from sleeper_front_office.api import DAY, LIVE_TTL, SleeperAPI
from sleeper_front_office.config import FrontOfficeError


class ApiTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.cache = Path(directory)
        self.enterContext(patch("sleeper_front_office.api.SECONDS_BETWEEN_REQUESTS", 0))

    def api(self, handler):
        client = SleeperAPI(self.cache, transport=httpx.MockTransport(handler))
        self.addCleanup(client.close)
        return client

    def expire(self, endpoint, seconds):
        cached = self.cache / f"{sha256(endpoint.encode()).hexdigest()}.json"
        timestamp = time.time() - seconds - 1
        os.utime(cached, (timestamp, timestamp))

    def test_expiration_force_and_shared_player_directory(self):
        requests = Counter()

        def respond(request):
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.url.host, "api.sleeper.app")
            path = request.url.path.removeprefix("/v1/")
            requests[path] += 1
            data = {"42": {"full_name": "Example Player"}} if path == "players/nfl" else []
            return httpx.Response(200, json=data)

        desktop, code = self.api(respond), self.api(respond)
        with ThreadPoolExecutor(max_workers=2) as pool:
            snapshots = list(pool.map(SleeperAPI.players, (desktop, code)))
        self.assertEqual(snapshots[0], snapshots[1])
        self.assertEqual(requests["players/nfl"], 1)

        desktop.rosters("55")
        code.rosters("55")
        self.assertEqual(requests["league/55/rosters"], 1)
        self.expire("league/55/rosters", LIVE_TTL)
        code.rosters("55")
        desktop.rosters("55", force=True)
        self.assertEqual(requests["league/55/rosters"], 3)

        desktop.users("55")
        self.expire("league/55/users", LIVE_TTL)
        code.users("55")
        self.assertEqual(requests["league/55/users"], 1)
        self.expire("players/nfl", DAY)
        code.players()
        self.assertEqual(requests["players/nfl"], 2)

    def test_readable_error_for_unknown_id_or_outage(self):
        def respond(request):
            if request.url.path == "/v1/league/123":
                return httpx.Response(200, content=b"null")
            if request.url.path == "/v1/league/456":
                return httpx.Response(404)
            return httpx.Response(503)

        api = self.api(respond)
        for league_id in ("123", "456"):
            with self.subTest(league_id=league_id):
                with self.assertRaisesRegex(FrontOfficeError, f"league ID {league_id} was not found"):
                    api.league(league_id)
        with self.assertRaisesRegex(FrontOfficeError, "Sleeper is temporarily unavailable.*HTTP 503"):
            api.state()
