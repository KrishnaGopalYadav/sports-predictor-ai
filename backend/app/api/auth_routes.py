"""Password accounts with HttpOnly cookie sessions and persistent abuse controls."""
import hashlib, hmac, os, re, secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.database import get_db
from app.user_models import User, UserSession, LoginAttempt, SecurityAuditEvent

router = APIRouter(prefix="/api/v1/auth", tags=["accounts"])
PBKDF2_ITERATIONS = 310_000
SESSION_DAYS = 30
COOKIE_NAME = os.getenv("AUTH_COOKIE_NAME", "sports_predictor_session")
LOGIN_LIMIT = 8
LOGIN_WINDOW = timedelta(minutes=15)
LOCK_DURATION = timedelta(minutes=15)

def _now():
    return datetime.now(timezone.utc)

def _aware(value):
    return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value

def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"

def _verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, iterations, salt_hex, digest_hex = encoded.split("$", 3)
        if scheme != "pbkdf2_sha256": return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations))
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False

_DUMMY_PASSWORD_HASH = _hash_password("nonexistent-account-password-placeholder")

def _hash_value(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()

def _client_ip(request):
    return request.client.host if request and request.client else "unknown"

def _audit(db, event, user=None, email="", ip=""):
    db.add(SecurityAuditEvent(user_id=user.id if user else None, event_type=event,
        email_key=_hash_value(email.strip().lower()) if email else None,
        ip_key=_hash_value(ip) if ip and ip != "unknown" else None, created_at=_now()))

def _attempt(db, email, ip):
    email_key, ip_key = _hash_value(email), _hash_value(ip)
    row = db.query(LoginAttempt).filter_by(email_key=email_key, ip_key=ip_key).first()
    if row is None:
        row = LoginAttempt(email_key=email_key, ip_key=ip_key, failures=0, window_started_at=_now())
        db.add(row); db.flush()
    return row

def _check_limit(db, email, ip):
    row = _attempt(db, email, ip); now = _now()
    locked = _aware(row.locked_until)
    if locked and locked > now:
        retry = max(1, int((locked - now).total_seconds()))
        raise HTTPException(429, detail="too many sign-in attempts; try again later", headers={"Retry-After": str(retry)})
    if now - _aware(row.window_started_at) > LOGIN_WINDOW:
        row.failures, row.window_started_at, row.locked_until = 0, now, None
    return row

def _record_failure(db, row, email, ip):
    row.failures += 1
    if row.failures >= LOGIN_LIMIT: row.locked_until = _now() + LOCK_DURATION
    _audit(db, "auth.login_failed", email=email, ip=ip)
    db.commit()

def _set_session_cookie(response, token):
    secure = os.getenv("AUTH_COOKIE_SECURE", "true" if os.getenv("APP_ENV", "local") != "local" else "false").lower() == "true"
    same_site = os.getenv("AUTH_COOKIE_SAMESITE", "lax").lower()
    if same_site not in {"lax", "strict", "none"}: same_site = "lax"
    if same_site == "none": secure = True
    response.set_cookie(COOKIE_NAME, token, max_age=SESSION_DAYS * 86400, httponly=True,
        secure=secure, samesite=same_site, path="/")

def _session_response(db, user, response=None):
    token = secrets.token_urlsafe(48); now = _now()
    db.add(UserSession(user_id=user.id, token_hash=_hash_value(token),
        expires_at=now + timedelta(days=SESSION_DAYS), created_at=now))
    db.commit()
    if response is not None: _set_session_cookie(response, token)
    return {"authenticated": True, "expires_in": SESSION_DAYS * 86400,
        "user": {"id": user.id, "email": user.email, "role": user.role}}

def _origin_allowed(request):
    origin = request.headers.get("origin") if request else None
    allowed = {x.strip().rstrip("/") for x in os.getenv("CORS_ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://localhost:3011").split(",") if x.strip()}
    if not origin or origin.rstrip("/") not in allowed:
        raise HTTPException(403, detail="request origin is not allowed")

class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=128)

