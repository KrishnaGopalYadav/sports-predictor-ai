import unittest
from datetime import datetime, timezone, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database import Base
from app.models import Match, MatchStatus, Sport, Team
from app.sports import platform_models  # noqa
from app.api.platform_routes import sync_fixtures, ingest_live_events, get_live_match, add_research_document, search_research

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
    def test_rag_document_and_lexical_retrieval(self):
        text="The team confirmed its starting lineup and reported player availability. The striker returned to training after the injury."
        added=add_research_document({"sport":"football","title":"Team update","source_name":"Official club","content":text},self.db)
        self.assertGreater(added["chunks"],0)
        result=search_research({"query":"striker injury training","sport":"football"},self.db)
        self.assertTrue(result["results"]); self.assertEqual(result["results"][0]["source_name"],"Official club")

if __name__=="__main__": unittest.main()
