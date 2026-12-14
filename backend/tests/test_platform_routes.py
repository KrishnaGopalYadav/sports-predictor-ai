import json
import unittest
from unittest.mock import patch
from datetime import datetime, timezone, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database import Base
from app.models import Match, MatchStatus, Sport, Team, Prediction, Player, Competition, Venue, MatchEvent
from app.sports import platform_models  # noqa
from app.sports.platform_models import LivePredictionSnapshot, BackgroundJob, ProviderSync
from app.sports.platform_models import LivePredictionSnapshot
from app.sports.models import ExternalIdentity, CricketInnings, CricketBattingPerformance, CricketBowlingPerformance, FootballMatchStat, FootballPlayerMatchStat
from app.api.platform_routes import sync_fixtures, ingest_live_events, get_live_match, add_research_document, search_research, provider_status, data_coverage, create_match_evidence, verify_match_evidence, list_match_evidence, get_evidence_review_queue, resolve_match_evidence, _live_probs

class PlatformRouteTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine); self.db=Session(self.engine)
    def tearDown(self):
        self.db.close(); self.engine.dispose()
    def test_fixture_sync_is_idempotent(self):
        fixture={"external_id":"fx-1","scheduled_at":(datetime.now(timezone.utc)+timedelta(days=2)).isoformat(),
            "home_team":"Alpha","away_team":"Beta","competition":"League","season":"2026"}
        first=sync_fixtures({"provider":"test","sport":"football","fixtures":[fixture]},None,self.db)
        second=sync_fixtures({"provider":"test","sport":"football","fixtures":[fixture]},None,self.db)
        self.assertEqual(first["created"],1); self.assertEqual(second["created"],0); self.assertEqual(second["updated"],1)
    def test_stale_fixture_sync_cannot_reopen_completed_match(self):
        kickoff=(datetime.now(timezone.utc)-timedelta(days=1)).isoformat()
        completed={"external_id":"terminal-1","scheduled_at":kickoff,
            "home_team":"Final Home","away_team":"Final Away","competition":"League",
            "status":"completed","result":"home"}
        first=sync_fixtures({"provider":"test","sport":"football","fixtures":[completed]},None,self.db)
        self.assertEqual(first["created"],1)
        stale=dict(completed,status="scheduled",result=None,
            scheduled_at=(datetime.now(timezone.utc)+timedelta(days=3)).isoformat())
        second=sync_fixtures({"provider":"test","sport":"football","fixtures":[stale]},None,self.db)
        match=self.db.query(Match).filter_by(external_id="test:terminal-1").one()
        self.assertEqual(match.status,MatchStatus.completed)
        self.assertEqual(match.result,"home")
        stored_kickoff=match.scheduled_at.replace(tzinfo=timezone.utc) if match.scheduled_at.tzinfo is None else match.scheduled_at
        self.assertEqual(stored_kickoff.isoformat(),kickoff)
        self.assertEqual(second["status_regressions_prevented"],1)

    def test_fixture_completion_queues_live_snapshot_evaluation(self):
        home,away=Team(sport=Sport.football,name="Eval Home"),Team(sport=Sport.football,name="Eval Away")
        self.db.add_all([home,away]); self.db.flush()
        kickoff=(datetime.now(timezone.utc)-timedelta(hours=2)).isoformat()
        match=Match(sport=Sport.football,external_id="test:eval-fixture",home_team_id=home.id,
            away_team_id=away.id,scheduled_at=datetime.fromisoformat(kickoff),
            status=MatchStatus.scheduled)
        self.db.add(match); self.db.flush()
        self.db.add(LivePredictionSnapshot(match_id=match.id,state_version=1,model_version="live-v1",
            probability_home=0.6,probability_draw=0.2,probability_away=0.2,feature_snapshot="{}",
            status="experimental",created_at=datetime.now(timezone.utc)-timedelta(minutes=30)))
        self.db.commit()
        sync_fixtures({"provider":"test","sport":"football","fixtures":[{
            "external_id":"eval-fixture","scheduled_at":kickoff,
            "home_team":"Eval Home","away_team":"Eval Away","status":"completed","result":"home"
        }]},None,self.db)
        job=self.db.query(BackgroundJob).filter_by(job_type="live_prediction_evaluation").one()
        self.assertEqual(job.status,"queued")
        self.assertEqual(json.loads(job.payload)["match_id"],match.id)

    def test_live_event_dedup_and_prediction(self):
        home,away=Team(sport=Sport.football,name="Home"),Team(sport=Sport.football,name="Away")
        self.db.add_all([home,away]); self.db.flush()
        match=Match(sport=Sport.football,home_team_id=home.id,away_team_id=away.id,
            scheduled_at=datetime.now(timezone.utc),status=MatchStatus.scheduled)
        self.db.add(match); self.db.commit()
        event={"external_event_id":"e1","occurred_at":datetime.now(timezone.utc).isoformat(),
            "event_type":"score_update","state":{"home_score":1,"away_score":0,"minute":32}}
        result=ingest_live_events(match.id,{"provider":"test","events":[event]},None,self.db)
        self.assertEqual(result["events_inserted"],1)
        duplicate=ingest_live_events(match.id,{"provider":"test","events":[event]},None,self.db)
        self.assertEqual(duplicate["duplicates"],1)
        live=get_live_match(match.id,self.db)
        self.assertTrue(live["available"]); self.assertIsNotNone(live["prediction"])

    def test_live_probability_uses_frozen_pre_match_prediction_as_prior(self):
        home,away=Team(sport=Sport.football,name="Prior Home"),Team(sport=Sport.football,name="Prior Away")
        self.db.add_all([home,away]); self.db.flush()
        now=datetime.now(timezone.utc)
        match=Match(sport=Sport.football,home_team_id=home.id,away_team_id=away.id,
            scheduled_at=now-timedelta(hours=1),status=MatchStatus.live)
        self.db.add(match); self.db.flush()
        prior=Prediction(match_id=match.id,model_version="football-prior-v3",
            created_at=now-timedelta(hours=2),feature_snapshot="{}",
            probability_home=0.8,probability_draw=0.1,probability_away=0.1)
        self.db.add(prior); self.db.commit()
        state={"home_score":0,"away_score":0,"minute":1}
        event={"external_event_id":"prior-event-1","occurred_at":now.isoformat(),
            "event_type":"score_update","state":state}
        result=ingest_live_events(match.id,{"provider":"test","events":[event]},None,self.db)
        baseline=_live_probs("football",state)
        self.assertTrue(result["pre_match_prior_used"])
        self.assertEqual(result["pre_match_prediction_id"],prior.id)
        self.assertGreater(result["probabilities"]["home"],baseline["home"])
        self.assertLess(result["probabilities"]["away"],baseline["away"])
        snapshot=self.db.query(LivePredictionSnapshot).filter_by(match_id=match.id).one()
        self.assertEqual(snapshot.model_version,"inplay-prior-adjusted-heuristic-v2")
        features=json.loads(snapshot.feature_snapshot)
        self.assertEqual(features["pre_match_prior"]["prediction_id"],prior.id)
        live=get_live_match(match.id,self.db)
        self.assertTrue(live["prediction"]["pre_match_prior_used"])
        self.assertEqual(live["prediction"]["pre_match_prediction_id"],prior.id)

    def test_provider_status_reports_configuration_without_secrets(self):
        env = {
            "CRICKET_FIXTURE_FEED_URL": "https://feed.example/cricket/fixtures",
            "CRICKET_PROVIDER_TOKEN": "do-not-return-this",
            "CRICKET_LIVE_FEED_URL_TEMPLATE": "https://feed.example/matches/{external_id}/live",
            "FOOTBALL_FIXTURE_FEED_URL": "",
            "FOOTBALL_PROVIDER_TOKEN": "",
            "FOOTBALL_LIVE_FEED_URL_TEMPLATE": "",
            "RESEARCH_FEED_URL": "",
        }
        with patch.dict("os.environ", env, clear=False):
            result = provider_status(self.db)
        cricket = next(item for item in result["providers"] if item["sport"] == "cricket")
        football = next(item for item in result["providers"] if item["sport"] == "football")
        self.assertTrue(cricket["fixtures"]["configured"])
        self.assertEqual(cricket["fixtures"]["status"], "configured_never_synced")
        self.assertTrue(cricket["live"]["token_configured"])
        self.assertEqual(football["fixtures"]["status"], "not_configured")
        self.assertFalse(result["secrets_exposed"])
        self.assertNotIn("do-not-return-this", str(result))

    def test_evidence_review_queue_and_resolution_routes(self):
        home,away=Team(sport=Sport.football,name="Review Home"),Team(sport=Sport.football,name="Review Away")
        self.db.add_all([home,away]); self.db.flush()
        match=Match(sport=Sport.football,home_team_id=home.id,away_team_id=away.id,
            scheduled_at=datetime.now(timezone.utc)+timedelta(days=2),status=MatchStatus.scheduled)
        self.db.add(match); self.db.commit()
        base={"evidence_type":"player_availability","subject_type":"team","subject_key":str(home.id),
            "source_name":"source-one","observed_at":datetime.now(timezone.utc).isoformat(),
            "value":{"status":"fit"},"confidence":0.9}
        first=create_match_evidence(match.id,base,self.db)
        second_payload=dict(base,source_name="source-two",value={"status":"injured"})
        second=create_match_evidence(match.id,second_payload,self.db)
        queue=get_evidence_review_queue("conflicted",100,self.db)
        self.assertEqual(len(queue["items"]),2)
        accepted=resolve_match_evidence(first["id"],"accept","reviewer",self.db)
        self.assertEqual(accepted["status"],"verified")
        self.assertEqual(accepted["verified_by"],"reviewer")
        remaining=get_evidence_review_queue("conflicted",100,self.db)
        self.assertEqual(remaining["items"],[])

    def test_rag_document_creates_pending_structured_evidence(self):
        home,away=Team(sport=Sport.football,name="Structured Home"),Team(sport=Sport.football,name="Structured Away")
        self.db.add_all([home,away]); self.db.flush()
        match=Match(sport=Sport.football,home_team_id=home.id,away_team_id=away.id,
            scheduled_at=datetime.now(timezone.utc)+timedelta(days=3),status=MatchStatus.scheduled)
        self.db.add(match); self.db.commit()
        added=add_research_document({
            "sport":"football","match_id":match.id,"title":"Official availability update",
            "source_name":"Official club","source_url":"https://example.test/availability",
            "content":"The club has published its confirmed availability update for the upcoming match.",
            "structured_evidence":[{
                "evidence_type":"player_availability","subject_type":"team","subject_key":str(home.id),
                "value":{"status":"injured"},"confidence":0.95,
                "expires_at":(datetime.now(timezone.utc)+timedelta(days=4)).isoformat(),
            }],
        },self.db)
        self.assertEqual(added["structured_evidence_created"],1)
        evidence_id=added["structured_evidence"][0]["id"]
        self.assertEqual(added["structured_evidence"][0]["status"],"pending")
        verified=verify_match_evidence(evidence_id,"reviewer",self.db)
        self.assertEqual(verified["verified_by"],"reviewer")
        self.assertEqual(len(list_match_evidence(match.id,None,self.db)["evidence"]),1)

    def test_rag_document_and_lexical_retrieval(self):
        text="The team confirmed its starting lineup and reported player availability. The striker returned to training after the injury."
        added=add_research_document({"sport":"football","title":"Team update","source_name":"Official club","content":text},self.db)
        self.assertGreater(added["chunks"],0)
        result=search_research({"query":"striker injury training","sport":"football"},self.db)
        self.assertTrue(result["results"]); self.assertEqual(result["results"][0]["source_name"],"Official club")


    def test_data_coverage_reports_observed_cricket_and_football_records(self):
        now = datetime.now(timezone.utc)
        cricket_home = Team(sport=Sport.cricket, name="Coverage Cricket Home")
        cricket_away = Team(sport=Sport.cricket, name="Coverage Cricket Away")
        football_home = Team(sport=Sport.football, name="Coverage Football Home")
        football_away = Team(sport=Sport.football, name="Coverage Football Away")
        cricket_comp = Competition(sport=Sport.cricket, name="Coverage ODI", season="2026")
        cricket_venue = Venue(sport=Sport.cricket, name="Coverage Ground")
        self.db.add_all([cricket_home, cricket_away, football_home, football_away, cricket_comp, cricket_venue])
        self.db.flush()

        cricket_match = Match(sport=Sport.cricket, external_id="cricsheet:coverage-1",
            competition_id=cricket_comp.id, venue_id=cricket_venue.id,
            home_team_id=cricket_home.id, away_team_id=cricket_away.id,
            scheduled_at=now-timedelta(days=1), status=MatchStatus.completed, result="home",
            match_format="ODI", gender="male", team_type="international",
            balls_per_over=6, scheduled_overs=50)
        football_match = Match(sport=Sport.football, external_id="statsbomb:coverage-1",
            home_team_id=football_home.id, away_team_id=football_away.id,
            scheduled_at=now-timedelta(days=1), status=MatchStatus.completed, result="home")
        football_no_events = Match(sport=Sport.football, external_id="statsbomb:coverage-2",
            home_team_id=football_home.id, away_team_id=football_away.id,
            scheduled_at=now-timedelta(days=2), status=MatchStatus.completed, result="draw")
        self.db.add_all([cricket_match, football_match, football_no_events])
        self.db.flush()

        batter = Player(sport=Sport.cricket, name="Coverage Batter", team_id=cricket_home.id)
        bowler = Player(sport=Sport.cricket, name="Coverage Bowler", team_id=cricket_away.id)
        football_player = Player(sport=Sport.football, name="Coverage Footballer", team_id=football_home.id)
        self.db.add_all([batter, bowler, football_player])
        self.db.flush()

        innings = CricketInnings(match_id=cricket_match.id, innings_number=1,
            batting_team_id=cricket_home.id, runs=120, wickets=4, legal_balls=120, extras=5)
        self.db.add(innings)
        self.db.flush()
        self.db.add_all([
            CricketBattingPerformance(innings_id=innings.id, player_id=batter.id,
                runs=60, balls_faced=45, fours=6, sixes=2),
            CricketBowlingPerformance(innings_id=innings.id, player_id=bowler.id,
                legal_balls=24, runs_conceded=30, wickets=2),
            MatchEvent(match_id=cricket_match.id, sequence_no=1, event_type="delivery",
                payload=json.dumps({"over": 0, "ball": 1, "runs": 1})),
            ExternalIdentity(provider="cricsheet", sport="cricket", entity_type="match",
                external_id="coverage-1", internal_id=cricket_match.id, created_at=now),
            ProviderSync(provider="cricsheet", sport="cricket", sync_type="historical_import",
                status="completed", records_seen=1, records_created=1, records_updated=0,
                detail="{}", started_at=now, finished_at=now),
            FootballMatchStat(match_id=football_match.id, home_goals=2, away_goals=1,
                home_xg=1.4, away_xg=0.5, source_provider="statsbomb"),
            FootballMatchStat(match_id=football_no_events.id, home_goals=0, away_goals=0,
                home_xg=None, away_xg=None, source_provider="statsbomb"),
            MatchEvent(match_id=football_match.id, sequence_no=1, event_type="Shot",
                payload=json.dumps({"type": "Shot", "statsbomb_xg": 0.8})),
            FootballPlayerMatchStat(match_id=football_match.id, player_id=football_player.id,
                team_id=football_home.id, minutes_played=90, goals=1),
        ])
        self.db.commit()

        report = data_coverage(self.db)
        cricket = report["sports"]["cricket"]
        football = report["sports"]["football"]
        self.assertEqual(cricket["matches"]["completed"], 1)
        self.assertEqual(cricket["match_metadata_breakdown"][0]["match_format"], "ODI")
        self.assertEqual(cricket["match_metadata_breakdown"][0]["gender"], "male")
        self.assertEqual(cricket["match_metadata_breakdown"][0]["team_type"], "international")
        self.assertEqual(cricket["structured_data"]["innings"], 1)
        self.assertEqual(cricket["structured_data"]["batting_performances"], 1)
        self.assertEqual(cricket["structured_data"]["bowling_performances"], 1)
        self.assertEqual(cricket["structured_data"]["delivery_events"], 1)
        self.assertEqual(cricket["structured_data"]["completed_match_scorecard_coverage_pct"], 100.0)
        self.assertEqual(cricket["provider_identities"][0]["provider"], "cricsheet")
        self.assertEqual(cricket["provider_syncs"][0]["records_seen"], 1)
        self.assertEqual(football["matches"]["completed"], 2)
        self.assertEqual(football["structured_data"]["match_stat_records"], 2)
        self.assertEqual(football["structured_data"]["player_match_stat_records"], 1)
        self.assertEqual(football["structured_data"]["event_records"], 1)
        self.assertEqual(football["structured_data"]["completed_matches_with_events"], 1)
        self.assertEqual(football["structured_data"]["completed_matches_without_events"], 1)
        self.assertEqual(football["structured_data"]["completed_match_event_coverage_pct"], 50.0)
        self.assertEqual(football["structured_data"]["completed_matches_with_xg"], 1)
        self.assertEqual(football["structured_data"]["completed_match_xg_coverage_pct"], 50.0)
        self.assertEqual(football["structured_data"]["completed_matches_with_player_stats"], 1)
        self.assertEqual(football["structured_data"]["completed_match_player_stat_coverage_pct"], 50.0)
        self.assertEqual(football["structured_data"]["completed_match_stat_coverage_pct"], 100.0)
        self.assertIn("do not prove completeness", report["limitations"][0])

if __name__=="__main__": unittest.main()