class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)

def get_current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db),
    session_cookie: str | None = Cookie(default=None, alias=COOKIE_NAME), request: Request = None) -> User:
    if not isinstance(session_cookie, str):
        session_cookie = None
    token = session_cookie or ""
    if session_cookie and request and request.method not in {"GET", "HEAD", "OPTIONS"}:
        _origin_allowed(request)
    elif not session_cookie and authorization and authorization.startswith("Bearer "):
        token = authorization[7:].strip()
    if len(token) < 32:
        raise HTTPException(401, detail="authentication required", headers={"WWW-Authenticate": "Bearer"})
    session = db.query(UserSession).filter_by(token_hash=_hash_value(token), revoked_at=None).first()
    if session is None or _aware(session.expires_at) <= _now():
        raise HTTPException(401, detail="session expired or invalid", headers={"WWW-Authenticate": "Bearer"})
    user = db.get(User, session.user_id)
    if user is None or not user.is_active: raise HTTPException(401, detail="account unavailable")
    return user

def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin": raise HTTPException(403, detail="administrator role required")
    return user

@router.post("/register", status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db), response: Response = None, request: Request = None):
    email = str(payload.email).strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, detail="a valid email address is required")
    ip = _client_ip(request); attempt = _check_limit(db, email, ip)
    if db.query(User).filter_by(email=email).first():
        _record_failure(db, attempt, email, ip)
        raise HTTPException(409, detail="an account with this email already exists")
    admins = {x.strip().lower() for x in os.getenv("ADMIN_EMAILS", "").split(",") if x.strip()}
    user = User(email=email, password_hash=_hash_password(payload.password),
        role="admin" if email in admins else "user", is_active=True, created_at=_now())
    db.add(user); db.flush(); _audit(db, "auth.registered", user, email, ip)
    return _session_response(db, user, response)

@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db), response: Response = None, request: Request = None):
    email = str(payload.email).strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, detail="a valid email address is required")
    ip = _client_ip(request); attempt = _check_limit(db, email, ip)
    user = db.query(User).filter_by(email=email).first()
    encoded = user.password_hash if user else _DUMMY_PASSWORD_HASH
    valid = _verify_password(payload.password, encoded)
    if user is None or not valid:
        _record_failure(db, attempt, email, ip)
        raise HTTPException(401, detail="email or password is incorrect")
    if not user.is_active:
        _audit(db, "auth.disabled_account_login", user, email, ip); db.commit()
        raise HTTPException(403, detail="account is disabled")
    attempt.failures, attempt.locked_until = 0, None
    user.last_login_at = _now(); _audit(db, "auth.login_succeeded", user, email, ip); db.flush()
    return _session_response(db, user, response)

@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "email": user.email, "role": user.role}

@router.post("/logout")
def logout(authorization: str | None = Header(default=None), db: Session = Depends(get_db),
    user: User = Depends(get_current_user), session_cookie: str | None = Cookie(default=None, alias=COOKIE_NAME),
    response: Response = None, request: Request = None):
    if not isinstance(session_cookie, str):
        session_cookie = None
    token = session_cookie or (authorization[7:].strip() if authorization and authorization.startswith("Bearer ") else "")
    row = db.query(UserSession).filter_by(user_id=user.id, token_hash=_hash_value(token), revoked_at=None).first()
    if row:
        row.revoked_at = _now(); _audit(db, "auth.logout", user, user.email, _client_ip(request)); db.commit()
    if response is not None:
        secure = os.getenv("AUTH_COOKIE_SECURE", "true" if os.getenv("APP_ENV", "local") != "local" else "false").lower() == "true"
        response.delete_cookie(COOKIE_NAME, path="/", httponly=True, secure=secure, samesite=os.getenv("AUTH_COOKIE_SAMESITE", "lax").lower())
    return {"logged_out": True}
