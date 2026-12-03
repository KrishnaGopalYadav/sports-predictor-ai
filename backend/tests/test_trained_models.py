import unittest
from datetime import datetime,timezone,timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database import Base
from app.models import Match,MatchStatus,Sport,Team
from app.sports import feature_models,model_registry  # noqa
from app.sports.model_registry import ModelVersion
import json
from app.ml.trained_models import train_candidate

class TrainedModelTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine); self.db=Session(self.engine)
    def tearDown(self): self.db.close(); self.engine.dispose()
    def test_training_uses_separate_chronological_calibration_and_holdout_windows(self):
        home=Team(sport=Sport.football,name="Calibration Home")
        away=Team(sport=Sport.football,name="Calibration Away")
        self.db.add_all([home,away]); self.db.flush()
        start=datetime(2024,1,1,tzinfo=timezone.utc)
        outcomes=["home","draw","away"]
        for i in range(100):
            self.db.add(Match(sport=Sport.football,home_team_id=home.id,away_team_id=away.id,
                scheduled_at=start+timedelta(days=i),status=MatchStatus.completed,result=outcomes[i%3]))
        self.db.commit()
        result=train_candidate(self.db,"football")
        model=self.db.query(ModelVersion).filter_by(id=result["model_id"]).one()
        calibration_ids=json.loads(model.calibration_match_ids_json)
        test_ids=json.loads(model.test_match_ids_json)
        self.assertEqual(model.train_count+model.calibration_count+model.test_count,100)
        self.assertEqual(len(calibration_ids),model.calibration_count)
        self.assertEqual(len(test_ids),model.test_count)
        self.assertFalse(set(calibration_ids).intersection(test_ids))
        self.assertLess(model.train_cutoff,model.calibration_start)
        self.assertLess(model.calibration_cutoff,model.test_start)
        self.assertGreaterEqual(model.temperature,0.5)
        self.assertLessEqual(model.temperature,3.0)
        self.assertIsNotNone(model.calibration_log_loss)
        self.assertIsNotNone(model.calibration_brier)

    def test_training_requires_sufficient_real_completed_matches(self):
        a,b=Team(sport=Sport.cricket,name="A"),Team(sport=Sport.cricket,name="B")
        self.db.add_all([a,b]); self.db.flush()
        for i in range(8):
            self.db.add(Match(sport=Sport.cricket,home_team_id=a.id,away_team_id=b.id,
                scheduled_at=datetime.now(timezone.utc)+timedelta(days=i),status=MatchStatus.completed,
                result="home" if i%2==0 else "away"))
        self.db.commit()
        with self.assertRaisesRegex(ValueError,"at least 35"): train_candidate(self.db,"cricket")

if __name__=="__main__": unittest.main()
