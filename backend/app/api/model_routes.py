"""Trained-model lifecycle APIs. Candidates are never promoted automatically."""
import json
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.api.auth_routes import require_admin
from app.user_models import User
from app.sports.model_registry import ModelVersion
from app.ml.trained_models import train_candidate, predict_with_champion
from app.ml.model_monitoring import latest_model_monitoring, refresh_model_monitoring
from app.models import Match, MatchStatus, Team, Competition, Prediction

router=APIRouter(prefix="/api/v1",tags=["trained models"])

@router.post("/models/train")
def train_model(payload:dict,db:Session=Depends(get_db),admin: User = Depends(require_admin)):
    try:
        result=train_candidate(db,str(payload.get("sport","")))
        db.commit()
        return result
    except (ValueError,LookupError) as exc:
        db.rollback()
        raise HTTPException(422,detail=str(exc))

@router.get("/models")
def list_models(sport:str|None=None,db:Session=Depends(get_db)):
    q=db.query(ModelVersion)
    if sport:
        if sport not in ("cricket","football"): raise HTTPException(422,detail="invalid sport")
        q=q.filter_by(sport=sport)
    rows=q.order_by(ModelVersion.created_at.desc()).limit(100).all()
    return [{"id":m.id,"sport":m.sport,"model_name":m.model_name,"model_version":m.model_version,"feature_set_version":m.feature_set_version,
        "status":m.status,"train_count":m.train_count,"calibration_count":m.calibration_count,"test_count":m.test_count,
        "temperature":m.temperature,"calibration_log_loss":m.calibration_log_loss,"calibration_brier":m.calibration_brier,
        "log_loss":m.log_loss,"brier_score":m.brier_score,"created_at":m.created_at} for m in rows]

@router.post("/models/{model_id}/promote")
def promote_model(model_id:int,db:Session=Depends(get_db),admin: User = Depends(require_admin)):
    candidate=db.get(ModelVersion,model_id)
    if candidate is None: raise HTTPException(404,detail="model not found")
    if candidate.status!="candidate": raise HTTPException(409,detail="only candidates can be promoted")
    if candidate.test_count<20: raise HTTPException(422,detail="at least twenty chronological holdout matches required before promotion")
    champion=db.query(ModelVersion).filter_by(sport=candidate.sport,status="champion").order_by(ModelVersion.created_at.desc()).first()
    if champion:
        if json.loads(candidate.test_match_ids_json) != json.loads(champion.test_match_ids_json):
            raise HTTPException(409,detail="candidate and champion holdout fixtures differ; promotion requires identical test fixtures")
        candidate_calibration=json.loads(candidate.calibration_match_ids_json or "[]")
        champion_calibration=json.loads(champion.calibration_match_ids_json or "[]")
        if candidate_calibration and champion_calibration and candidate_calibration != champion_calibration:
            raise HTTPException(409,detail="candidate and champion calibration fixtures differ; compare candidates on identical calibration fixtures")
        if candidate.log_loss>=champion.log_loss or candidate.brier_score>champion.brier_score:
            raise HTTPException(409,detail="candidate did not improve both champion metrics on the identical holdout")
    if champion: champion.status="previous_champion"
    candidate.status="champion"
    db.commit()
    return {"model_id":candidate.id,"model_version":candidate.model_version,"status":"champion",
        "previous_champion_id":champion.id if champion else None,"note":"Promotion is explicit and auditable; evaluate on future untouched matches."}


@router.get("/models/{model_id}/monitoring")
def get_model_monitoring(model_id: int, limit: int = 30, db: Session = Depends(get_db)):
    model = db.get(ModelVersion, model_id)
    if model is None:
        raise HTTPException(404, detail="model not found")
    return {"model_id": model.id, "model_version": model.model_version,
            "items": latest_model_monitoring(db, model_id, limit)}


