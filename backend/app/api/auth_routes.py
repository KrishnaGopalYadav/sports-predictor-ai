"""Password-based accounts and opaque, revocable bearer sessions."""
import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.database import get_db
from app.user_models import User, UserSession

router = APIRouter(prefix="/api/v1/auth", tags=["accounts"])
PBKDF2_ITERATIONS = 310_000
SESSION_DAYS = 30

def _now():
    return datetime.now(timezone.utc)

def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256\u0024{PBKDF2_ITERATIONS}\u0024{salt.hex()}\u0024{digest.hex()}"

def _verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, iterations, salt_hex, digest_hex = encoded.split("\u0024", 3)
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations))
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False

_DUMMY_PASSWORD_HASH = _hash_password("nonexistent-account-password-placeholder")

def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=128)

class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)

def _session_response(db: Session, user: User):
    token = secrets.token_urlsafe(48)
    now = _now()
    db.add(UserSession(user_id=user.id, token_hash=_token_hash(token),
        expires_at=now + timedelta(days=SESSION_DAYS), created_at=now))
    db.commit()
    return {"access_token": token, "token_type": "bearer", "expires_in": SESSION_DAYS * 86400,
        "user": {"id": user.id, "email": user.email, "role": user.role}}

def get_current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, detail="authentication required", headers={"WWW-Authenticate": "Bearer"})
    token = authorization[7:].strip()
    if len(token) < 32:
        raise HTTPException(401, detail="invalid session", headers={"WWW-Authenticate": "Bearer"})
    session = db.query(UserSession).filter_by(token_hash=_token_hash(token), revoked_at=None).first()
    now = _now()
    expires = session.expires_at if session else None
    if session is None or (expires.replace(tzinfo=timezone.utc) if expires.tzinfo is None else expires) <= now:
        raise HTTPException(401, detail="session expired or invalid", headers={"WWW-Authenticate": "Bearer"})
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise HTTPException(401, detail="account unavailable")
    return user

def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, detail="administrator role required")
    return user

@router.post("/register", status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, detail="a valid email address is required")
    if db.query(User).filter_by(email=email).first():
        raise HTTPException(409, detail="an account with this email already exists")
    admin_emails = {item.strip().lower() for item in os.getenv("ADMIN_EMAILS", "").split(",") if item.strip()}
    user = User(email=email, password_hash=_hash_password(payload.password),
        role="admin" if email in admin_emails else "user", is_active=True, created_at=_now())
    db.add(user)
    db.flush()
    return _session_response(db, user)

@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, detail="a valid email address is required")
    user = db.query(User).filter_by(email=email).first()
    password_hash = user.password_hash if user is not None else _DUMMY_PASSWORD_HASH
    password_valid = _verify_password(payload.password, password_hash)
    if user is None or not password_valid:
        raise HTTPException(401, detail="email or password is incorrect")
    if not user.is_active:
        raise HTTPException(403, detail="account is disabled")
    user.last_login_at = _now()
    return _session_response(db, user)

@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "email": user.email, "role": user.role}

@router.post("/logout")
def logout(authorization: str | None = Header(default=None), db: Session = Depends(get_db),
           user: User = Depends(get_current_user)):
    token = authorization[7:].strip()
    session = db.query(UserSession).filter_by(user_id=user.id, token_hash=_token_hash(token), revoked_at=None).first()
    if session:
        session.revoked_at = _now()
        db.commit()
    return {"logged_out": True}
