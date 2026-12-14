import unittest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Match, MatchEvent, Sport, Team
from app.sports.models import ExternalIdentity, FootballMatchStat, FootballPlayerMatchStat
from app.ingestion.statsbomb import normalize_match, persist_match


class StatsBombAdapterTests(unittest.TestCase):
    def test_normalizes_football_match_and_events(self):
        match = {
            "match_id": 101,
            "match_date": "2024-01-01",
            "competition": {"competition_name": "Example League"},
            "season": {"season_name": "2023/2024"},
            "home_team": {"home_team_name": "Home FC"},
            "away_team": {"away_team_name": "Away FC"},
            "home_score": 2, "away_score": 1,
            "stadium": {"name": "Example Stadium"},
        }
        events = [
            {"type": {"name": "Shot"}, "player": {"id": 9001, "name": "Forward"},
             "team": {"id": 10, "name": "Home FC"}, "shot": {"outcome": {"name": "Goal"}, "statsbomb_xg": 0.42}},
            {"type": {"name": "Pass"}, "player": {"id": 9002, "name": "Midfielder"},
             "team": {"id": 20, "name": "Away FC"}, "pass": {}},
        ]
        item = normalize_match(match, events)
        self.assertEqual(item["sport"], "football")
        self.assertEqual(item["result"], "home")
        self.assertEqual(item["players"]["Forward"]["goals"], 1)
        self.assertEqual(item["players"]["Midfielder"]["passes_completed"], 1)


    def test_match_without_events_is_valid_but_missing_score_is_not(self):
        match = {
            "match_id": 102, "match_date": "2024-01-02",
            "competition": {"competition_name": "Example League"},
            "season": {"season_name": "2023/2024"},
            "home_team": {"home_team_name": "Home FC"},
            "away_team": {"away_team_name": "Away FC"},
            "home_score": 0, "away_score": 0,
        }
        item = normalize_match(match, [])
        self.assertEqual(item["events_count"], 0)
        self.assertEqual(item["players"], {})
        self.assertEqual(item["result"], "draw")
        self.assertIsNone(item["home_xg"])
        self.assertIsNone(item["away_xg"])

        pass_event = {
            "type": {"name": "Pass"},
            "team": {"name": "Home FC"},
            "player": {"id": 501, "name": "Passer"},
        }
        eventful = normalize_match(match, [pass_event])
        self.assertEqual(eventful["home_xg"], 0.0)
        self.assertEqual(eventful["away_xg"], 0.0)

        missing_score = dict(match)
        missing_score.pop("home_score")
        with self.assertRaisesRegex(ValueError, "missing a final score"):
            normalize_match(missing_score, [])


class StatsBombPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.item = normalize_match(
            {
                "match_id": 101, "match_date": "2024-01-01",
                "competition": {"competition_name": "Example League"},
                "season": {"season_name": "2023/2024"},
                "home_team": {"home_team_name": "Home FC"},
                "away_team": {"away_team_name": "Away FC"},
                "home_score": 2, "away_score": 1,
                "stadium": {"name": "Example Stadium"},
            },
            [
                {"type": {"name": "Shot"}, "player": {"id": 9001, "name": "Forward"},
                 "team": {"id": 10, "name": "Home FC"},
                 "shot": {"outcome": {"name": "Goal"}, "statsbomb_xg": 0.42}},
                {"id": "event-2", "type": {"name": "Pass"}, "player": {"id": 9002, "name": "Midfielder"},
                 "team": {"id": 20, "name": "Away FC"}, "pass": {}},
            ],
        )

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_persists_match_and_structured_player_stats(self):
        self.assertTrue(persist_match(self.db, self.item))
        self.db.commit()
        match = self.db.scalar(select(Match).where(Match.external_id == "statsbomb:101"))
        self.assertIsNotNone(match)
        self.assertEqual(match.sport, Sport.football)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(FootballMatchStat)), 1)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(FootballPlayerMatchStat)), 2)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(ExternalIdentity)), 3)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(MatchEvent)), 2)
        match_stats = self.db.scalar(select(FootballMatchStat))
        self.assertAlmostEqual(match_stats.home_xg, 0.42)

    def test_reingestion_is_idempotent(self):
        self.assertTrue(persist_match(self.db, self.item))
        self.db.commit()
        self.assertFalse(persist_match(self.db, self.item))
        self.db.commit()
        self.assertEqual(self.db.scalar(select(func.count()).select_from(Match)), 1)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(FootballPlayerMatchStat)), 2)



if __name__ == "__main__":
    unittest.main()
