import unittest
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Match, MatchStatus, Sport, Team
from app.api.routes import list_matches, list_upcoming_matches


class MatchCalendarTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.home = Team(sport=Sport.football, name="Calendar Home")
        self.away = Team(sport=Sport.football, name="Calendar Away")
        self.db.add_all([self.home, self.away])
        self.db.flush()
        self.future = datetime.now(timezone.utc) + timedelta(days=5)
        self.scheduled = Match(
            sport=Sport.football, home_team_id=self.home.id, away_team_id=self.away.id,
            scheduled_at=self.future, status=MatchStatus.scheduled,
            external_id="calendar:scheduled",
        )
        self.live = Match(
            sport=Sport.football, home_team_id=self.home.id, away_team_id=self.away.id,
            scheduled_at=self.future + timedelta(hours=2), status=MatchStatus.live,
            external_id="calendar:live",
        )
        self.completed = Match(
            sport=Sport.football, home_team_id=self.home.id, away_team_id=self.away.id,
            scheduled_at=self.future - timedelta(days=2), status=MatchStatus.completed,
            result="home", external_id="calendar:completed",
        )
        self.db.add_all([self.scheduled, self.live, self.completed])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_upcoming_only_returns_scheduled_fixtures(self):
        result = list_upcoming_matches(
            sport="football", from_at=None, to_at=None, competition_id=None,
            page=1, page_size=50, db=self.db,
        )
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["items"][0]["id"], self.scheduled.id)
        self.assertEqual(result["items"][0]["home_team"]["name"], "Calendar Home")
        self.assertEqual(result["source"], "persisted_database")

    def test_calendar_filters_and_paginates(self):
        result = list_matches(
            sport="football", status=None, from_at=None, to_at=None,
            competition_id=None, page=1, page_size=2, db=self.db,
        )
        self.assertEqual(result["total"], 3)
        self.assertEqual(len(result["items"]), 2)
        self.assertEqual(result["pages"], 2)

        live = list_matches(
            sport="football", status="live", from_at=None, to_at=None,
            competition_id=None, page=1, page_size=10, db=self.db,
        )
        self.assertEqual([item["id"] for item in live["items"]], [self.live.id])

    def test_naive_datetime_is_rejected(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException):
            list_matches(
                sport="football", status=None, from_at=datetime(2026, 12, 1),
                to_at=None, competition_id=None, page=1, page_size=10, db=self.db,
            )


if __name__ == "__main__":
    unittest.main()
