import unittest
from datetime import datetime,timezone,timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database import Base
from app.models import Match,MatchStatus,Player,Sport,Team,Competition
from app.sports.models import CricketInnings,CricketBattingPerformance,FootballPlayerMatchStat  # noqa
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
        self.assertGreater(result["expected_value"],30.0)
        self.assertLess(result["expected_value"],40.0)
        self.assertEqual(result["status"],"experimental_shrunk_historical_rate")
        self.assertEqual(result["model_version"],"historical-player-shrinkage-v2")
        self.assertEqual(result["exposure_unit"],"balls_faced")
        self.assertEqual(len(result["source_match_ids"]),3)

    def test_football_forecast_uses_recency_and_shrinks_to_prior_competition_rate(self):
        home=Team(sport=Sport.football,name="Home FC")
        away=Team(sport=Sport.football,name="Away FC")
        self.db.add_all([home,away]); self.db.flush()
        competition=Competition(sport=Sport.football,name="Test League")
        self.db.add(competition); self.db.flush()
        player=Player(sport=Sport.football,name="Test Striker",team_id=home.id,role="forward")
        peer=Player(sport=Sport.football,name="Peer Striker",team_id=away.id,role="forward")
        self.db.add_all([player,peer]); self.db.flush()
        base=datetime(2024,1,1,tzinfo=timezone.utc)
        for i,goals in enumerate([1,2,0]):
            prior=Match(sport=Sport.football,home_team_id=home.id,away_team_id=away.id,
                competition_id=competition.id,scheduled_at=base+timedelta(days=i),
                status=MatchStatus.completed,result="home")
            self.db.add(prior); self.db.flush()
            self.db.add(FootballPlayerMatchStat(match_id=prior.id,player_id=player.id,
                team_id=home.id,minutes_played=90,goals=goals))
            self.db.add(FootballPlayerMatchStat(match_id=prior.id,player_id=peer.id,
                team_id=away.id,minutes_played=90,goals=0))
        target=Match(sport=Sport.football,home_team_id=home.id,away_team_id=away.id,
            competition_id=competition.id,scheduled_at=base+timedelta(days=5),
            status=MatchStatus.scheduled)
        self.db.add(target); self.db.flush()
        future=Match(sport=Sport.football,home_team_id=home.id,away_team_id=away.id,
            competition_id=competition.id,scheduled_at=base+timedelta(days=8),
            status=MatchStatus.completed,result="home")
        self.db.add(future); self.db.flush()
        self.db.add(FootballPlayerMatchStat(match_id=future.id,player_id=player.id,
            team_id=home.id,minutes_played=90,goals=20))
        self.db.commit()

        result=historical_player_forecast(player.id,{"match_id":target.id,"metric":"goals",
            "expected_minutes":90},self.db)
        self.assertEqual(result["sample_size"],3)
        self.assertNotIn(future.id,result["source_match_ids"])
        self.assertLess(result["expected_value"],result["unshrunk_player_rate"]*90)
        self.assertEqual(result["exposure_unit"],"minutes")
        self.assertEqual(result["model_version"],"historical-player-shrinkage-v2")


if __name__=="__main__": unittest.main()
