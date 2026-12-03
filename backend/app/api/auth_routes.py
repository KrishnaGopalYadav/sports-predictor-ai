"""Account registration, login, refresh rotation and logout routes."""
import os
import re
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.auth import hash_password, verify_password, issue_session, refresh_session, revoke_refresh_session, user_summary
from app.auth_models import User
from app.database import get_db

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])


@router.post("/register")
def register(payload: dict, request: Request, db: Session = Depends(get_db)):
    email = str(payload.get("email", "")).strip().lower()
    display_name = str(payload.get("display_name", "")).strip()
    password = str(payload.get("password", ""))
    if len(email) > 320 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(422, detail="a valid email address is required")
    if len(display_name) < 2 or len(display_name) > 120:
        raise HTTPException(422, detail="display_name must be between 2 and 120 characters")
    if db.query(User).filter_by(email=email).first():
        raise HTTPException(409, detail="an account with this email already exists")
    try:
        password_hash = hash_password(password)
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc))
    bootstrap_email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
    user_count = db.query(User).count()
    role = "admin" if (bootstrap_email and email == bootstrap_email) or (not bootstrap_email and user_count == 0) else "user"
    now = datetime.now(timezone.utc)
    user = User(email=email, display_name=display_name, password_hash=password_hash,
                role=role, is_active=True, created_at=now, updated_at=now)
    db.add(user)
    db.flush()
    try:
        tokens = issue_session(db, user, request.headers.get("user-agent"))
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(503, detail=str(exc))
    db.commit()
    return tokens


@router.post("/login")
def login(payload: dict, request: Request, db: Session = Depends(get_db)):
    email = str(payload.get("email", "")).strip().lower()
    password = str(payload.get("password", ""))
    user = db.query(User).filter_by(email=email).first()
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        raise HTTPException(401, detail="invalid email or password")
    try:
        tokens = issue_session(db, user, request.headers.get("user-agent"))
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(503, detail=str(exc))
    db.commit()
    return tokens


@router.post("/refresh")
def refresh(payload: dict, request: Request, db: Session = Depends(get_db)):
    try:
        result = refresh_session(db, str(payload.get("refresh_token", "")), request.headers.get("user-agent"))
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(503, detail=str(exc))
    if result is None:
        db.rollback()
        raise HTTPException(401, detail="refresh token is invalid, expired or revoked")
    db.commit()
    return result


@router.post("/logout")
def logout(payload: dict, db: Session = Depends(get_db)):
    revoked = revoke_refresh_session(db, str(payload.get("refresh_token", "")))
    db.commit()
    return {"revoked": revoked}


@router.get("/me")
def me(request: Request):
    user = getattr(request.state, "user", None)
    if user is None:
        raise HTTPException(401, detail="authentication required")
    return user_summary(user)
