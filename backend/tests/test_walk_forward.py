import unittest
from datetime import datetime, timezone

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Match, MatchStatus, Sport, Team
from app.sports import models as sport_models  # noqa: F401
from app.sports import feature_models, backtest_models  # noqa: F401
from app.sports.backtest_models import BacktestPrediction, BacktestRun
from app.ml.walk_forward import get_backtest_run, run_walk_forward_elo


class WalkForwardBacktestTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.a = Team(sport=Sport.football, name="Team A")
        self.b = Team(sport=Sport.football, name="Team B")
        self.c = Team(sport=Sport.football, name="Team C")
        self.db.add_all([self.a, self.b, self.c])
        self.db.flush()

        same_time = datetime(2024, 1, 1, 15, 0, tzinfo=timezone.utc)
        next_day = datetime(2024, 1, 2, 15, 0, tzinfo=timezone.utc)
        self.first = Match(sport=Sport.football, home_team_id=self.a.id,
            away_team_id=self.b.id, scheduled_at=same_time,
            status=MatchStatus.completed, result="home")
        self.second = Match(sport=Sport.football, home_team_id=self.a.id,
            away_team_id=self.c.id, scheduled_at=same_time,
            status=MatchStatus.completed, result="away")
        self.third = Match(sport=Sport.football, home_team_id=self.b.id,
            away_team_id=self.a.id, scheduled_at=next_day,
            status=MatchStatus.completed, result="home")
        self.db.add_all([self.first, self.second, self.third])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_walk_forward_predicts_before_updating_same_time_fixtures(self):
        result = run_walk_forward_elo(self.db, "football")
        self.db.commit()
        self.assertEqual(result["count"], 3)
        self.assertEqual(result["predictions_recorded"], 3)
        saved = get_backtest_run(self.db, result["run_id"])
        self.assertEqual(len(saved["predictions"]), 3)
        # Both same-time fixtures must see the same pre-kickoff ratings.
        same_time = saved["predictions"][:2]
        self.assertEqual([p["home_rating_before"] for p in same_time], [1500.0, 1500.0])
        self.assertEqual([p["away_rating_before"] for p in same_time], [1500.0, 1500.0])
        self.assertEqual(self.db.scalar(select(func.count()).select_from(BacktestRun)), 1)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(BacktestPrediction)), 3)

    def test_invalid_sport_is_rejected(self):
        with self.assertRaises(ValueError):
            run_walk_forward_elo(self.db, "tennis")


if __name__ == "__main__":
    unittest.main()
