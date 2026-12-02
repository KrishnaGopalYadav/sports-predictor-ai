import json
import unittest
import urllib.error
from io import BytesIO
from types import SimpleNamespace

from app.ingestion.sportmonks import (
    ProviderError, SportmonksClient, normalize_cricket_fixture, normalize_football_fixture,
)


class Response:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        return self.payload


class SportmonksNormalizerTests(unittest.TestCase):
    def test_normalizes_cricket_fixture_and_status(self):
        item = normalize_cricket_fixture({
            "id": 42, "localteam_id": 1, "visitorteam_id": 2,
            "localteam": {"data": {"name": "India"}},
            "visitorteam": {"data": {"name": "Australia"}},
            "league": {"data": {"name": "International"}},
            "season": {"data": {"name": "2026"}},
            "starting_at": "2026-12-10T14:00:00Z",
            "type": "T20I", "status": "Finished", "winner_team_id": 1,
        })
        self.assertEqual(item["sport"], "cricket")
        self.assertEqual(item["home_team"], "India")
        self.assertEqual(item["status"], "completed")
        self.assertEqual(item["result"], "home")
        self.assertEqual(item["scheduled_at"], "2026-12-10T14:00:00+00:00")

    def test_terminal_cricket_status_overrides_stale_live_flag(self):
        item = normalize_cricket_fixture({
            "id": 43, "localteam_id": 1, "visitorteam_id": 2,
            "localteam": {"data": {"name": "India"}},
            "visitorteam": {"data": {"name": "Australia"}},
            "starting_at": "2026-12-10T14:00:00Z",
            "status": "Finished", "live": 1, "winner_team_id": 1,
        })
        self.assertEqual(item["status"], "completed")

    def test_normalizes_football_participants_and_live_state(self):
        item = normalize_football_fixture({
            "id": 99, "starting_at": "2026-12-10 18:00:00",
            "participants": {"data": [
                {"name": "Home FC", "meta": {"location": "home"}},
                {"name": "Away FC", "meta": {"location": "away"}},
            ]},
            "league": {"data": {"name": "Example League"}},
            "state": {"data": {"short_name": "2H"}},
        })
        self.assertEqual(item["sport"], "football")
        self.assertEqual(item["home_team"], "Home FC")
        self.assertEqual(item["status"], "live")
        self.assertTrue(item["scheduled_at"].endswith("+00:00"))

    def test_missing_participant_names_are_rejected(self):
        with self.assertRaises(ValueError):
            normalize_football_fixture({"id": 1, "starting_at": "2026-12-10 18:00:00"})


class SportmonksClientTests(unittest.TestCase):
    def test_follows_pagination_and_never_duplicates_token(self):
        urls = []
        payloads = [
            {"data": [{"id": 1}], "pagination": {
                "has_more": True, "next_page": "https://api.sportmonks.com/v3/football/fixtures?page=2"
            }},
            {"data": [{"id": 2}], "pagination": {"has_more": False}},
        ]
        def opener(request, timeout):
            urls.append(request.full_url)
            return Response(payloads[len(urls) - 1])
        client = SportmonksClient("secret-token", opener=opener, sleep=lambda _: None)
        rows = client.fetch_all("https://api.sportmonks.com/v3/football/fixtures", {"per_page": "50"})
        self.assertEqual([row["id"] for row in rows], [1, 2])
        self.assertTrue(all(url.count("api_token=") == 1 for url in urls))
        self.assertNotIn("secret-token", repr(rows))

    def test_supports_legacy_total_pages_pagination(self):
        payloads = [
            {"data": [{"id": 1}], "meta": {"pagination": {"current_page": 1, "total_pages": 2}}},
            {"data": [{"id": 2}], "meta": {"pagination": {"current_page": 2, "total_pages": 2}}},
        ]
        calls = []
        def opener(request, timeout):
            calls.append(request.full_url)
            return Response(payloads[len(calls) - 1])
        client = SportmonksClient("secret-token", opener=opener, sleep=lambda _: None)
        rows = client.fetch_all("https://cricket.sportmonks.com/api/v2.0/fixtures")
        self.assertEqual([row["id"] for row in rows], [1, 2])
        self.assertEqual(len(calls), 2)

    def test_retries_rate_limit_then_succeeds(self):
        calls = []
        def opener(request, timeout):
            calls.append(request.full_url)
            if len(calls) == 1:
                raise urllib.error.HTTPError(request.full_url, 429, "rate limited",
                    {"Retry-After": "1"}, BytesIO(b""))
            return Response({"data": []})
        sleeps = []
        client = SportmonksClient("secret-token", opener=opener, sleep=sleeps.append)
        self.assertEqual(client.fetch_all("https://api.sportmonks.com/v3/football/fixtures"), [])
        self.assertEqual(len(calls), 2)
        self.assertEqual(sleeps, [1.0])

    def test_rejects_untrusted_pagination_host(self):
        payload = {"data": [], "pagination": {
            "has_more": True, "next_page": "https://attacker.example/steal"
        }}
        client = SportmonksClient("secret-token", opener=lambda *a, **k: Response(payload))
        with self.assertRaises(ProviderError):
            client.fetch_all("https://api.sportmonks.com/v3/football/fixtures")

    def test_rejects_untrusted_initial_host(self):
        client = SportmonksClient("secret-token")
        with self.assertRaises(ProviderError):
            client.get_json("https://attacker.example/steal")

if __name__ == "__main__":
    unittest.main()
