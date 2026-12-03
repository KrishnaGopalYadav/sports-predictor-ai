import json
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch

from fastapi import HTTPException, Request
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Team, Match, MatchStatus, Sport
from app import models, auth_models  # noqa
from app.sports import learning_models, feature_models, backtest_models, evidence_models, platform_models, model_registry, monitoring_models  # noqa
from app.auth_models import User, AuthSession, UserNotificationRead
from app.sports.platform_models import UserNotification
from app.auth import authenticate_access_token, auth_requirement, verify_password
from app.api.auth_routes import register, login, refresh, logout, me
from app.api.platform_routes import list_notifications, mark_notification_read


def request_with_user_agent():
    return Request({"type":"http","method":"POST","path":"/test","headers":[(b"user-agent",b"auth-tests")],"query_string":b""})


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db=Session(self.engine)
        self.env=patch.dict("os.environ",{"AUTH_SECRET_KEY":"test-secret-key-with-at-least-32-bytes-long"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.db.close()
        self.engine.dispose()

    def test_register_login_refresh_rotation_and_logout(self):
        request=request_with_user_agent()
        first=register({"email":"admin@example.com","display_name":"Admin User",
            "password":"Long-Password-123"} ,request,self.db)
        self.assertEqual(first["user"]["role"],"admin")
        user=self.db.query(User).filter_by(email="admin@example.com").one()
        self.assertTrue(verify_password("Long-Password-123",user.password_hash))
        self.assertFalse(verify_password("wrong-password",user.password_hash))
        authenticated=authenticate_access_token(self.db,first["access_token"])
        self.assertEqual(authenticated.id,user.id)

        second=register({"email":"member@example.com","display_name":"Member User",
            "password":"Another-Password-456"},request,self.db)
        self.assertEqual(second["user"]["role"],"user")
        with self.assertRaises(HTTPException) as invalid:
            login({"email":"admin@example.com","password":"bad-password"},request,self.db)
        self.assertEqual(invalid.exception.status_code,401)
        logged_in=login({"email":"admin@example.com","password":"Long-Password-123"},request,self.db)
        rotated=refresh({"refresh_token":logged_in["refresh_token"]},request,self.db)
        self.assertNotEqual(rotated["refresh_token"],logged_in["refresh_token"])
        with self.assertRaises(HTTPException):
            refresh({"refresh_token":logged_in["refresh_token"]},request,self.db)
        self.assertEqual(me(self._request_for_user(authenticated))["email"],"admin@example.com")
        signed_out=logout({"refresh_token":rotated["refresh_token"]},self.db)
        self.assertTrue(signed_out["revoked"])
        self.assertIsNone(authenticate_access_token(self.db,rotated["access_token"]))

    def _request_for_user(self,user):
        request=request_with_user_agent()
        request.state.user=user
        return request

    def test_registration_validates_password_and_email(self):
        request=request_with_user_agent()
        with self.assertRaises(HTTPException) as weak:
            register({"email":"weak@example.com","display_name":"Weak User","password":"short"},request,self.db)
        self.assertEqual(weak.exception.status_code,422)
        with self.assertRaises(HTTPException) as email:
            register({"email":"not-an-email","display_name":"Bad Email","password":"Long-Password-123"},request,self.db)
        self.assertEqual(email.exception.status_code,422)

    def test_admin_policy_is_separate_from_regular_user_policy(self):
        self.assertEqual(auth_requirement("/api/v1/research/documents","POST"),"user")
        self.assertEqual(auth_requirement("/api/v1/notifications","GET"),"user")
        self.assertEqual(auth_requirement("/api/v1/models/train","POST"),"admin")
        self.assertEqual(auth_requirement("/api/v1/evidence/12/verify","POST"),"admin")
        self.assertIsNone(auth_requirement("/api/v1/fixtures","GET"))

    def test_notification_read_receipts_are_user_scoped(self):
        request=request_with_user_agent()
        admin=register({"email":"owner@example.com","display_name":"Owner User",
            "password":"Long-Password-123"},request,self.db)
        member=register({"email":"member2@example.com","display_name":"Member User",
            "password":"Another-Password-456"},request,self.db)
        owner=self.db.query(User).filter_by(email="owner@example.com").one()
        member_user=self.db.query(User).filter_by(email="member2@example.com").one()
        now=datetime.now(timezone.utc)
        notification=UserNotification(notification_type="probability_change",title="Odds moved",
            body="A match probability changed.",payload=json.dumps({}),created_at=now)
        self.db.add(notification);self.db.commit()

        owner_request=self._request_for_user(owner)
        member_request=self._request_for_user(member_user)
        self.assertIsNone(list_notifications(owner_request,False,50,self.db)[0]["read_at"])
        mark_notification_read(notification.id,owner_request,self.db)
        self.assertIsNotNone(list_notifications(owner_request,False,50,self.db)[0]["read_at"])
        self.assertIsNone(list_notifications(member_request,False,50,self.db)[0]["read_at"])
        self.assertEqual(self.db.query(UserNotificationRead).count(),1)


if __name__=="__main__":
    unittest.main()
