import unittest
from datetime import datetime, timezone, timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Match, MatchStatus, Sport, Team, Venue, Competition
from app.ml.feature_engineering import build_match_features
from app.sports.evidence import ingest_evidence, verify_evidence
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

    def test_venue_and_competition_features_use_only_prior_completed_matches(self):
        venue = Venue(sport=Sport.football, name="Context Stadium")
        competition = Competition(sport=Sport.football, name="Context League")
        self.db.add_all([venue, competition])
        self.db.flush()
        for match in (self.home_prior, self.away_prior, self.target, self.future):
            match.venue_id = venue.id
            match.competition_id = competition.id
        self.db.commit()

        result = build_match_features(self.db, self.target.id, lookback=5)
        self.assertEqual(result["home"]["venue_matches_used"], 1)
        self.assertEqual(result["home"]["venue_win_rate"], 1.0)
        self.assertEqual(result["away"]["venue_matches_used"], 1)
        self.assertEqual(result["away"]["competition_matches_used"], 1)
        self.assertEqual(result["home"]["competition_matches_used"], 1)
        self.assertNotIn(self.future.id, result["source_match_ids"])
        self.assertIn(self.home_prior.id, result["source_match_ids"])
        self.assertIn(self.away_prior.id, result["source_match_ids"])

    def test_legacy_feature_version_can_be_rebuilt_without_overwriting_v2(self):
        legacy = build_match_features(self.db, self.target.id, feature_set_version="team-form-v1")
        current = build_match_features(self.db, self.target.id, feature_set_version="team-form-v2")
        self.assertEqual(legacy["feature_set_version"], "team-form-v1")
        self.assertEqual(current["feature_set_version"], "team-form-v2")
        rows = self.db.scalars(select(FeatureSnapshot).where(
            FeatureSnapshot.match_id == self.target.id)).all()
        self.assertEqual({row.feature_set_version for row in rows}, {"team-form-v1", "team-form-v2"})

    def test_v3_uses_only_verified_evidence_available_at_prediction_time(self):
        now=datetime.now(timezone.utc)
        target=Match(sport=Sport.football,home_team_id=self.home.id,away_team_id=self.away.id,
            scheduled_at=now+timedelta(days=7),status=MatchStatus.scheduled)
        self.db.add(target); self.db.commit()
        common={"match_id":target.id,"published_at":(now-timedelta(days=1)).isoformat(),
            "observed_at":(now-timedelta(days=1)).isoformat(),
            "expires_at":(now+timedelta(days=14)).isoformat(),"confidence":0.95}
        submissions=[
            dict(common,evidence_type="player_availability",subject_type="team",subject_key=str(self.home.id),
                value={"status":"injured"},source_name="official-club-report"),
            dict(common,evidence_type="lineup_confirmation",subject_type="team",subject_key=str(self.home.id),
                value={"status":"confirmed"},source_name="official-lineup"),
            dict(common,evidence_type="weather",subject_type="match",subject_key=str(target.id),
                value={"rain_probability":70,"wind_kph":30},source_name="weather-service"),
            dict(common,evidence_type="toss_result",subject_type="match",subject_key=str(target.id),
                value={"winner":"home","decision":"bat"},source_name="official-toss"),
        ]
        verified=[]
        for submission in submissions:
            item=ingest_evidence(self.db,submission)
            self.db.commit()
            verified.append(verify_evidence(self.db,item["id"]))
            self.db.commit()
        before=min(item["verified_at"] for item in verified)-timedelta(seconds=1)
        after=max(item["verified_at"] for item in verified)+timedelta(seconds=1)
        before_features=build_match_features(self.db,target.id,feature_set_version="team-form-v3",as_of=before)
        self.assertEqual(before_features["context"]["evidence_count"],0)
        after_features=build_match_features(self.db,target.id,feature_set_version="team-form-v3",as_of=after)
        context=after_features["context"]
        self.assertEqual(context["home_absence_score"],1.0)
        self.assertGreater(context["home_availability_coverage"],0)
        self.assertEqual(context["away_absence_score"],0.0)
        self.assertEqual(context["home_lineup_confirmed"],1.0)
        self.assertEqual(context["home_lineup_known"],1.0)
        self.assertEqual(context["rain_probability"],0.7)
        self.assertEqual(context["wind_kph"],30.0)
        self.assertEqual(context["weather_known"],1.0)
        self.assertEqual(context["toss_winner_home"],1.0)
        self.assertEqual(context["toss_decision_bat"],1.0)
        self.assertEqual(context["toss_known"],1.0)
        self.assertEqual(context["evidence_count"],4)
        self.assertEqual(len(after_features["context_evidence"]),4)

    def test_explicit_prediction_as_of_excludes_later_completed_matches(self):
        now=datetime.now(timezone.utc)
        target=Match(sport=Sport.football,home_team_id=self.home.id,away_team_id=self.away.id,
            scheduled_at=now+timedelta(days=7),status=MatchStatus.scheduled)
        self.db.add(target); self.db.flush()
        later=Match(sport=Sport.football,home_team_id=self.home.id,away_team_id=self.other_away.id,
            scheduled_at=now+timedelta(days=2),status=MatchStatus.completed,result="home")
        self.db.add(later); self.db.commit()
        at_prediction=build_match_features(self.db,target.id,feature_set_version="team-form-v3",
            as_of=now+timedelta(days=1))
        at_kickoff=build_match_features(self.db,target.id,feature_set_version="team-form-v3")
        self.assertNotIn(later.id,at_prediction["source_match_ids"])
        self.assertIn(later.id,at_kickoff["source_match_ids"])

    def test_invalid_lookback_is_rejected(self):
        with self.assertRaises(ValueError):
            build_match_features(self.db, self.target.id, lookback=0)


if __name__ == "__main__":
    unittest.main()
