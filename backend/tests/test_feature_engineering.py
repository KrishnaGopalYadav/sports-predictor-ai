import unittest
from datetime import datetime, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Match, MatchStatus, Sport, Team
from app.ml.feature_engineering import build_match_features
from app.sports import models as sport_models  # noqa: F401
from app.sports.feature_models import FeatureSnapshot


class TimeAwareFeatureTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.home = Team(sport=Sport.football, name="Home FC")
        self.away = Team(sport=Sport.football, name="Away FC")
        self.other_home = Team(sport=Sport.football, name="Other Home")
        self.other_away = Team(sport=Sport.football, name="Other Away")
        self.db.add_all([self.home, self.away, self.other_home, self.other_away])
        self.db.flush()

        def match(home, away, day, result, status=MatchStatus.completed):
            row = Match(
                sport=Sport.football,
                home_team_id=home.id,
                away_team_id=away.id,
                scheduled_at=datetime(2024, 1, day, tzinfo=timezone.utc),
                status=status,
                result=result,
            )
            self.db.add(row)
            self.db.flush()
            return row

        self.home_prior = match(self.home, self.other_away, 1, "home")
        self.away_prior = match(self.other_home, self.away, 5, "away")
        self.target = match(self.home, self.away, 10, None, MatchStatus.scheduled)
        self.future = match(self.home, self.away, 20, "home")
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_snapshot_uses_only_completed_matches_before_target(self):
        result = build_match_features(self.db, self.target.id, lookback=5)
        self.assertEqual(result["source_match_ids"], [self.home_prior.id, self.away_prior.id])
        self.assertNotIn(self.target.id, result["source_match_ids"])
        self.assertNotIn(self.future.id, result["source_match_ids"])
        self.assertEqual(result["home"]["wins"], 1)
        self.assertEqual(result["away"]["wins"], 1)
        self.assertEqual(result["home"]["matches_used"], 1)
        self.assertEqual(result["leakage_policy"],
            "completed_matches_only_and_scheduled_at_strictly_before_target")
        self.assertEqual(result["source_cutoff_at"], "2024-01-05T00:00:00")

    def test_snapshot_is_upserted_for_same_match_and_version(self):
        first = build_match_features(self.db, self.target.id)
        self.db.commit()
        second = build_match_features(self.db, self.target.id)
        self.db.commit()
        rows = self.db.scalars(select(FeatureSnapshot).where(
            FeatureSnapshot.match_id == self.target.id)).all()
        self.assertEqual(len(rows), 1)
        self.assertEqual(first["snapshot_id"], second["snapshot_id"])

    def test_invalid_lookback_is_rejected(self):
        with self.assertRaises(ValueError):
            build_match_features(self.db, self.target.id, lookback=0)


if __name__ == "__main__":
    unittest.main()
