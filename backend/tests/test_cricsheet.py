import unittest
from datetime import datetime, timezone

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Match, MatchEvent, Player, Sport, Team
from app.sports.models import CricketInnings, ExternalIdentity, PlayerTeamAffiliation
from app.ingestion.cricsheet import (
    insert_player_team_affiliations, normalize_match, validate_match, persist_match,
)


class CricsheetNormalizationTests(unittest.TestCase):
    def setUp(self):
        self.payload = {
            "info": {
                "match_type": "T20",
                "dates": ["2024-01-01"],
                "teams": ["Alpha", "Beta"],
                "event": {"name": "Example T20 Cup"},
                "outcome": {"winner": "Alpha"},
                "venue": "Example Ground",
                "players": {"Alpha": ["A Batter"], "Beta": ["B Bowler"]},
            },
            "innings": [{
                "team": "Alpha",
                "overs": [{
                    "over": 0,
                    "deliveries": [
                        {"batter": "A Batter", "bowler": "B Bowler", "runs": {"total": 1, "batter": 1}},
                        {"batter": "A Batter", "bowler": "B Bowler", "runs": {"total": 0, "batter": 0}},
                    ],
                }],
            }],
        }

    def test_normalizes_match_and_delivery_count(self):
        item = normalize_match("match-001.json", self.payload)
        self.assertEqual(item["sport"], "cricket")
        self.assertEqual(item["format"], "T20")
        self.assertEqual(item["teams"], ["Alpha", "Beta"])
        self.assertEqual(item["winner"], "Alpha")
        self.assertEqual(item["delivery_count"], 2)
        self.assertEqual(item["players"], ["A Batter", "B Bowler"])
        self.assertEqual(validate_match(item), [])

    def test_rejects_unsupported_format(self):
        payload = dict(self.payload)
        payload["info"] = dict(self.payload["info"], match_type="The Hundred")
        item = normalize_match("match-odi.json", payload)
        self.assertIn("unsupported_match_format", validate_match(item))

    def test_accepts_abandoned_match_without_deliveries(self):
        payload = dict(self.payload, innings=[])
        payload["info"] = dict(self.payload["info"], outcome={"result": "no result"})
        item = normalize_match("abandoned.json", payload)
        self.assertEqual(item["delivery_count"], 0)
        self.assertEqual(validate_match(item), [])

    def test_rejects_match_with_missing_team(self):
        payload = dict(self.payload)
        payload["info"] = dict(self.payload["info"], teams=["Alpha"])
        with self.assertRaises(ValueError):
            normalize_match("bad.json", payload)



class CricsheetAffiliationPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine, autoflush=False)
        self.team = Team(sport=Sport.cricket, name="Alpha")
        self.player = Player(sport=Sport.cricket, name="A Batter")
        self.db.add_all([self.team, self.player])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_duplicate_roster_entries_are_collapsed_before_insert(self):
        effective_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
        row = {
            "sport": "cricket", "player_id": self.player.id, "team_id": self.team.id,
            "valid_from": effective_at, "source_provider": "cricsheet",
            "source_match_id": "match-1",
        }
        inserted = insert_player_team_affiliations(self.db, [row, dict(row)])
        self.db.commit()
        count = self.db.scalar(select(func.count()).select_from(PlayerTeamAffiliation))
        self.assertEqual(inserted, 1)
        self.assertEqual(count, 1)

    def test_reingestion_and_same_day_match_are_idempotent(self):
        effective_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
        first = {
            "sport": "cricket", "player_id": self.player.id, "team_id": self.team.id,
            "valid_from": effective_at, "source_provider": "cricsheet",
            "source_match_id": "match-1",
        }
        second = dict(first, source_match_id="match-2")
        self.assertEqual(insert_player_team_affiliations(self.db, [first]), 1)
        self.db.commit()
        self.assertEqual(insert_player_team_affiliations(self.db, [second]), 0)
        self.db.commit()
        count = self.db.scalar(select(func.count()).select_from(PlayerTeamAffiliation))
        self.assertEqual(count, 1)


class CricsheetPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_persists_extended_match_metadata_and_registry_player_ids(self):
        payload = {
            "info": {
                "match_type": "IT20", "gender": "female", "team_type": "international",
                "balls_per_over": 6, "overs": 20, "dates": ["2025-01-01", "2025-01-02"],
                "teams": ["Women Alpha", "Women Beta"],
                "event": {"name": "Women's International Series", "season": "2024/25"},
                "outcome": {"winner": "Women Alpha"},
                "players": {"Women Alpha": ["A Batter"], "Women Beta": ["B Bowler"]},
                "registry": {"people": {"A Batter": "a1b2c3d4", "B Bowler": "b1c2d3e4"}},
            },
            "innings": [{
                "team": "Women Alpha",
                "overs": [{"over": 0, "deliveries": [
                    {"batter": "A Batter", "bowler": "B Bowler", "runs": {"total": 1, "batter": 1}},
                ]}],
            }, {
                "team": "Women Beta", "super_over": True,
                "overs": [{"over": 0, "deliveries": [
                    {"batter": "B Bowler", "bowler": "A Batter", "runs": {"total": 2, "batter": 2}},
                ]}],
            }],
        }
        item = normalize_match("registry-match-1.json", payload)
        self.assertEqual(validate_match(item), [])
        self.assertTrue(persist_match(self.db, item))
        self.db.commit()

        match = self.db.query(Match).one()
        self.assertEqual(match.match_format, "IT20")
        self.assertEqual(match.gender, "female")
        self.assertEqual(match.team_type, "international")
        self.assertEqual(match.balls_per_over, 6)
        self.assertEqual(match.scheduled_overs, 20)
        self.assertEqual(match.match_end_date.isoformat(), "2025-01-02")
        self.assertEqual(self.db.query(CricketInnings).count(), 2)
        self.assertEqual(self.db.query(CricketInnings).filter_by(is_super_over=True).count(), 1)
        self.assertEqual(self.db.query(ExternalIdentity).filter_by(entity_type="player").count(), 2)

        # Simulate an older imported row missing the newly normalized metadata/registry IDs.
        self.db.query(ExternalIdentity).filter_by(entity_type="player").delete(synchronize_session=False)
        match.match_format = None
        match.gender = None
        match.team_type = None
        match.balls_per_over = None
        match.scheduled_overs = None
        match.match_end_date = None
        self.db.query(CricketInnings).filter_by(is_super_over=True).update({"is_super_over": False})
        self.db.commit()

        self.assertFalse(persist_match(self.db, item))
        self.db.commit()
        self.assertEqual(self.db.query(Match).count(), 1)
        self.assertEqual(match.match_format, "IT20")
        self.assertEqual(match.gender, "female")
        self.assertEqual(match.team_type, "international")
        self.assertEqual(match.balls_per_over, 6)
        self.assertEqual(match.scheduled_overs, 20)
        self.assertEqual(match.match_end_date.isoformat(), "2025-01-02")
        self.assertEqual(self.db.query(CricketInnings).count(), 2)
        self.assertEqual(self.db.query(CricketInnings).filter_by(is_super_over=True).count(), 1)
        self.assertEqual(self.db.query(MatchEvent).filter_by(event_type="delivery").count(), 2)
        self.assertEqual(self.db.query(ExternalIdentity).filter_by(entity_type="player").count(), 2)


if __name__ == "__main__":
    unittest.main()
