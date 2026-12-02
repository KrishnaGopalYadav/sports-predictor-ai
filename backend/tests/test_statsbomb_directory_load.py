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
            (matches / "season.json").write_text(json.dumps([match]), encoding="utf-8")
            (events / "101.json").write_text(json.dumps([event]), encoding="utf-8")
            def session_factory():
                return Session(self.engine)
            with patch("app.ingestion.statsbomb.SessionLocal", side_effect=session_factory):
                result = ingest_directory(root, Path(tmp) / "output", load_db=True)
            with Session(self.engine) as db:
                self.assertEqual(db.scalar(select(func.count()).select_from(Match)), 1)
                self.assertEqual(db.scalar(select(func.count()).select_from(FootballMatchStat)), 1)
                self.assertEqual(db.scalar(select(func.count()).select_from(FootballPlayerMatchStat)), 1)
            self.assertEqual(result["counts"]["matches_normalized"], 1)
            self.assertEqual(result["counts"]["matches_loaded"], 1)
            self.assertEqual(result["counts"]["duplicates_skipped"], 0)

if __name__ == "__main__":
    unittest.main()
