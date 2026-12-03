import unittest
from unittest.mock import patch
from datetime import datetime, timezone, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database import Base
from app.models import Match, MatchStatus, Sport, Team
from app.sports import platform_models  # noqa
from app.api.platform_routes import sync_fixtures, ingest_live_events, get_live_match, add_research_document, search_research, provider_status, create_match_evidence, verify_match_evidence, list_match_evidence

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

    def test_research_document_creates_pending_structured_evidence_and_review_routes(self):
        home,away=Team(sport=Sport.football,name="Evidence Home"),Team(sport=Sport.football,name="Evidence Away")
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
        self.assertEqual(verified["status"],"verified")
        listed=list_match_evidence(match.id,None,self.db)
        self.assertEqual(len(listed["evidence"]),1)
        self.assertEqual(listed["evidence"][0]["evidence_type"],"player_availability")

    def test_match_evidence_api_keeps_unverified_items_out_of_list(self):
        home,away=Team(sport=Sport.football,name="Evidence API Home"),Team(sport=Sport.football,name="Evidence API Away")
        self.db.add_all([home,away]); self.db.flush()
        match=Match(sport=Sport.football,home_team_id=home.id,away_team_id=away.id,
            scheduled_at=datetime.now(timezone.utc)+timedelta(days=2),status=MatchStatus.scheduled)
        self.db.add(match); self.db.commit()
        created=create_match_evidence(match.id,{
            "evidence_type":"weather","subject_type":"match","value":{"rain_probability":0.4},
            "source_name":"Weather provider","observed_at":datetime.now(timezone.utc).isoformat(),
            "confidence":0.8,
        },self.db)
        self.assertEqual(created["status"],"pending")
        self.assertEqual(list_match_evidence(match.id,None,self.db)["evidence"],[])
        verify_match_evidence(created["id"],"reviewer",self.db)
        self.assertEqual(len(list_match_evidence(match.id,None,self.db)["evidence"]),1)

    def test_rag_document_and_lexical_retrieval(self):
        text="The team confirmed its starting lineup and reported player availability. The striker returned to training after the injury."
        added=add_research_document({"sport":"football","title":"Team update","source_name":"Official club","content":text},self.db)
        self.assertGreater(added["chunks"],0)
        result=search_research({"query":"striker injury training","sport":"football"},self.db)
        self.assertTrue(result["results"]); self.assertEqual(result["results"][0]["source_name"],"Official club")

if __name__=="__main__": unittest.main()
