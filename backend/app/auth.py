"""Minimal dependency-free password and bearer-token authentication."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session

from app.auth_models import User, AuthSession


def _secret() -> bytes:
    value = os.getenv("AUTH_SECRET_KEY", "")
    if len(value.encode()) < 32:
        raise RuntimeError("AUTH_SECRET_KEY must contain at least 32 bytes")
    return value.encode()


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def hash_password(password: str) -> str:
    if len(password) < 12 or len(password) > 256:
        raise ValueError("password must be between 12 and 256 characters")
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=64)
    return "scrypt$16384$8$1$" + _b64(salt) + "$" + _b64(derived)


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, n, r, p, salt_text, digest_text = encoded.split("$")
        if algorithm != "scrypt":
            return False
        expected = _unb64(digest_text)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=_unb64(salt_text),
                                n=int(n), r=int(r), p=int(p), dklen=len(expected))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _refresh_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def create_access_token(user: User, session_id: int, lifetime_minutes: int = 15) -> str:
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"sub": str(user.id), "sid": int(session_id), "iat": now,
               "exp": now + max(1, lifetime_minutes) * 60, "typ": "access"}
    signing_input = _b64(json.dumps(header, separators=(",", ":")).encode()) + "." + _b64(
        json.dumps(payload, separators=(",", ":")).encode())
    signature = hmac.new(_secret(), signing_input.encode(), hashlib.sha256).digest()
    return signing_input + "." + _b64(signature)


def decode_access_token(token: str) -> dict | None:
    try:
        header_text, payload_text, signature_text = token.split(".")
        signing_input = header_text + "." + payload_text
        expected = hmac.new(_secret(), signing_input.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _unb64(signature_text)):
            return None
        header = json.loads(_unb64(header_text))
        payload = json.loads(_unb64(payload_text))
        now = int(time.time())
        if header.get("alg") != "HS256" or payload.get("typ") != "access":
            return None
        if int(payload.get("exp", 0)) <= now or int(payload.get("iat", 0)) > now + 60:
            return None
        return payload
    except (ValueError, TypeError, KeyError, json.JSONDecodeError, RuntimeError):
        return None


def authenticate_access_token(db: Session, token: str) -> User | None:
    payload = decode_access_token(token)
    if not payload:
        return None
    try:
        user_id, session_id = int(payload["sub"]), int(payload["sid"])
    except (KeyError, TypeError, ValueError):
        return None
    now = datetime.now(timezone.utc)
    session = db.get(AuthSession, session_id)
    if (session is None or session.user_id != user_id or session.revoked_at is not None
            or _utc(session.expires_at) <= now):
        return None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        return None
    return user


def issue_session(db: Session, user: User, user_agent: str | None = None) -> dict:
    now = datetime.now(timezone.utc)
    refresh = secrets.token_urlsafe(48)
    session = AuthSession(
        user_id=user.id, refresh_token_hash=_refresh_hash(refresh),
        expires_at=now + timedelta(days=30), created_at=now,
        last_used_at=now, user_agent=(user_agent or "")[:500] or None,
    )
    db.add(session)
    db.flush()
    access = create_access_token(user, session.id)
    return {"access_token": access, "refresh_token": refresh, "token_type": "bearer",
            "expires_in": 900, "user": user_summary(user)}


def refresh_session(db: Session, refresh_token: str, user_agent: str | None = None) -> dict | None:
    if not refresh_token or len(refresh_token) > 500:
        return None
    session = db.query(AuthSession).filter_by(refresh_token_hash=_refresh_hash(refresh_token)).first()
    now = datetime.now(timezone.utc)
    if session is None or session.revoked_at is not None or _utc(session.expires_at) <= now:
        return None
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        return None
    new_refresh = secrets.token_urlsafe(48)
    session.refresh_token_hash = _refresh_hash(new_refresh)
    session.expires_at = now + timedelta(days=30)
    session.last_used_at = now
    if user_agent:
        session.user_agent = user_agent[:500]
    db.flush()
    return {"access_token": create_access_token(user, session.id), "refresh_token": new_refresh,
            "token_type": "bearer", "expires_in": 900, "user": user_summary(user)}


def revoke_refresh_session(db: Session, refresh_token: str) -> bool:
    if not refresh_token or len(refresh_token) > 500:
        return False
    session = db.query(AuthSession).filter_by(refresh_token_hash=_refresh_hash(refresh_token)).first()
    if session is None or session.revoked_at is not None:
        return False
    session.revoked_at = datetime.now(timezone.utc)
    db.flush()
    return True


def user_summary(user: User) -> dict:
    return {"id": user.id, "email": user.email, "display_name": user.display_name,
            "role": user.role, "is_active": user.is_active}


def auth_requirement(path: str, method: str) -> str | None:
    method = method.upper()
    if path == "/api/v1/auth/me":
        return "user"
    if path == "/api/v1/research/documents" and method == "POST":
        return "user"
    if path.startswith("/api/v1/matches/") and path.endswith("/evidence") and method == "POST":
        return "user"
    if path.startswith("/api/v1/evidence/"):
        return "admin"
    if path == "/api/v1/evidence/review-queue":
        return "admin"
    if path.startswith("/api/v1/models/") and method == "POST":
        return "admin"
    if path == "/api/v1/models/monitoring/refresh" and method == "POST":
        return "admin"
    if path == "/api/v1/jobs":
        return "admin"
    if path == "/api/v1/notifications":
        return "user"
    if path.startswith("/api/v1/notifications/") and method == "POST":
        return "user"
    return None
