import unittest
from datetime import datetime,timezone,timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database import Base
from app.models import Match,MatchStatus,Player,Sport,Team
from app.sports.models import CricketInnings,CricketBattingPerformance  # noqa
from app.sports.learning_models import PlayerPrediction,LearningEvent  # noqa
from app.api.player_routes import historical_player_forecast

class PlayerHistoryTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine); self.db=Session(self.engine)
    def tearDown(self):
        self.db.close(); self.engine.dispose()
    def test_cricket_forecast_uses_only_prior_completed_performances(self):
        home=Team(sport=Sport.cricket,name="Home XI"); away=Team(sport=Sport.cricket,name="Away XI")
        self.db.add_all([home,away]); self.db.flush()
        player=Player(sport=Sport.cricket,name="Test Batter",team_id=home.id,role="batter")
        self.db.add(player); self.db.flush()
        base=datetime.now(timezone.utc)
        for i,runs in enumerate([20,30,40]):
            match=Match(sport=Sport.cricket,home_team_id=home.id,away_team_id=away.id,
                scheduled_at=base+timedelta(days=i),status=MatchStatus.completed,result="Home XI")
            self.db.add(match); self.db.flush()
            innings=CricketInnings(match_id=match.id,innings_number=1,batting_team_id=home.id,runs=runs,wickets=2,legal_balls=120)
            self.db.add(innings); self.db.flush()
            self.db.add(CricketBattingPerformance(innings_id=innings.id,player_id=player.id,runs=runs,balls_faced=20))
        target=Match(sport=Sport.cricket,home_team_id=home.id,away_team_id=away.id,
            scheduled_at=base+timedelta(days=5),status=MatchStatus.scheduled)
        self.db.add(target); self.db.commit()
        result=historical_player_forecast(player.id,{"match_id":target.id,"role":"batter","metric":"runs"},self.db)
        self.assertEqual(result["sample_size"],3)
        self.assertAlmostEqual(result["expected_value"],30.0)
        self.assertEqual(result["status"],"experimental_historical_rate_baseline")
        self.assertEqual(len(result["source_match_ids"]),3)

if __name__=="__main__": unittest.main()
