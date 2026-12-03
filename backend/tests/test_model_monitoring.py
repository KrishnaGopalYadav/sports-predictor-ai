import json
import unittest
from datetime import datetime, timezone, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Match, MatchStatus, Sport, Team, Prediction
from app.sports import feature_models, learning_models, platform_models, model_registry  # noqa
from app.sports.model_registry import ModelVersion
from app.sports.monitoring_models import ModelMonitoringSnapshot
from app.sports.platform_models import BackgroundJob
from app.ml.model_monitoring import refresh_model_monitoring, latest_model_monitoring
from app.api.model_routes import rollback_model, get_model_monitoring, promote_model


class ModelMonitoringTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.home = Team(sport=Sport.football, name="Monitoring Home")
        self.away = Team(sport=Sport.football, name="Monitoring Away")
        self.db.add_all([self.home, self.away])
        self.db.flush()
        now = datetime.now(timezone.utc)
        self.model = ModelVersion(
            sport="football", model_name="Monitoring model", model_version="monitoring-champion-v1",
            feature_set_version="team-form-v1", classes_json=json.dumps(["home", "draw", "away"]),
            test_match_ids_json="[]", means_json=json.dumps([0.0] * 12), scales_json=json.dumps([1.0] * 12),
            coefficients_json=json.dumps([[0.0] * 12 for _ in range(3)]), intercepts_json=json.dumps([0.0] * 3),
            temperature=1.0, train_count=80, test_count=20, log_loss=0.5, brier_score=0.6,
            status="champion", train_cutoff=now - timedelta(days=200),
            test_start=now - timedelta(days=190), created_at=now - timedelta(days=180),
        )
        self.db.add(self.model)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _add_matches(self, count, probability_home, probability_draw, probability_away,
                     prediction_after_kickoff=False):
        now = datetime.now(timezone.utc)
        for index in range(count):
            kickoff = now - timedelta(days=index + 1)
            match = Match(
                sport=Sport.football, home_team_id=self.home.id, away_team_id=self.away.id,
                scheduled_at=kickoff, status=MatchStatus.completed, result="home",
            )
            self.db.add(match)
            self.db.flush()
            created_at = kickoff + timedelta(minutes=5) if prediction_after_kickoff else kickoff - timedelta(hours=2)
            self.db.add(Prediction(
                match_id=match.id, model_version=self.model.model_version, created_at=created_at,
                feature_snapshot="{}", probability_home=probability_home,
                probability_draw=probability_draw, probability_away=probability_away,
            ))
        self.db.commit()

    def test_drift_warning_queues_retraining_without_auto_promotion(self):
        self._add_matches(40, 0.05, 0.05, 0.90)
        result = refresh_model_monitoring(self.db, "football", 90, 20)
        item = result["items"][0]
        self.assertEqual(item["sample_count"], 40)
        self.assertEqual(item["status"], "warning")
        self.assertIn("rolling_log_loss_exceeds_holdout_baseline", item["warning_reasons"])
        self.assertEqual(self.model.status, "champion")
        self.assertEqual(self.db.query(BackgroundJob).filter_by(job_type="model_training", status="queued").count(), 1)
        second = refresh_model_monitoring(self.db, "football", 90, 20)
        self.assertEqual(second["items"][0]["status"], "warning")
        self.assertEqual(second["items"][0]["sample_count"], 40)
        self.assertEqual(self.db.query(BackgroundJob).filter_by(job_type="model_training", status="queued").count(), 1)
        history = latest_model_monitoring(self.db, self.model.id)
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["status"], "warning")

    def test_healthy_rolling_performance_is_reported_as_healthy(self):
        self._add_matches(25, 0.90, 0.05, 0.05)
        result = refresh_model_monitoring(self.db, "football", 90, 20)
        self.assertEqual(result["items"][0]["status"], "healthy")
        self.assertLess(result["items"][0]["log_loss"], self.model.log_loss)

    def test_promotion_keeps_previous_champion_available_for_rollback(self):
        candidate = ModelVersion(
            sport="football", model_name="Improved candidate", model_version="monitoring-candidate-v2",
            feature_set_version="team-form-v1", classes_json=json.dumps(["home", "draw", "away"]),
            test_match_ids_json="[]", means_json=json.dumps([0.0] * 12), scales_json=json.dumps([1.0] * 12),
            coefficients_json=json.dumps([[0.0] * 12 for _ in range(3)]), intercepts_json=json.dumps([0.0] * 3),
            temperature=1.0, train_count=80, test_count=20, log_loss=0.4, brier_score=0.5,
            status="candidate", train_cutoff=datetime.now(timezone.utc)-timedelta(days=200),
            test_start=datetime.now(timezone.utc)-timedelta(days=190), created_at=datetime.now(timezone.utc),
        )
        self.db.add(candidate); self.db.commit()
        promoted = promote_model(candidate.id, self.db)
        self.assertEqual(promoted["status"], "champion")
        self.assertEqual(candidate.status, "champion")
        self.assertEqual(self.model.status, "previous_champion")

    def test_insufficient_data_is_not_misreported_as_healthy(self):
        self._add_matches(5, 0.8, 0.1, 0.1)
        result = refresh_model_monitoring(self.db, "football", 90, 20)
        self.assertEqual(result["items"][0]["sample_count"], 5)
        self.assertEqual(result["items"][0]["status"], "insufficient_data")
        self.assertIsNotNone(result["items"][0]["log_loss"])
        self.assertEqual(self.db.query(BackgroundJob).filter_by(job_type="model_training",status="queued").count(),0)

    def test_predictions_created_after_kickoff_are_excluded(self):
        self._add_matches(25, 0.05, 0.05, 0.90, prediction_after_kickoff=True)
        result = refresh_model_monitoring(self.db, "football", 90, 20)
        self.assertEqual(result["items"][0]["sample_count"], 0)
        self.assertEqual(result["items"][0]["status"], "insufficient_data")

    def test_manual_rollback_restores_previous_champion(self):
        previous = ModelVersion(
            sport="football", model_name="Previous model", model_version="previous-champion-v0",
            feature_set_version="team-form-v1", classes_json=json.dumps(["home", "draw", "away"]),
            test_match_ids_json="[]", means_json=json.dumps([0.0] * 12), scales_json=json.dumps([1.0] * 12),
            coefficients_json=json.dumps([[0.0] * 12 for _ in range(3)]), intercepts_json=json.dumps([0.0] * 3),
            temperature=1.0, train_count=80, test_count=20, log_loss=0.6, brier_score=0.7,
            status="previous_champion", train_cutoff=datetime.now(timezone.utc)-timedelta(days=300),
            test_start=datetime.now(timezone.utc)-timedelta(days=290), created_at=datetime.now(timezone.utc)-timedelta(days=280),
        )
        self.db.add(previous)
        self.db.commit()
        result = rollback_model(previous.id, self.db)
        self.assertEqual(result["restored_model_id"], previous.id)
        self.assertEqual(previous.status, "champion")
        self.assertEqual(self.model.status, "previous_champion")

    def test_monitoring_api_returns_persisted_history(self):
        self._add_matches(25, 0.05, 0.05, 0.90)
        refresh_model_monitoring(self.db, "football", 90, 20)
        result = get_model_monitoring(self.model.id, 10, self.db)
        self.assertEqual(result["model_id"], self.model.id)
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["status"], "warning")


if __name__ == "__main__":
    unittest.main()
