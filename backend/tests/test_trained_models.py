import unittest
from datetime import datetime,timezone,timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database import Base
from app.models import Match,MatchStatus,Sport,Team
from app.sports import feature_models,model_registry  # noqa
from app.sports.model_registry import ModelVersion
from app.sports.feature_models import FeatureSnapshot
import json
from app.ml.trained_models import train_candidate, predict_with_champion, _vector
from app.sports.evidence import ingest_evidence, verify_evidence
from app.sports.evidence_models import MatchEvidence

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
        self.assertEqual(model.feature_set_version,"team-form-v4")
        sample_snapshot=self.db.query(FeatureSnapshot).filter_by(match_id=100,feature_set_version=model.feature_set_version).one()
        self.assertEqual(len(_vector(json.loads(sample_snapshot.features),"football",model.feature_set_version)),58)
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

    def test_existing_team_form_v1_champion_remains_predictable(self):
        home=Team(sport=Sport.football,name="Legacy Home")
        away=Team(sport=Sport.football,name="Legacy Away")
        self.db.add_all([home,away]); self.db.flush()
        target=Match(sport=Sport.football,home_team_id=home.id,away_team_id=away.id,
            scheduled_at=datetime(2027,1,1,tzinfo=timezone.utc),status=MatchStatus.scheduled)
        self.db.add(target); self.db.flush()
        model=ModelVersion(sport="football",model_name="Legacy model",model_version="legacy-v1-test",
            feature_set_version="team-form-v1",classes_json=json.dumps(["home","draw","away"]),
            test_match_ids_json="[]",means_json=json.dumps([0.0]*12),scales_json=json.dumps([1.0]*12),
            coefficients_json=json.dumps([[0.0]*12 for _ in range(3)]),intercepts_json=json.dumps([0.0]*3),
            temperature=1.0,train_count=20,test_count=20,log_loss=1.0,brier_score=0.6,
            status="champion",train_cutoff=datetime(2025,1,1,tzinfo=timezone.utc),
            test_start=datetime(2025,1,2,tzinfo=timezone.utc),created_at=datetime(2025,1,3,tzinfo=timezone.utc))
        self.db.add(model); self.db.commit()
        prediction=predict_with_champion(self.db,target.id)
        legacy_snapshot=self.db.query(FeatureSnapshot).filter_by(match_id=target.id,feature_set_version="team-form-v1").one()
        self.assertEqual(len(_vector(json.loads(legacy_snapshot.features),"football","team-form-v1")),12)
        self.assertEqual(prediction["model_version"],"legacy-v1-test")
        self.assertAlmostEqual(sum(prediction["probabilities"].values()),1.0,places=6)

    def test_existing_team_form_v2_champion_remains_predictable(self):
        home=Team(sport=Sport.football,name="Context Home")
        away=Team(sport=Sport.football,name="Context Away")
        self.db.add_all([home,away]); self.db.flush()
        target=Match(sport=Sport.football,home_team_id=home.id,away_team_id=away.id,
            scheduled_at=datetime(2027,1,1,tzinfo=timezone.utc),status=MatchStatus.scheduled)
        self.db.add(target); self.db.flush()
        model=ModelVersion(sport="football",model_name="Context model",model_version="context-v2-test",
            feature_set_version="team-form-v2",classes_json=json.dumps(["home","draw","away"]),
            test_match_ids_json="[]",means_json=json.dumps([0.0]*25),scales_json=json.dumps([1.0]*25),
            coefficients_json=json.dumps([[0.0]*25 for _ in range(3)]),intercepts_json=json.dumps([0.0]*3),
            temperature=1.0,train_count=20,test_count=20,log_loss=1.0,brier_score=0.6,
            status="champion",train_cutoff=datetime(2025,1,1,tzinfo=timezone.utc),
            test_start=datetime(2025,1,2,tzinfo=timezone.utc),created_at=datetime(2025,1,3,tzinfo=timezone.utc))
        self.db.add(model); self.db.commit()
        prediction=predict_with_champion(self.db,target.id)
        context_snapshot=self.db.query(FeatureSnapshot).filter_by(match_id=target.id,feature_set_version="team-form-v2").one()
        self.assertEqual(len(_vector(json.loads(context_snapshot.features),"football","team-form-v2")),25)
        self.assertEqual(prediction["model_version"],"context-v2-test")

    def test_v3_champion_uses_prediction_time_not_future_kickoff_for_evidence(self):
        home=Team(sport=Sport.football,name="Evidence Home")
        away=Team(sport=Sport.football,name="Evidence Away")
        self.db.add_all([home,away]); self.db.flush()
        now=datetime.now(timezone.utc)
        target=Match(sport=Sport.football,home_team_id=home.id,away_team_id=away.id,
            scheduled_at=now+timedelta(days=7),status=MatchStatus.scheduled)
        self.db.add(target); self.db.flush()
        model=ModelVersion(sport="football",model_name="Context v3",model_version="context-v3-test",
            feature_set_version="team-form-v3",classes_json=json.dumps(["home","draw","away"]),
            test_match_ids_json="[]",means_json=json.dumps([0.0]*42),scales_json=json.dumps([1.0]*42),
            coefficients_json=json.dumps([[0.0]*42 for _ in range(3)]),intercepts_json=json.dumps([0.0]*3),
            temperature=1.0,train_count=20,test_count=20,log_loss=1.0,brier_score=0.6,
            status="champion",train_cutoff=now-timedelta(days=90),
            test_start=now-timedelta(days=80),created_at=now-timedelta(days=70))
        self.db.add(model); self.db.commit()
        evidence=ingest_evidence(self.db,{
            "match_id":target.id,"evidence_type":"player_availability","subject_type":"team",
            "subject_key":str(home.id),"value":{"status":"injured"},"source_name":"club",
            "observed_at":now.isoformat(),"expires_at":(now+timedelta(days=8)).isoformat(),
            "confidence":0.95})
        self.db.commit()
        verify_evidence(self.db,evidence["id"])
        row=self.db.get(MatchEvidence,evidence["id"])
        row.verified_at=now+timedelta(hours=1)
        self.db.commit()
        prediction=predict_with_champion(self.db,target.id)
        snapshot=self.db.query(FeatureSnapshot).filter_by(
            match_id=target.id,feature_set_version="team-form-v3").one()
        features=json.loads(snapshot.features)
        self.assertEqual(len(_vector(features,"football","team-form-v3")),42)
        self.assertEqual(features["context"]["evidence_count"],0)
        snapshot_as_of=snapshot.as_of.replace(tzinfo=timezone.utc) if snapshot.as_of.tzinfo is None else snapshot.as_of
        self.assertLessEqual(snapshot_as_of,now+timedelta(seconds=2))
        self.assertEqual(prediction["model_version"],"context-v3-test")

    def test_training_requires_sufficient_real_completed_matches(self):
        a,b=Team(sport=Sport.cricket,name="A"),Team(sport=Sport.cricket,name="B")
        self.db.add_all([a,b]); self.db.flush()
        for i in range(8):
            self.db.add(Match(sport=Sport.cricket,home_team_id=a.id,away_team_id=b.id,
                scheduled_at=datetime.now(timezone.utc)+timedelta(days=i),status=MatchStatus.completed,
                result="home" if i%2==0 else "away"))
        self.db.commit()
        with self.assertRaisesRegex(ValueError,"at least 35"): train_candidate(self.db,"cricket")

    def test_v4_vector_encodes_cricket_format_gender_and_ball_configuration(self):
        team_features = {
            "win_rate": None, "average_scored": None, "average_conceded": None,
            "days_since_last_match": None, "matches_used": 0,
            "venue_win_rate": None, "competition_win_rate": None,
            "recent_form_momentum": None, "venue_matches_used": 0,
            "competition_matches_used": 0,
        }
        features = {
            "home": team_features, "away": team_features, "context": {},
            "match_context": {
                "match_format": "IT20", "gender": "female", "team_type": "international",
                "balls_per_over": 6, "scheduled_overs": 20,
                "format_known": 1.0, "gender_known": 1.0, "team_type_known": 1.0,
                "balls_per_over_known": 1.0, "metadata_completeness": 1.0,
            },
        }
        vector = _vector(features, "cricket", "team-form-v4")
        self.assertEqual(len(vector), 58)
        self.assertEqual(vector[45], 1.0)  # IT20 one-hot
        self.assertEqual(vector[49], 1.0)  # female one-hot
        self.assertEqual(vector[50], 1.0)  # international one-hot
        self.assertEqual(vector[52], 1.0)  # balls per over / 6
        self.assertAlmostEqual(vector[53], 0.4)  # scheduled overs / 50
        self.assertEqual(vector[-1], 1.0)  # metadata completeness


if __name__=="__main__": unittest.main()
