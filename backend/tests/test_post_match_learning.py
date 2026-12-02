import json
import unittest
from datetime import datetime, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Match, MatchStatus, Prediction, Sport, Team
from app.sports import models as sport_models  # noqa: F401
from app.sports import learning_models, feature_models, backtest_models, evidence_models  # noqa: F401
from app.sports.learning_models import LearningEvent
from app.ml.post_match_learning import evaluate_completed_match


class PostMatchEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.home = Team(sport=Sport.football, name="Evaluation Home")
        self.away = Team(sport=Sport.football, name="Evaluation Away")
        self.db.add_all([self.home, self.away])
        self.db.flush()
        self.match = Match(sport=Sport.football,
            home_team_id=self.home.id, away_team_id=self.away.id,
            scheduled_at=datetime(2026, 11, 1, tzinfo=timezone.utc),
            status=MatchStatus.completed, result="home")
        self.db.add(self.match)
        self.db.flush()
        self.prediction = Prediction(match_id=self.match.id,
            model_version="football-elo-1",
            probability_home=0.7, probability_draw=0.1, probability_away=0.2)
        self.db.add(self.prediction)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_evaluates_frozen_prediction_and_records_real_learning_event(self):
        result = evaluate_completed_match(self.db, self.match.id)
        self.db.commit()
        self.assertEqual(result["predictions_evaluated"], 1)
        self.assertEqual(result["actual_result"], "home")
        saved = self.db.get(Prediction, self.prediction.id)
        self.assertEqual(saved.actual_result, "home")
        self.assertEqual(saved.probability_home, 0.7)
        self.assertIsNotNone(saved.log_loss)
        event = self.db.scalar(select(LearningEvent).where(
            LearningEvent.event_type == "post_match_evaluation_completed"))
        self.assertEqual(event.dataset_kind, "real")
        detail = json.loads(event.detail)
        self.assertEqual(detail["predictions_evaluated"], 1)

    def test_rejects_match_that_is_not_completed(self):
        self.match.status = MatchStatus.scheduled
        self.db.commit()
        with self.assertRaises(ValueError):
            evaluate_completed_match(self.db, self.match.id)


if __name__ == "__main__":
    unittest.main()
