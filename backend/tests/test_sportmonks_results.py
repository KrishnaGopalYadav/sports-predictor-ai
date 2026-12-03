import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Match, MatchStatus, Sport, Team
from app.sports import feature_models  # noqa
from app.sports.models import FootballMatchStat, FootballPlayerMatchStat
from app.sports.platform_models import BackgroundJob  # noqa
from app.sports.learning_models import LearningEvent  # noqa
from app.ingestion.sportmonks_results import normalize_cricket_result, normalize_football_result
from app.worker import poll_completed_results


class SportmonksCompletedResultNormalizerTests(unittest.TestCase):
    def test_cricket_result_normalizes_innings_and_player_scorecards(self):
        result = normalize_cricket_result({
            "id": 700, "localteam_id": 10, "visitorteam_id": 20, "winner_team_id": 10,
            "status": "Finished", "localteam": {"data": {"name": "Home XI"}},
            "visitorteam": {"data": {"name": "Away XI"}},
            "runs": {"data": [{"inning": 1, "team_id": 10, "score": 180,
                               "wickets": 6, "overs": "20.0", "extras": 8}]},
            "batting": {"data": [{"scoreboard": "S1", "team_id": 10, "score": 75,
                "ball": 45, "four_x": 6, "six_x": 3,
                "batsman": {"data": {"fullname": "Opening Batter"}}}]},
            "bowling": {"data": [{"scoreboard": "S1", "team_id": 20,
                "overs": "4.0", "runs": 30, "wickets": 2,
                "bowler": {"data": {"fullname": "Away Bowler"}}}]},
        })
        self.assertEqual(result["result"], "home")
        self.assertEqual(len(result["innings"]), 1)
        innings = result["innings"][0]
        self.assertEqual(innings["batting_team"], "Home XI")
        self.assertEqual(innings["bowling_team"], "Away XI")
        self.assertEqual(innings["legal_balls"], 120)
        self.assertEqual(innings["batting"][0]["player_name"], "Opening Batter")
        self.assertEqual(innings["batting"][0]["runs"], 75)
        self.assertEqual(innings["bowling"][0]["legal_balls"], 24)

    def test_cricket_without_winner_is_not_mislabeled_as_a_win_or_draw(self):
        result = normalize_cricket_result({
            "id": 701, "localteam_id": 10, "visitorteam_id": 20,
            "status": "Aban.", "localteam": {"data": {"name": "Home XI"}},
            "visitorteam": {"data": {"name": "Away XI"}},
            "runs": {"data": [{"inning": 1, "team_id": 10, "score": 0, "wickets": 0, "overs": "0.0"}]},
        })
        self.assertEqual(result["result"], "no_result")

    def test_football_result_uses_current_score_and_player_detail_types(self):
        result = normalize_football_result({
            "id": 800,
            "participants": {"data": [
                {"id": 1, "name": "Home FC", "meta": {"location": "home"}},
                {"id": 2, "name": "Away FC", "meta": {"location": "away"}},
            ]},
            "scores": {"data": [
                {"description": "1ST_HALF", "score": {"participant": "home", "goals": 1}},
                {"description": "CURRENT", "score": {"participant": "home", "goals": 2}},
                {"description": "CURRENT", "score": {"participant": "away", "goals": 1}},
            ]},
            "lineups": {"data": [{
                "team_id": 1, "player": {"data": {"display_name": "Striker"}},
                "details": {"data": [
                    {"type": {"data": {"developer_name": "MINUTES_PLAYED"}}, "value": {"value": 90}},
                    {"type": {"data": {"developer_name": "GOALS"}}, "value": {"value": 1}},
                    {"type": {"data": {"developer_name": "SHOTS_TOTAL"}}, "value": {"value": 4}},
                ]},
            }]},
        })
        self.assertEqual(result["result"], "home")
        self.assertEqual(result["match_stats"], {"home_goals": 2, "away_goals": 1})
        self.assertEqual(result["players"][0]["team_name"], "Home FC")
        self.assertEqual(result["players"][0]["minutes_played"], 90)
        self.assertEqual(result["players"][0]["goals"], 1)
        self.assertEqual(result["players"][0]["shots"], 4)


class CompletedScorecardWorkerTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        home, away = Team(sport=Sport.football, name="Worker Home"), Team(sport=Sport.football, name="Worker Away")
        self.db.add_all([home, away])
        self.db.flush()
        self.match = Match(sport=Sport.football, external_id="sportmonks_football:9001",
            home_team_id=home.id, away_team_id=away.id,
            scheduled_at=datetime.now(timezone.utc), status=MatchStatus.completed)
        self.db.add(self.match)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_worker_ingests_completed_scorecard_once_and_queues_refresh(self):
        result_data = {
            "provider": "sportmonks_football", "result": "home",
            "match_stats": {"home_goals": 2, "away_goals": 0},
            "players": [{"player_name": "Worker Striker", "team_name": "Worker Home",
                         "minutes_played": 90, "goals": 2, "shots": 3}],
        }
        with patch.dict(os.environ, {"SPORTMONKS_API_TOKEN": "test-token", "INGESTION_API_TOKEN": ""}):
            with patch("app.ingestion.sportmonks.SportmonksClient"):
                with patch("app.ingestion.sportmonks_results.fetch_football_result", return_value=result_data) as fetch:
                    first = poll_completed_results(self.db)
                    second = poll_completed_results(self.db)
        self.assertEqual(first["scorecards_ingested"], 1)
        self.assertEqual(second["scorecards_ingested"], 0)
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(self.db.query(FootballMatchStat).filter_by(match_id=self.match.id).count(), 1)
        player = self.db.query(FootballPlayerMatchStat).filter_by(match_id=self.match.id).one()
        self.assertEqual(player.goals, 2)
        self.assertEqual(self.db.query(BackgroundJob).filter_by(job_type="pre_match_refresh").count(), 1)


if __name__ == "__main__":
    unittest.main()
