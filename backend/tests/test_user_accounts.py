import unittest
from datetime import datetime, timezone, timedelta
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Match, MatchStatus, Sport, Team
from app.sports import platform_models  # noqa: F401
from app.user_models import User, UserSession, SavedMatch, NotificationRead
from app.sports.platform_models import UserNotification
from app.api.auth_routes import (RegisterRequest, LoginRequest, register, login, me,
    logout, get_current_user, _verify_password, require_admin)
from app.api.user_routes import (save_match, unsave_match, list_saved_matches,
    list_notifications, mark_notification_read, update_notification_preferences,
    get_notification_preferences, PreferenceUpdate)


class UserAccountTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.home = Team(sport=Sport.football, name="Account Home")
        self.away = Team(sport=Sport.football, name="Account Away")
        self.db.add_all([self.home, self.away])
        self.db.flush()
        self.match = Match(sport=Sport.football, home_team_id=self.home.id,
            away_team_id=self.away.id, scheduled_at=datetime.now(timezone.utc)+timedelta(days=1),
            status=MatchStatus.scheduled)
        self.db.add(self.match)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def create_user(self, email):
        result = register(RegisterRequest(email=email, password="correct horse battery staple"), self.db)
        return self.db.get(User, result["user"]["id"]), result["access_token"]

    def test_register_hashes_password_and_login_creates_revocable_session(self):
        user_data, token = self.create_user("first@example.com")
        user = self.db.get(User, user_data["id"])
        self.assertNotEqual(user.password_hash, "correct horse battery staple")
        self.assertTrue(_verify_password("correct horse battery staple", user.password_hash))
        self.assertEqual(me(get_current_user("Bearer " + token, self.db))["email"], "first@example.com")
        login_result = login(LoginRequest(email="first@example.com", password="correct horse battery staple"), self.db)
        self.assertEqual(login_result["user"]["id"], user.id)
        self.assertEqual(self.db.query(UserSession).filter_by(user_id=user.id).count(), 2)
        logout("Bearer " + token, self.db, user)
        with self.assertRaises(HTTPException) as ctx:
            get_current_user("Bearer " + token, self.db)
        self.assertEqual(ctx.exception.status_code, 401)

    def test_duplicate_email_and_weak_password_are_rejected(self):
        self.create_user("duplicate@example.com")
        with self.assertRaises(HTTPException) as ctx:
            register(RegisterRequest(email="DUPLICATE@example.com", password="correct horse battery staple"), self.db)
        self.assertEqual(ctx.exception.status_code, 409)
        with self.assertRaises(ValueError):
            RegisterRequest(email="bad", password="short")

    def test_saved_matches_are_isolated_and_idempotent_per_user(self):
        first, _ = self.create_user("first@example.com")
        second, _ = self.create_user("second@example.com")
        save_match(self.match.id, self.db, first)
        save_match(self.match.id, self.db, first)
        self.assertEqual(len(list_saved_matches(self.db, first)), 1)
        self.assertEqual(list_saved_matches(self.db, second), [])
        unsave_match(self.match.id, self.db, first)
        self.assertEqual(list_saved_matches(self.db, first), [])

    def test_notifications_are_scoped_to_saved_matches_and_reads_are_per_user(self):
        first, _ = self.create_user("first@example.com")
        second, _ = self.create_user("second@example.com")
        save_match(self.match.id, self.db, first)
        notification = UserNotification(match_id=self.match.id, notification_type="probability_change",
            title="Probability moved", body="Forecast changed", payload="{}",
            created_at=datetime.now(timezone.utc))
        self.db.add(notification)
        self.db.commit()
        first_items = list_notifications(False, 50, self.db, first)
        self.assertEqual(len(first_items), 1)
        self.assertEqual(list_notifications(False, 50, self.db, second), [])
        mark_notification_read(notification.id, self.db, first)
        self.assertEqual(list_notifications(True, 50, self.db, first), [])
        save_match(self.match.id, self.db, second)
        second_items = list_notifications(True, 50, self.db, second)
        self.assertEqual(len(second_items), 1)
        self.assertEqual(self.db.query(NotificationRead).count(), 1)

    def test_notification_preferences_and_push_guard(self):
        user_data, _ = self.create_user("prefs@example.com")
        user = self.db.get(User, user_data["id"])
        defaults = get_notification_preferences(self.db, user)
        self.assertTrue(defaults["in_app_enabled"])
        updated = update_notification_preferences(PreferenceUpdate(
            probability_alerts=False, in_app_enabled=False), self.db, user)
        self.assertFalse(updated["probability_alerts"])
        self.assertFalse(updated["in_app_enabled"])
        with self.assertRaises(HTTPException) as ctx:
            update_notification_preferences(PreferenceUpdate(push_enabled=True), self.db, user)
        self.assertEqual(ctx.exception.status_code, 409)

    def test_regular_user_cannot_pass_admin_role_check(self):
        user_data, _ = self.create_user("regular@example.com")
        user = self.db.get(User, user_data["id"])
        with self.assertRaises(HTTPException) as ctx:
            require_admin(user)
        self.assertEqual(ctx.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
