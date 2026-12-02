"""Trained-model lifecycle APIs. Candidates are never promoted automatically."""
import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.sports.model_registry import ModelVersion
from app.ml.trained_models import train_candidate, predict_with_champion
from app.models import Match

router=APIRouter(prefix="/api/v1",tags=["trained models"])

@router.post("/models/train")
def train_model(payload:dict,db:Session=Depends(get_db)):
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
    return [{"id":m.id,"sport":m.sport,"model_name":m.model_name,"model_version":m.model_version,
        "status":m.status,"train_count":m.train_count,"test_count":m.test_count,
        "log_loss":m.log_loss,"brier_score":m.brier_score,"created_at":m.created_at} for m in rows]

@router.post("/models/{model_id}/promote")
def promote_model(model_id:int,db:Session=Depends(get_db)):
    candidate=db.get(ModelVersion,model_id)
    if candidate is None: raise HTTPException(404,detail="model not found")
    if candidate.status!="candidate": raise HTTPException(409,detail="only candidates can be promoted")
    if candidate.test_count<20: raise HTTPException(422,detail="at least twenty chronological holdout matches required before promotion")
    champion=db.query(ModelVersion).filter_by(sport=candidate.sport,status="champion").order_by(ModelVersion.created_at.desc()).first()
    if champion:
        if json.loads(candidate.test_match_ids_json) != json.loads(champion.test_match_ids_json):
            raise HTTPException(409,detail="candidate and champion holdout fixtures differ; promotion requires identical test fixtures")
        if candidate.log_loss>=champion.log_loss or candidate.brier_score>champion.brier_score:
            raise HTTPException(409,detail="candidate did not improve both champion metrics on the identical holdout")
    if champion: champion.status="retired"
    candidate.status="champion"
    db.commit()
    return {"model_id":candidate.id,"model_version":candidate.model_version,"status":"champion",
        "previous_champion_id":champion.id if champion else None,"note":"Promotion is explicit and auditable; evaluate on future untouched matches."}

@router.post("/matches/{match_id}/predict-trained")
def predict_trained(match_id:int,db:Session=Depends(get_db)):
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
