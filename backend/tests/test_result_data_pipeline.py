import unittest
from datetime import datetime,timezone,timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database import Base
from app.models import Match,MatchStatus,Sport,Team
from app.sports.models import FootballMatchStat,FootballPlayerMatchStat
from app.sports import feature_models  # noqa
from app.sports.platform_models import UserNotification,BackgroundJob  # noqa
from app.api.platform_routes import ingest_completed_result
from app.ml.feature_engineering import build_match_features

class CompletedResultPipelineTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine); self.db=Session(self.engine)
    def tearDown(self):
        self.db.close(); self.engine.dispose()
    def test_completed_scorecard_updates_player_history_and_future_features(self):
        home,away=Team(sport=Sport.football,name="Result Home"),Team(sport=Sport.football,name="Result Away")
        self.db.add_all([home,away]); self.db.flush()
        match=Match(sport=Sport.football,home_team_id=home.id,away_team_id=away.id,
            scheduled_at=datetime.now(timezone.utc),status=MatchStatus.live)
        self.db.add(match); self.db.commit()
        payload={"result_data":{"provider":"test_feed","match_stats":{"home_goals":2,"away_goals":1,"home_xg":1.8,"away_xg":0.7},
            "players":[{"player_name":"Scoring Forward","team_name":"Result Home","minutes_played":90,"goals":1,"assists":1,"shots":4,"shots_on_target":2}]}}
        result=ingest_completed_result(match.id,payload,None,self.db)
        self.assertEqual(result["status"],"completed")
        stat=self.db.query(FootballMatchStat).filter_by(match_id=match.id).one()
        player_stat=self.db.query(FootballPlayerMatchStat).filter_by(match_id=match.id).one()
        self.assertEqual(stat.home_goals,2); self.assertEqual(player_stat.goals,1)
        self.assertEqual(self.db.query(UserNotification).filter_by(match_id=match.id).count(),1)
        future=Match(sport=Sport.football,home_team_id=home.id,away_team_id=away.id,
            scheduled_at=datetime.now(timezone.utc)+timedelta(days=3),status=MatchStatus.scheduled)
        self.db.add(future); self.db.commit()
        features=build_match_features(self.db,future.id)
        self.assertEqual(features["home"]["average_scored"],2.0)
        self.assertEqual(features["away"]["average_conceded"],2.0)

if __name__=="__main__": unittest.main()
