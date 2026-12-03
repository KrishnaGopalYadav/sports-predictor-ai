import json
import unittest
import urllib.error
from io import BytesIO
from types import SimpleNamespace

from app.ingestion.sportmonks import (
    ProviderError, SportmonksClient, normalize_cricket_fixture, normalize_football_fixture,
    normalize_cricket_live_fixture, normalize_football_live_fixture,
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


class SportmonksLiveNormalizerTests(unittest.TestCase):
    def test_football_live_score_uses_current_score_by_home_away_participant(self):
        item = normalize_football_live_fixture({
            "id": 900, "updated_at": "2026-12-03 08:00:00",
            "state": {"data": {"short_name": "2H"}},
            "participants": {"data": [
                {"id": 10, "meta": {"location": "home"}},
                {"id": 20, "meta": {"location": "away"}},
            ]},
            "scores": {"data": [
                {"description": "1ST_HALF", "score": {"goals": 1, "participant": "home"}},
                {"description": "CURRENT", "score": {"goals": 2, "participant": "home"}},
                {"description": "CURRENT", "score": {"goals": 1, "participant": "away"}},
            ]},
            "events": {"data": [
                {"id": 501, "type_id": 14, "minute": 72, "player_id": 77, "result": "2 - 1"}
            ]},
            "periods": {"data": [{"minutes": 72}]},
        })
        self.assertEqual(item["status"], "live")
        self.assertEqual(item["state"]["home_score"], 2)
        self.assertEqual(item["state"]["away_score"], 1)
        self.assertEqual(item["state"]["minute"], 72)
        self.assertEqual(item["events"][0]["external_event_id"], "event:501")
        self.assertEqual(item["events"][-1]["event_type"], "score_snapshot")

    def test_cricket_live_score_creates_ball_events_and_snapshot(self):
        item = normalize_cricket_live_fixture({
            "id": 901, "localteam_id": 10, "visitorteam_id": 20,
            "status": "1st Innings", "updated_at": "2026-12-03T08:00:00Z",
            "total_overs": 20,
            "runs": {"data": [{"inning": 1, "team_id": 10, "score": 120,
                               "wickets": 3, "overs": "15.2"}]},
            "balls": {"data": [
                {"id": 8001, "ball": "15.2", "score": 120, "team_id": 10,
                 "batsman_id": 1, "bowler_id": 2}
            ]},
        })
        self.assertEqual(item["status"], "live")
        self.assertEqual(item["state"]["runs"], 120)
        self.assertEqual(item["state"]["wickets"], 3)
        self.assertEqual(item["state"]["batting_team"], "home")
        self.assertEqual(item["state"]["balls_remaining"], 28)
        self.assertEqual(item["events"][0]["external_event_id"], "ball:8001")
        self.assertEqual(item["events"][-1]["event_type"], "score_snapshot")

    def test_cricket_chase_target_uses_prior_innings_when_provider_omits_target(self):
        item = normalize_cricket_live_fixture({
            "id": 902, "localteam_id": 10, "visitorteam_id": 20,
            "status": "2nd Innings", "total_overs": 20,
            "runs": {"data": [
                {"scoreboard": "S1", "team_id": 10, "score": 180, "wickets": 7, "overs": "20.0"},
                {"scoreboard": "S2", "team_id": 20, "score": 90, "wickets": 2, "overs": "10.0"},
            ]},
        })
        self.assertEqual(item["state"]["batting_team"], "away")
        self.assertEqual(item["state"]["target"], 181)
        self.assertEqual(item["state"]["balls_remaining"], 60)

    def test_live_normalizers_reject_missing_fixture_ids(self):
        with self.assertRaises(ValueError):
            normalize_football_live_fixture({})
        with self.assertRaises(ValueError):
            normalize_cricket_live_fixture({})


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
