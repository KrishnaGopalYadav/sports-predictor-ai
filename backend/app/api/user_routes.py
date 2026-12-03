"""User-scoped saved matches and in-app notification preferences/read receipts."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Match, Team, Competition
from app.sports.platform_models import UserNotification
from app.user_models import User, SavedMatch, NotificationPreference, NotificationRead, UserSession, SecurityAuditEvent
from app.api.auth_routes import get_current_user, require_admin, _verify_password, _hash_value, COOKIE_NAME

router = APIRouter(prefix="/api/v1", tags=["account-data"])


def _now():
    return datetime.now(timezone.utc)


@router.get("/account/saved-matches")
def list_saved_matches(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.query(SavedMatch, Match).join(Match, Match.id == SavedMatch.match_id).filter(
        SavedMatch.user_id == user.id).order_by(SavedMatch.created_at.desc()).all()
    return [{"id": saved.id, "match_id": match.id, "sport": match.sport.value,
        "home_team": (db.get(Team, match.home_team_id).name if db.get(Team, match.home_team_id) else None),
        "away_team": (db.get(Team, match.away_team_id).name if db.get(Team, match.away_team_id) else None),
        "competition": (db.get(Competition, match.competition_id).name if match.competition_id and db.get(Competition, match.competition_id) else None),
        "scheduled_at": match.scheduled_at, "status": match.status.value,
        "result": match.result, "created_at": saved.created_at}
        for saved, match in rows]


@router.post("/account/saved-matches/{match_id}", status_code=201)
def save_match(match_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if db.get(Match, match_id) is None:
        raise HTTPException(404, detail="match not found")
    row = db.query(SavedMatch).filter_by(user_id=user.id, match_id=match_id).first()
    if row is None:
        row = SavedMatch(user_id=user.id, match_id=match_id, created_at=_now())
        db.add(row)
        db.commit()
    return {"match_id": match_id, "saved": True}


@router.delete("/account/saved-matches/{match_id}")
def unsave_match(match_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.query(SavedMatch).filter_by(user_id=user.id, match_id=match_id).first()
    if row is not None:
        db.delete(row)
        db.commit()
    return {"match_id": match_id, "saved": False}


class PreferenceUpdate(BaseModel):
    match_alerts: bool | None = None
    probability_alerts: bool | None = None
    lineup_alerts: bool | None = None
    completion_alerts: bool | None = None
    in_app_enabled: bool | None = None
    push_enabled: bool | None = None


def _get_preferences(db: Session, user_id: int):
    row = db.query(NotificationPreference).filter_by(user_id=user_id).first()
    if row is None:
        row = NotificationPreference(user_id=user_id, updated_at=_now())
        db.add(row)
        db.flush()
    return row


def _preference_dict(row):
    return {key: getattr(row, key) for key in (
        "match_alerts", "probability_alerts", "lineup_alerts",
        "completion_alerts", "in_app_enabled", "push_enabled"
    )}


@router.get("/account/notification-preferences")
def get_notification_preferences(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = _get_preferences(db, user.id)
    db.commit()
    return _preference_dict(row)


@router.put("/account/notification-preferences")
def update_notification_preferences(payload: PreferenceUpdate, db: Session = Depends(get_db),
                                     user: User = Depends(get_current_user)):
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("push_enabled") is True:
        raise HTTPException(409, detail="push delivery is not configured yet; in-app preferences are available")
    row = _get_preferences(db, user.id)
    for key, value in changes.items():
        setattr(row, key, value)
    row.updated_at = _now()
    db.commit()
    return _preference_dict(row)


def _visible_notification_query(db: Session, user: User):
    saved_ids = db.query(SavedMatch.match_id).filter(SavedMatch.user_id == user.id)
    return db.query(UserNotification).filter(or_(
        UserNotification.user_id == user.id,
        and_(UserNotification.user_id.is_(None), UserNotification.match_id.in_(saved_ids)),
        and_(UserNotification.user_id.is_(None), UserNotification.match_id.is_(None)),
    ))


@router.get("/notifications")
def list_notifications(unread_only: bool = False, limit: int = 50,
                       db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    prefs = _get_preferences(db, user.id)
    if not prefs.in_app_enabled:
        return []
    rows = _visible_notification_query(db, user).order_by(
        UserNotification.created_at.desc()).limit(max(1, min(limit, 200))).all()
    ids = [row.id for row in rows]
    reads = {}
    if ids:
        reads = {r.notification_id: r.read_at for r in db.query(NotificationRead).filter(
            NotificationRead.user_id == user.id, NotificationRead.notification_id.in_(ids)).all()}
    result = []
    for row in rows:
        kind = row.notification_type.lower()
        enabled = (prefs.probability_alerts if "probability" in kind else
            prefs.lineup_alerts if "lineup" in kind else
            prefs.completion_alerts if "complete" in kind or "result" in kind else prefs.match_alerts)
        if not enabled:
            continue
        read_at = reads.get(row.id)
        if row.user_id == user.id and row.read_at:
            read_at = row.read_at
        if unread_only and read_at:
            continue
        result.append({"id": row.id, "match_id": row.match_id, "type": row.notification_type,
            "title": row.title, "body": row.body, "payload": __import__("json").loads(row.payload),
            "read_at": read_at, "created_at": row.created_at})
    return result


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: int, db: Session = Depends(get_db),
                           user: User = Depends(get_current_user)):
    row = _visible_notification_query(db, user).filter(UserNotification.id == notification_id).first()
    if row is None:
        raise HTTPException(404, detail="notification not found")
    receipt = db.query(NotificationRead).filter_by(user_id=user.id, notification_id=notification_id).first()
    if receipt is None:
        db.add(NotificationRead(user_id=user.id, notification_id=notification_id, read_at=_now()))
        if row.user_id == user.id:
            row.read_at = _now()
        db.commit()
    return {"id": notification_id, "read": True}


@router.get("/admin/users")
def list_users(limit: int = 100, db: Session = Depends(get_db),
               admin: User = Depends(require_admin)):
    rows = db.query(User).order_by(User.created_at.desc()).limit(max(1, min(limit, 500))).all()
    return [{"id": row.id, "email": row.email, "role": row.role,
        "is_active": row.is_active, "created_at": row.created_at,
        "last_login_at": row.last_login_at} for row in rows]


class AccountDeleteRequest(BaseModel):
    password: str

@router.get("/account/export")
def export_account_data(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    saved = db.query(SavedMatch).filter_by(user_id=user.id).all()
    prefs = db.query(NotificationPreference).filter_by(user_id=user.id).first()
    reads = db.query(NotificationRead).filter_by(user_id=user.id).all()
    own_notifications = db.query(UserNotification).filter_by(user_id=user.id).all()
    audit = db.query(SecurityAuditEvent).filter_by(user_id=user.id).order_by(SecurityAuditEvent.created_at.desc()).limit(500).all()
    return {
        "exported_at": _now().isoformat(),
        "account": {"id": user.id, "email": user.email, "role": user.role, "created_at": user.created_at, "last_login_at": user.last_login_at},
        "saved_matches": [{"match_id": x.match_id, "created_at": x.created_at} for x in saved],
        "notification_preferences": _preference_dict(prefs) if prefs else None,
        "notification_reads": [{"notification_id": x.notification_id, "read_at": x.read_at} for x in reads],
        "notifications_created": [{"id": x.id, "match_id": x.match_id, "type": x.notification_type, "title": x.title, "body": x.body, "created_at": x.created_at} for x in own_notifications],
        "security_events": [{"event_type": x.event_type, "created_at": x.created_at} for x in audit],
    }

@router.delete("/account")
def delete_account(payload: AccountDeleteRequest, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user), *, response: Response):
    if not _verify_password(payload.password, user.password_hash):
        raise HTTPException(401, detail="password confirmation failed")
    db.query(UserSession).filter_by(user_id=user.id).delete(synchronize_session=False)
    db.query(SavedMatch).filter_by(user_id=user.id).delete(synchronize_session=False)
    db.query(NotificationPreference).filter_by(user_id=user.id).delete(synchronize_session=False)
    db.query(NotificationRead).filter_by(user_id=user.id).delete(synchronize_session=False)
    db.query(UserNotification).filter_by(user_id=user.id).delete(synchronize_session=False)
    db.query(SecurityAuditEvent).filter_by(user_id=user.id).delete(synchronize_session=False)
    db.add(SecurityAuditEvent(user_id=None, event_type="account.deleted",
        email_key=_hash_value(user.email), ip_key=None, created_at=_now()))
    db.delete(user)
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True)
    return {"deleted": True}
