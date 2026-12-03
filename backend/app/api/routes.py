import json
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.api.auth_routes import require_admin
from app.user_models import User
from app.models import Match, Prediction
from app.api.schemas import EvaluationRequest, PredictionCreate, PredictionRead
from app.ml.evaluation import score_predictions
from app.ml.baselines import cricket_match_baseline, football_match_baseline

router = APIRouter(prefix="/api/v1", tags=["predictions", "evaluation"])


@router.post("/predictions/baseline")
def get_baseline(payload: dict):
    sport = payload.get("sport")
    home_rating = float(payload.get("home_rating", 1500))
    away_rating = float(payload.get("away_rating", 1500))
    if sport == "cricket":
        return cricket_match_baseline(home_rating, away_rating)
    if sport == "football":
        return football_match_baseline(home_rating, away_rating)
    raise HTTPException(status_code=400, detail="sport must be cricket or football")


@router.post("/predictions", response_model=PredictionRead, status_code=201)
def create_prediction(payload: PredictionCreate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    match = db.get(Match, payload.match_id)
    if match is None:
        raise HTTPException(status_code=404, detail="match not found")
    row = Prediction(
        match_id=payload.match_id,
        model_version=payload.model_version,
        feature_snapshot=json.dumps(payload.feature_snapshot),
        probability_home=payload.probability_home,
        probability_draw=payload.probability_draw,
        probability_away=payload.probability_away,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.get("/predictions/{match_id}", response_model=list[PredictionRead])
def list_predictions(match_id: int, db: Session = Depends(get_db)):
    if db.get(Match, match_id) is None:
        raise HTTPException(status_code=404, detail="match not found")
    return db.query(Prediction).filter(Prediction.match_id == match_id).order_by(Prediction.created_at.desc()).all()


@router.post("/evaluation/score")
def evaluate(payload: EvaluationRequest):
    result = score_predictions([row.model_dump() for row in payload.rows], sport=payload.sport)
    return {"sport": payload.sport, **result}


# Player forecasts and synthetic lifecycle simulation are deliberately separate
# from real match evaluation so generated fixtures cannot inflate accuracy.
from app.models import Player
from app.sports.learning_models import PlayerPrediction, LearningEvent
from app.ml.simulation import player_forecast, run_simulation


@router.post("/players/predict")
def predict_player(payload: dict, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    match_id, player_id = payload.get("match_id"), payload.get("player_id")
    if match_id is not None and db.get(Match, int(match_id)) is None:
        raise HTTPException(status_code=404, detail="match not found")
    if player_id is not None and db.get(Player, int(player_id)) is None:
        raise HTTPException(status_code=404, detail="player not found")
    try:
        forecast = player_forecast(
            payload.get("sport"), payload.get("role", "player"),
            float(payload.get("expected_minutes", 90)),
            float(payload.get("recent_rate", 0.25)),
            float(payload.get("availability", 1.0)),
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if match_id is not None and player_id is not None:
        row = PlayerPrediction(
            match_id=int(match_id), player_id=int(player_id),
            model_version=forecast["model_version"], metric=forecast["metric"],
            expected_value=forecast["expected_value"],
            threshold_probabilities=json.dumps(forecast["threshold_probabilities"]),
            feature_snapshot=json.dumps({k: payload[k] for k in (
                "sport", "role", "expected_minutes", "recent_rate", "availability"
            ) if k in payload}),
        )
        db.add(row)
        db.add(LearningEvent(
            match_id=int(match_id), event_type="player_prediction_created",
            status="recorded", detail=json.dumps({"model_version": row.model_version}),
        ))
        db.commit()
    return forecast


@router.post("/simulation/run")
def simulation_run(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    result = run_simulation()
    db.add(LearningEvent(
        event_type="simulation_completed", status="passed",
        detail=json.dumps(result), dataset_kind="synthetic",
    ))
    db.commit()
    return result


@router.get("/learning/events")
def learning_events(limit: int = 50, db: Session = Depends(get_db)):
    if not 1 <= limit <= 200:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 200")
    rows = db.query(LearningEvent).order_by(LearningEvent.created_at.desc()).limit(limit).all()
    return [{
        "id": row.id, "match_id": row.match_id, "event_type": row.event_type,
        "status": row.status, "dataset_kind": row.dataset_kind,
        "detail": json.loads(row.detail), "created_at": row.created_at,
    } for row in rows]


@router.get("/analytics/overview")
def analytics_overview(db: Session = Depends(get_db)):
    from sqlalchemy import func
    from app.models import Team, Player
    return {
        "matches": db.query(func.count(Match.id)).scalar() or 0,
        "teams": db.query(func.count(Team.id)).scalar() or 0,
        "players": db.query(func.count(Player.id)).scalar() or 0,
        "predictions": db.query(func.count(Prediction.id)).scalar() or 0,
        "learning_events": db.query(func.count(LearningEvent.id)).scalar() or 0,
        "synthetic_events": db.query(func.count(LearningEvent.id)).filter(
            LearningEvent.dataset_kind == "synthetic").scalar() or 0,
    }


@router.post("/learning/governance")
def evaluate_candidate(payload: dict):
    from app.ml.simulation import champion_challenger_decision
    champion_rows = payload.get("champion_rows", [])
    challenger_rows = payload.get("challenger_rows", [])
    try:
        return champion_challenger_decision(
            champion_rows, challenger_rows,
            leakage_checks_passed=payload.get("leakage_checks_passed", False),
        )
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))


# Time-aware feature snapshots are versioned and persisted independently from predictions.
from app.ml.feature_engineering import build_match_features, FEATURE_SET_VERSION
from app.sports.feature_models import FeatureSnapshot


@router.post("/features/snapshot/{match_id}")
def create_feature_snapshot(match_id: int, lookback: int = 5, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    try:
        result = build_match_features(db, match_id, lookback)
        db.commit()
        return result
    except LookupError as exc:
        db.rollback()
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception:
        db.rollback()
        raise


@router.get("/features/snapshot/{match_id}")
def get_feature_snapshot(match_id: int, db: Session = Depends(get_db)):
    row = db.query(FeatureSnapshot).filter(
        FeatureSnapshot.match_id == match_id,
        FeatureSnapshot.feature_set_version == FEATURE_SET_VERSION,
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="feature snapshot not found")
    return {
        "snapshot_id": row.id,
        "match_id": row.match_id,
        "sport": row.sport,
        "feature_set_version": row.feature_set_version,
        "as_of": row.as_of,
        "source_cutoff_at": row.source_cutoff_at,
        "source_match_ids": json.loads(row.source_match_ids),
        "features": json.loads(row.features),
    }


# Chronological Elo replay provides a genuine time-ordered baseline backtest.
from app.ml.walk_forward import run_walk_forward_elo, get_backtest_run


@router.post("/backtests/elo")
def create_elo_backtest(payload: dict, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    try:
        result = run_walk_forward_elo(
            db,
            sport=str(payload.get("sport", "")),
            k_factor=float(payload.get("k_factor", 20.0)),
            home_advantage=float(payload.get("home_advantage", 55.0)),
            initial_rating=float(payload.get("initial_rating", 1500.0)),
        )
        db.commit()
        return result
    except (ValueError, TypeError) as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception:
        db.rollback()
        raise


@router.get("/backtests/{run_id}")
def read_backtest(run_id: int, db: Session = Depends(get_db)):
    result = get_backtest_run(db, run_id)
    if result is None:
        raise HTTPException(status_code=404, detail="backtest run not found")
    return result


# Evidence remains quarantined until reviewed; only verified, unexpired evidence
# whose publication and observation times precede the requested as-of instant is returned.
from app.sports.evidence import ingest_evidence, verify_evidence, evidence_as_of
from app.sports.evidence_models import MatchEvidence


@router.post("/evidence")
def create_evidence(payload: dict, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    try:
        result = ingest_evidence(db, payload)
        db.commit()
        return result
    except LookupError as exc:
        db.rollback()
        raise HTTPException(status_code=404, detail=str(exc))
    except (ValueError, TypeError, KeyError) as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/evidence/{evidence_id}/verify")
def review_evidence(evidence_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    try:
        result = verify_evidence(db, evidence_id)
        db.commit()
        return result
    except LookupError as exc:
        db.rollback()
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/matches/{match_id}/evidence")
def list_match_evidence(match_id: int, as_of: datetime | None = None,
                        db: Session = Depends(get_db)):
    if db.get(Match, match_id) is None:
        raise HTTPException(status_code=404, detail="match not found")
    cutoff = as_of or datetime.now(timezone.utc)
    try:
        return {
            "match_id": match_id,
            "as_of": cutoff,
            "evidence": evidence_as_of(db, match_id, cutoff),
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


# Real post-match outcomes are evaluated against frozen pre-match probabilities.
from app.ml.post_match_learning import evaluate_completed_match


@router.post("/matches/{match_id}/evaluate")
def evaluate_match_after_result(match_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    try:
        result = evaluate_completed_match(db, match_id)
        db.commit()
        return result
    except LookupError as exc:
        db.rollback()
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception:
        db.rollback()
        raise


from app.config import settings


@router.get("/app/release")
def app_release_metadata():
    return {
        "version": settings.release_version,
        "minimumSupportedVersion": settings.minimum_mobile_version,
        "androidStoreUrl": settings.android_store_url,
        "iosStoreUrl": settings.ios_store_url,
        "releaseNotesUrl": settings.release_notes_url,
    }


# Fixture calendar: all persisted matches, with a dedicated upcoming schedule view.
# Provider ingestion is deliberately separate; these endpoints never fabricate fixtures.
from sqlalchemy import and_, or_, select
from app.models import Competition, Team, Sport, MatchStatus


def _match_calendar_row(db: Session, match: Match) -> dict:
    home = db.get(Team, match.home_team_id)
    away = db.get(Team, match.away_team_id)
    competition = db.get(Competition, match.competition_id) if match.competition_id else None
    return {
        "id": match.id,
        "sport": match.sport.value,
        "external_id": match.external_id,
        "scheduled_at": match.scheduled_at,
        "status": match.status.value,
        "home_team": {"id": home.id, "name": home.name} if home else None,
        "away_team": {"id": away.id, "name": away.name} if away else None,
        "competition": ({"id": competition.id, "name": competition.name,
                         "season": competition.season} if competition else None),
        "result": match.result if match.status == MatchStatus.completed else None,
    }


@router.get("/matches")
def list_matches(
    sport: str | None = None,
    status: str | None = None,
    from_at: datetime | None = None,
    to_at: datetime | None = None,
    competition_id: int | None = None,
    page: int = 1,
    page_size: int = 50,
    db: Session = Depends(get_db),
):
    """Paginated match calendar over real persisted fixtures/results."""
    if page < 1 or not 1 <= page_size <= 200:
        raise HTTPException(status_code=422, detail="page must be >= 1 and page_size 1..200")
    if sport is not None and sport not in {"cricket", "football"}:
        raise HTTPException(status_code=422, detail="sport must be cricket or football")
    valid_statuses = {item.value for item in MatchStatus}
    if status is not None and status not in valid_statuses:
        raise HTTPException(status_code=422, detail="invalid match status")
    if from_at is not None and from_at.tzinfo is None:
        raise HTTPException(status_code=422, detail="from_at must include a timezone")
    if to_at is not None and to_at.tzinfo is None:
        raise HTTPException(status_code=422, detail="to_at must include a timezone")
    if from_at and to_at and from_at > to_at:
        raise HTTPException(status_code=422, detail="from_at must not be later than to_at")

    query = select(Match)
    if sport:
        query = query.where(Match.sport == Sport(sport))
    if status:
        query = query.where(Match.status == MatchStatus(status))
    if from_at:
        query = query.where(Match.scheduled_at >= from_at)
    if to_at:
        query = query.where(Match.scheduled_at <= to_at)
    if competition_id is not None:
        query = query.where(Match.competition_id == competition_id)

    from sqlalchemy import func
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(Match.scheduled_at.asc(), Match.id.asc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {
        "items": [_match_calendar_row(db, row) for row in rows],
        "page": page, "page_size": page_size, "total": total,
        "pages": (total + page_size - 1) // page_size,
        "source": "persisted_database",
    }


@router.get("/matches/upcoming")
def list_upcoming_matches(
    sport: str | None = None,
    from_at: datetime | None = None,
    to_at: datetime | None = None,
    competition_id: int | None = None,
    page: int = 1,
    page_size: int = 50,
    db: Session = Depends(get_db),
):
    """Upcoming scheduled fixtures; excludes live, completed and cancelled matches."""
    if page < 1 or not 1 <= page_size <= 200:
        raise HTTPException(status_code=422, detail="page must be >= 1 and page_size 1..200")
    if sport is not None and sport not in {"cricket", "football"}:
        raise HTTPException(status_code=422, detail="sport must be cricket or football")
    if from_at is not None and from_at.tzinfo is None:
        raise HTTPException(status_code=422, detail="from_at must include a timezone")
    if to_at is not None and to_at.tzinfo is None:
        raise HTTPException(status_code=422, detail="to_at must include a timezone")
    if from_at and to_at and from_at > to_at:
        raise HTTPException(status_code=422, detail="from_at must not be later than to_at")

    now = datetime.now(timezone.utc)
    query = select(Match).where(
        Match.status == MatchStatus.scheduled,
        Match.scheduled_at >= (from_at or now),
    )
    if sport:
        query = query.where(Match.sport == Sport(sport))
    if to_at:
        query = query.where(Match.scheduled_at <= to_at)
    if competition_id is not None:
        query = query.where(Match.competition_id == competition_id)

    from sqlalchemy import func
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(Match.scheduled_at.asc(), Match.id.asc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {
        "items": [_match_calendar_row(db, row) for row in rows],
        "page": page, "page_size": page_size, "total": total,
        "pages": (total + page_size - 1) // page_size,
        "source": "persisted_database",
        "note": "This endpoint lists fixtures already ingested; it does not itself fetch a provider schedule.",
    }
