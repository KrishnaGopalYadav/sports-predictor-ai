import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.database import Base
from app.ingestion.statsbomb import ingest_directory
from app.models import Match
from app.sports.models import FootballMatchStat, FootballPlayerMatchStat


class StatsBombDirectoryLoadTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)

    def tearDown(self):
        self.engine.dispose()

    def test_load_db_persists_normalized_matches_and_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            matches = root / "data" / "matches" / "competition"
            events = root / "data" / "events"
            matches.mkdir(parents=True)
            events.mkdir(parents=True)
            match = {
                "match_id": 101, "match_date": "2024-01-01",
                "competition": {"competition_name": "Example League"},
                "season": {"season_name": "2023/2024"},
                "home_team": {"home_team_name": "Home FC"},
                "away_team": {"away_team_name": "Away FC"},
                "home_score": 1, "away_score": 0,
                "stadium": {"name": "Example Stadium"},
            }
            event = {
                "id": "event-1", "type": {"name": "Shot"},
                "player": {"id": 9001, "name": "Forward"},
                "team": {"id": 10, "name": "Home FC"},
                "shot": {"outcome": {"name": "Goal"}, "statsbomb_xg": 0.4},
            }
            no_events_match = {
                "match_id": 102, "match_date": "2024-01-02",
                "competition": {"competition_name": "Example League"},
                "season": {"season_name": "2023/2024"},
                "home_team": {"home_team_name": "Third FC"},
                "away_team": {"away_team_name": "Fourth FC"},
                "home_score": 0, "away_score": 0,
                "stadium": {"name": "Another Stadium"},
            }
            (matches / "season.json").write_text(json.dumps([match, no_events_match]), encoding="utf-8")
            (events / "101.json").write_text(json.dumps([event]), encoding="utf-8")
            def session_factory():
                return Session(self.engine)
            output = Path(tmp) / "output"
            with patch("app.ingestion.statsbomb.SessionLocal", side_effect=session_factory):
                result = ingest_directory(root, output, load_db=True)
            with Session(self.engine) as db:
                self.assertEqual(db.scalar(select(func.count()).select_from(Match)), 2)
                self.assertEqual(db.scalar(select(func.count()).select_from(FootballMatchStat)), 2)
                self.assertEqual(db.scalar(select(func.count()).select_from(FootballPlayerMatchStat)), 1)
                no_event_match = db.scalar(select(Match).where(Match.external_id == "statsbomb:102"))
                no_event_stats = db.scalar(select(FootballMatchStat).where(FootballMatchStat.match_id == no_event_match.id))
                self.assertIsNone(no_event_stats.home_xg)
                self.assertIsNone(no_event_stats.away_xg)
            self.assertEqual(result["counts"]["matches_normalized"], 2)
            self.assertEqual(result["counts"]["matches_loaded"], 2)
            self.assertEqual(result["counts"]["duplicates_skipped"], 0)
            self.assertEqual(result["counts"]["missing_events"], 1)
            self.assertEqual(result["counts"]["matches_without_events"], 1)
            self.assertEqual(result["counts"]["matches_with_events"], 1)
            self.assertEqual(result["coverage"]["competitions"], {"Example League": 2})
            self.assertEqual(result["coverage"]["seasons"], {"2023/2024": 2})
            self.assertEqual(result["date_range"], {"start": "2024-01-01", "end": "2024-01-02"})
            self.assertIn("statsbomb/open-data", result["source_repository_url"])
            self.assertTrue(result["generated_at"])
            normalized_lines = (output / "matches.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(normalized_lines), 2)
            self.assertEqual(json.loads(normalized_lines[1])["events_count"], 0)

if __name__ == "__main__":
    unittest.main()
