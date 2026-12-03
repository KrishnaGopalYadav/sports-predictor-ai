from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import settings
from .database import Base, engine, get_db, SessionLocal
from .auth import auth_requirement, authenticate_access_token
from . import auth_models  # noqa: F401
from . import models  # noqa: F401
from .sports import learning_models, feature_models, backtest_models, evidence_models, platform_models, model_registry  # noqa: F401
from .sports.registry import build_default_registry
from .api.routes import router as api_router
from .api.platform_routes import router as platform_api_router
from .api.model_routes import router as model_api_router
from .api.player_routes import router as player_api_router
from .api.auth_routes import router as auth_api_router

app = FastAPI(title=settings.app_name, version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_allowed_origins.split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)
app.include_router(api_router)
app.include_router(platform_api_router)
app.include_router(model_api_router)
app.include_router(player_api_router)
app.include_router(auth_api_router)
sport_registry = build_default_registry()


@app.middleware("http")
async def enforce_api_auth(request: Request, call_next):
    requirement = auth_requirement(request.url.path, request.method)
    if requirement is None:
        return await call_next(request)
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return JSONResponse(status_code=401, content={"detail": "bearer authentication required"})
    db = SessionLocal()
    try:
        user = authenticate_access_token(db, token)
        if user is None:
            return JSONResponse(status_code=401, content={"detail": "access token is invalid, expired or revoked"})
        if requirement == "admin" and user.role != "admin":
            return JSONResponse(status_code=403, content={"detail": "administrator role required"})
        request.state.user = user
    finally:
        db.close()
    return await call_next(request)


@app.on_event("startup")
def create_legacy_core_tables() -> None:
    # Existing Phase 0/1 core tables remain bootstrapped here for backwards compatibility.
    # New sport-specific tables are managed by Alembic: cd backend && alembic upgrade head.
    legacy_tables = [
        models.Team.__table__, models.Player.__table__, models.Venue.__table__,
        models.Competition.__table__, models.Match.__table__, models.MatchEvent.__table__,
        models.Prediction.__table__,
    ]
    Base.metadata.create_all(bind=engine, tables=legacy_tables)


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "environment": settings.app_env, "database": "ok"}


@app.get("/")
def root():
    return {"name": settings.app_name, "version": "0.2.0", "status": "running"}


@app.get("/api/v1/meta")
def meta():
    return {
        "sports": [
            {"code": sport.code, "name": sport.display_name}
            for sport in sport_registry.list()
        ],
        "phase": "multi-sport data and baseline APIs",
        "purpose": "private local research and validation",
    }
