import json,unittest
from datetime import datetime,timezone,timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database import Base
from app.models import Match,MatchStatus,Sport,Team,Prediction
from app.sports import feature_models,model_registry  # noqa
from app.sports.model_registry import ModelVersion
from app.api.model_routes import generate_upcoming_predictions,upcoming_predictions
from app.worker import refresh_upcoming_predictions

class UpcomingPredictionTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine); self.db=Session(self.engine)
    def tearDown(self): self.db.close(); self.engine.dispose()
    def test_refresh_uses_champion_and_is_idempotent_until_features_change(self):
        home,away=Team(sport=Sport.cricket,name="Future Home"),Team(sport=Sport.cricket,name="Future Away")
        self.db.add_all([home,away]); self.db.flush()
        match=Match(sport=Sport.cricket,home_team_id=home.id,away_team_id=away.id,
            scheduled_at=datetime.now(timezone.utc)+timedelta(days=4),status=MatchStatus.scheduled)
        self.db.add(match); self.db.flush()
        model=ModelVersion(sport="cricket",model_name="test",model_version="test-champion-v1",
            feature_set_version="team-form-v1",classes_json='["home","away"]',test_match_ids_json="[]",
            means_json=json.dumps([0]*12),scales_json=json.dumps([1]*12),
            coefficients_json=json.dumps([[0]*12,[0]*12]),intercepts_json=json.dumps([0,0]),temperature=1,
            train_count=80,test_count=20,log_loss=.6,brier_score=.4,status="champion",
            train_cutoff=datetime.now(timezone.utc),test_start=datetime.now(timezone.utc),created_at=datetime.now(timezone.utc))
        self.db.add(model); self.db.commit()
        first=generate_upcoming_predictions({"sport":"cricket","horizon_days":30},self.db)
        second=generate_upcoming_predictions({"sport":"cricket","horizon_days":30},self.db)
        self.assertEqual(first["predictions_available"],1); self.assertEqual(first["predictions_created_or_refreshed"],1)
        self.assertEqual(second["predictions_created_or_refreshed"],0)
        worker_result=refresh_upcoming_predictions(self.db,"cricket")
        self.assertEqual(worker_result["predictions_available"],1)
        listed=upcoming_predictions("cricket",30,self.db)
        self.assertEqual(listed["items"][0]["prediction"]["model_version"],"test-champion-v1")
        self.assertEqual(self.db.query(Prediction).filter_by(match_id=match.id).count(),1)

if __name__=="__main__": unittest.main()
