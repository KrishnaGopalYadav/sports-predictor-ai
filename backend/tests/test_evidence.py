import unittest
from datetime import datetime, timezone, timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Match, MatchStatus, Sport, Team
from app.sports import models as sport_models  # noqa: F401
from app.sports.evidence_models import MatchEvidence
from app.sports.evidence import evidence_as_of, ingest_evidence, verify_evidence, evidence_review_queue, resolve_conflicted_evidence


class MatchEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.home = Team(sport=Sport.football, name="Evidence Home")
        self.away = Team(sport=Sport.football, name="Evidence Away")
        self.db.add_all([self.home, self.away])
        self.db.flush()
        self.match = Match(sport=Sport.football, home_team_id=self.home.id,
            away_team_id=self.away.id,
            scheduled_at=datetime(2026, 12, 10, 19, 0, tzinfo=timezone.utc),
            status=MatchStatus.scheduled)
        self.db.add(self.match)
        self.db.commit()
        self.payload = {
            "match_id": self.match.id,
            "evidence_type": "player_availability",
            "subject_type": "player",
            "subject_key": "player-42",
            "value": {"available": True, "status": "fit"},
            "source_name": "official-club-report",
            "source_url": "https://example.test/team-news",
            "source_external_id": "report-100",
            "published_at": "2026-12-01T08:00:00+00:00",
            "observed_at": "2026-12-01T09:00:00+00:00",
            "expires_at": "2026-12-31T23:59:00+00:00",
            "confidence": 0.95,
        }

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_pending_evidence_requires_review_and_obeys_as_of_time(self):
        created = ingest_evidence(self.db, self.payload)
        self.db.commit()
        self.assertEqual(created["status"], "pending")
        verified = verify_evidence(self.db, created["id"])
        self.db.commit()
        self.assertEqual(verified["status"], "verified")
        self.assertEqual(verified["verified_by"], "local_researcher")
        before_verification = verified["verified_at"] - timedelta(seconds=1)
        after_verification = verified["verified_at"] + timedelta(seconds=1)
        self.assertEqual(evidence_as_of(self.db, self.match.id, before_verification), [])
        self.assertEqual(len(evidence_as_of(self.db, self.match.id, after_verification)), 1)
        before_observation = datetime(2026, 12, 1, 8, 30, tzinfo=timezone.utc)
        self.assertEqual(evidence_as_of(self.db, self.match.id, before_observation), [])
        after_expiry = datetime(2027, 1, 1, tzinfo=timezone.utc)
        self.assertEqual(evidence_as_of(self.db, self.match.id, after_expiry), [])

    def test_duplicate_ingestion_is_idempotent(self):
        first = ingest_evidence(self.db, self.payload)
        self.db.commit()
        duplicate = ingest_evidence(self.db, self.payload)
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(first["id"], duplicate["id"])
        self.assertEqual(len(self.db.scalars(select(MatchEvidence)).all()), 1)

    def test_conflicting_values_are_quarantined(self):
        first = ingest_evidence(self.db, self.payload)
        self.db.commit()
        conflicting = dict(self.payload)
        conflicting["value"] = {"available": False, "status": "injured"}
        conflicting["source_name"] = "second-source"
        conflicting["source_external_id"] = "report-101"
        conflicting["observed_at"] = "2026-12-01T10:00:00+00:00"
        second = ingest_evidence(self.db, conflicting)
        self.db.commit()
        self.assertEqual(second["status"], "conflicted")
        stored = self.db.scalars(select(MatchEvidence).order_by(MatchEvidence.id)).all()
        self.assertEqual([row.status for row in stored], ["conflicted", "conflicted"])
        with self.assertRaises(ValueError):
            verify_evidence(self.db, first["id"])

    def test_conflict_review_accepts_one_source_and_rejects_its_sibling(self):
        first=ingest_evidence(self.db,self.payload)
        self.db.commit()
        conflicting=dict(self.payload)
        conflicting["value"]={"available":False,"status":"injured"}
        conflicting["source_name"]="second-source"
        conflicting["source_external_id"]="report-102"
        conflicting["observed_at"]="2026-12-01T10:00:00+00:00"
        second=ingest_evidence(self.db,conflicting)
        self.db.commit()
        queue=evidence_review_queue(self.db,"conflicted")
        self.assertEqual(len(queue),2)
        accepted=resolve_conflicted_evidence(self.db,first["id"],"accept","human-reviewer")
        self.db.commit()
        self.assertEqual(accepted["status"],"verified")
        self.assertEqual(accepted["verified_by"],"human-reviewer")
        rows=self.db.scalars(select(MatchEvidence).order_by(MatchEvidence.id)).all()
        self.assertEqual([row.status for row in rows],["verified","rejected"])
        self.assertEqual(len(evidence_as_of(self.db,self.match.id,datetime.now(timezone.utc))),1)

    def test_naive_timestamps_are_rejected(self):
        invalid = dict(self.payload, observed_at="2026-12-01T09:00:00")
        with self.assertRaises(ValueError):
            ingest_evidence(self.db, invalid)


if __name__ == "__main__":
    unittest.main()
