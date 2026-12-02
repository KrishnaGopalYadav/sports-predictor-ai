import unittest
from datetime import datetime,timezone,timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database import Base
from app.models import Match,MatchStatus,Sport,Team
from app.sports import feature_models,model_registry  # noqa
from app.ml.trained_models import train_candidate

class TrainedModelTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine); self.db=Session(self.engine)
    def tearDown(self): self.db.close(); self.engine.dispose()
    def test_training_requires_sufficient_real_completed_matches(self):
        a,b=Team(sport=Sport.cricket,name="A"),Team(sport=Sport.cricket,name="B")
        self.db.add_all([a,b]); self.db.flush()
        for i in range(8):
            self.db.add(Match(sport=Sport.cricket,home_team_id=a.id,away_team_id=b.id,
                scheduled_at=datetime.now(timezone.utc)+timedelta(days=i),status=MatchStatus.completed,
                result="home" if i%2==0 else "away"))
        self.db.commit()
        with self.assertRaisesRegex(ValueError,"at least 30"): train_candidate(self.db,"cricket")

if __name__=="__main__": unittest.main()