@router.post("/models/monitoring/refresh")
def refresh_monitoring(payload: dict | None = None, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    data = payload or {}
    try:
        return refresh_model_monitoring(db, data.get("sport"),
            int(data.get("window_days", 90)), int(data.get("min_samples", 20)))
    except (TypeError, ValueError) as exc:
        db.rollback()
        raise HTTPException(422, detail=str(exc))


@router.post("/models/{model_id}/rollback")
def rollback_model(model_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    selected = db.get(ModelVersion, model_id)
    if selected is None:
        raise HTTPException(404, detail="model not found")
    if selected.status not in {"previous_champion", "retired"}:
        raise HTTPException(409, detail="only a previously promoted model can be restored")
    current = db.query(ModelVersion).filter_by(sport=selected.sport, status="champion").order_by(
        ModelVersion.created_at.desc()).first()
    if current is None:
        raise HTTPException(409, detail="no current champion exists to roll back")
    current.status = "previous_champion"
    selected.status = "champion"
    db.commit()
    return {"restored_model_id": selected.id, "restored_model_version": selected.model_version,
            "previous_current_champion_id": current.id, "status": "champion",
            "note": "Manual rollback only; review monitoring history and re-run chronological validation."}


@router.post("/matches/{match_id}/predict-trained")
def predict_trained(match_id:int,db:Session=Depends(get_db),admin: User = Depends(require_admin)):
    try:
        result=predict_with_champion(db,match_id)
        db.commit()
        return result
    except LookupError as exc:
        db.rollback()
        raise HTTPException(404,detail=str(exc))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422,detail=str(exc))

@router.post("/predictions/generate-upcoming")
def generate_upcoming_predictions(payload:dict,db:Session=Depends(get_db),admin: User = Depends(require_admin)):
    sport=payload.get("sport")
    if sport not in (None,"cricket","football"): raise HTTPException(422,detail="sport must be cricket or football")
    horizon=max(1,min(int(payload.get("horizon_days",30)),180))
    now=datetime.now(timezone.utc); query=db.query(Match).filter(Match.status==MatchStatus.scheduled,
        Match.scheduled_at>=now,Match.scheduled_at<=now+timedelta(days=horizon))
    if sport: query=query.filter(Match.sport==sport)
    matches=query.order_by(Match.scheduled_at.asc()).limit(500).all()
    generated=refreshed=skipped=0; results=[]
    for match in matches:
        try:
            item=predict_with_champion(db,match.id)
            generated+=1; refreshed+=int(item.get("refreshed",False)); results.append(item)
        except LookupError:
            skipped+=1
    db.commit()
    return {"sport":sport,"horizon_days":horizon,"fixtures_considered":len(matches),
        "predictions_available":generated,"predictions_created_or_refreshed":refreshed,
        "skipped_without_champion_or_features":skipped,"items":results}

@router.get("/matches/upcoming/predictions")
def upcoming_predictions(sport:str|None=None,horizon_days:int=30,db:Session=Depends(get_db)):
    if sport not in (None,"cricket","football"): raise HTTPException(422,detail="invalid sport")
    horizon=max(1,min(horizon_days,180)); now=datetime.now(timezone.utc)
    q=db.query(Match).filter(Match.status==MatchStatus.scheduled,Match.scheduled_at>=now,
        Match.scheduled_at<=now+timedelta(days=horizon))
    if sport: q=q.filter(Match.sport==sport)
    matches=q.order_by(Match.scheduled_at.asc()).limit(500).all(); items=[]
    for match in matches:
        home,away=db.get(Team,match.home_team_id),db.get(Team,match.away_team_id)
        competition=db.get(Competition,match.competition_id) if match.competition_id else None
        pred=db.query(Prediction).filter_by(match_id=match.id).order_by(Prediction.created_at.desc()).first()
        items.append({"match_id":match.id,"sport":match.sport.value,"scheduled_at":match.scheduled_at,
            "home_team":home.name if home else None,"away_team":away.name if away else None,
            "competition":competition.name if competition else None,
            "prediction":({"model_version":pred.model_version,"home":pred.probability_home,
                "draw":pred.probability_draw,"away":pred.probability_away,"created_at":pred.created_at} if pred else None)})
    return {"items":items,"count":len(items),"horizon_days":horizon,"source":"persisted_database"}

