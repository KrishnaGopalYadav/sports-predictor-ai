import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from app.worker import poll_fixtures


class FixtureSyncWindowTests(unittest.TestCase):
    def test_sportmonks_sync_includes_recent_history_and_upcoming_horizon(self):
        calls = []
        def cricket(client, start, end):
            calls.append(("cricket", start, end))
            return []
        def football(client, start, end, league_ids=None):
            calls.append(("football", start, end, league_ids))
            return []

        with patch.dict(os.environ, {
            "SPORTMONKS_API_TOKEN": "test-token",
            "SPORTMONKS_FIXTURE_LOOKBACK_DAYS": "7",
            "SPORTMONKS_FIXTURE_HORIZON_DAYS": "89",
            "SPORTMONKS_FOOTBALL_LEAGUE_IDS": "8, 9",
        }, clear=False), patch("app.ingestion.sportmonks.SportmonksClient"), \
             patch("app.ingestion.sportmonks.fetch_cricket_fixtures", side_effect=cricket), \
             patch("app.ingestion.sportmonks.fetch_football_fixtures", side_effect=football), \
             patch("app.api.platform_routes.sync_fixtures", return_value={"status": "completed"}) as sync:
            results = poll_fixtures(None)

        today = datetime.now(timezone.utc).date()
        self.assertEqual(calls[0], ("cricket", (today.replace(day=today.day)).isoformat() if False else (today - __import__("datetime").timedelta(days=7)).isoformat(), (today + __import__("datetime").timedelta(days=89)).isoformat()))
        self.assertEqual(calls[1][0], "football")
        self.assertEqual(calls[1][1:3], calls[0][1:3])
        self.assertEqual(calls[1][3], [8, 9])
        self.assertEqual(len(results), 2)
        self.assertEqual(sync.call_count, 2)

    def test_invalid_fixture_window_is_rejected(self):
        with patch.dict(os.environ, {
            "SPORTMONKS_API_TOKEN": "test-token",
            "SPORTMONKS_FIXTURE_LOOKBACK_DAYS": "31",
        }, clear=False), patch("app.ingestion.sportmonks.SportmonksClient"):
            with self.assertRaisesRegex(ValueError, "LOOKBACK_DAYS"):
                poll_fixtures(None)


if __name__ == "__main__":
    unittest.main()
