import unittest

from starlette.testclient import TestClient

from sleeper_front_office.server import build_server, http_app

TOKEN = "t" * 32
HEADERS = {"accept": "application/json, text/event-stream"}


class FakeOffice:
    def my_teams(self):
        return "ok"


def call(client: TestClient, path: str, body: dict):
    return client.post(path, json=body, headers=HEADERS)


class HttpHostingTests(unittest.TestCase):
    def setUp(self):
        self.app = http_app(build_server(FakeOffice()), TOKEN)

    def test_health_check_needs_no_token(self):
        with TestClient(self.app) as client:
            self.assertEqual(client.get("/healthz").status_code, 200)

    def test_endpoint_only_exists_under_the_secret_path(self):
        init = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        with TestClient(self.app) as client:
            self.assertEqual(call(client, "/mcp", init).status_code, 404)
            self.assertEqual(call(client, "/wrong/mcp", init).status_code, 404)
            ok = call(client, f"/{TOKEN}/mcp", init)
            self.assertEqual(ok.status_code, 200)
            names = {tool["name"] for tool in ok.json()["result"]["tools"]}
            self.assertEqual(names, {"my_teams", "get_roster", "player_lookup", "where_do_i_own", "refresh"})

    def test_tool_call_runs_without_a_session(self):
        body = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "my_teams", "arguments": {}}}
        with TestClient(self.app) as client:
            result = call(client, f"/{TOKEN}/mcp", body).json()["result"]
            self.assertEqual(result["content"][0]["text"], "ok")


if __name__ == "__main__":
    unittest.main()
