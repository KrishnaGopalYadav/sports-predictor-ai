import unittest
from datetime import datetime, timezone, timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Match, MatchStatus, Sport, Team
from app.sports import platform_models  # noqa: F401
from app.sports.platform_models import LivePredictionSnapshot, LivePredictionEvaluation
from app.ml.live_evaluation import evaluate_live_predictions
from app.api.platform_routes import live_evaluation_summary


class LivePredictionEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.home = Team(sport=Sport.football, name="Live Home")
        self.away = Team(sport=Sport.football, name="Live Away")
        self.db.add_all([self.home, self.away])
        self.db.flush()
        self.match = Match(sport=Sport.football, home_team_id=self.home.id,
            away_team_id=self.away.id, scheduled_at=datetime.now(timezone.utc)-timedelta(hours=2),
            status=MatchStatus.completed, result="home")
        self.db.add(self.match)
        self.db.flush()
        now = datetime.now(timezone.utc)-timedelta(hours=1)
        self.db.add_all([
            LivePredictionSnapshot(match_id=self.match.id,state_version=1,
                model_version="live-v2",probability_home=0.8,probability_draw=0.1,
                probability_away=0.1,feature_snapshot="{}",status="experimental",created_at=now),
            LivePredictionSnapshot(match_id=self.match.id,state_version=2,
                model_version="live-v2",probability_home=0.4,probability_draw=0.3,
                probability_away=0.3,feature_snapshot="{}",status="experimental",
                created_at=now+timedelta(minutes=20)),
        ])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_completed_live_snapshots_are_scored_idempotently(self):
        result = evaluate_live_predictions(self.db, self.match.id)
        self.db.commit()
        self.assertEqual(result["snapshots_found"], 2)
        self.assertEqual(result["evaluated_now"], 2)
        self.assertEqual(result["metrics"]["count"], 2)
        rows = self.db.scalars(select(LivePredictionEvaluation).order_by(
            LivePredictionEvaluation.id.asc())).all()
        self.assertEqual([row.actual_result for row in rows], ["home", "home"])
        self.assertEqual([row.predicted_result for row in rows], ["home", "home"])
        self.assertAlmostEqual(rows[0].log_loss, -__import__("math").log(0.8), places=6)

        again = evaluate_live_predictions(self.db, self.match.id)
        self.db.commit()
        self.assertEqual(again["evaluated_now"], 0)
        self.assertEqual(again["already_evaluated"], 2)
        self.assertEqual(self.db.query(LivePredictionEvaluation).count(), 2)

    def test_live_evaluation_summary_reports_model_metrics_and_confidence_buckets(self):
        evaluate_live_predictions(self.db, self.match.id)
        self.db.commit()
        summary = live_evaluation_summary("football", None, 5000, self.db)
        self.assertEqual(summary["count"], 2)
        self.assertEqual(summary["by_model"][0]["model_version"], "live-v2")
        self.assertEqual(summary["by_model"][0]["count"], 2)
        high_bucket = next(item for item in summary["confidence_buckets"] if item["range"] == "0.8-1.0")
        self.assertEqual(high_bucket["count"], 1)
        self.assertEqual(high_bucket["accuracy"], 1.0)

    def test_non_completed_match_cannot_be_evaluated(self):
        self.match.status = MatchStatus.live
        self.db.commit()
        with self.assertRaisesRegex(ValueError, "only completed"):
            evaluate_live_predictions(self.db, self.match.id)

    def test_cricket_draw_result_is_not_scored_as_binary_win(self):
        home = Team(sport=Sport.cricket, name="Cricket Home")
        away = Team(sport=Sport.cricket, name="Cricket Away")
        self.db.add_all([home, away])
        self.db.flush()
        match = Match(sport=Sport.cricket, home_team_id=home.id, away_team_id=away.id,
            scheduled_at=datetime.now(timezone.utc)-timedelta(days=1),
            status=MatchStatus.completed, result="draw")
        self.db.add(match)
        self.db.commit()
        with self.assertRaisesRegex(ValueError, "cannot be mapped"):
            evaluate_live_predictions(self.db, match.id)


if __name__ == "__main__":
    unittest.main()
