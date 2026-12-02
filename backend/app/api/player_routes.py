"""Historical-data-derived player forecasts. These are rate baselines, not trained player ML."""
import json, math
from datetime import timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Match, MatchStatus, Player
from app.sports.models import CricketInnings, CricketBattingPerformance, CricketBowlingPerformance, FootballPlayerMatchStat
from app.sports.learning_models import PlayerPrediction, LearningEvent

router=APIRouter(prefix="/api/v1",tags=["player intelligence"])

def _poisson_tail(lam,threshold):
    if threshold<=0:return 1.0
    term=math.exp(-max(0.0,lam)); cumulative=term
    for k in range(1,threshold): term*=max(0.0,lam)/k; cumulative+=term
    return max(0.0,min(1.0,1.0-cumulative))

@router.post("/players/{player_id}/historical-forecast")
def historical_player_forecast(player_id:int,payload:dict,db:Session=Depends(get_db)):
    player=db.get(Player,player_id)
    if player is None: raise HTTPException(404,detail="player not found")
    match_id=payload.get("match_id"); match=db.get(Match,int(match_id)) if match_id is not None else None
    if match_id is not None and match is None: raise HTTPException(404,detail="target match not found")
    if match and player.sport.value!=match.sport.value: raise HTTPException(422,detail="player and match sports differ")
    role=str(payload.get("role","batter" if player.sport.value=="cricket" else "forward")).lower()
    metric=str(payload.get("metric","runs" if player.sport.value=="cricket" else "goals")).lower()
    sample_limit=max(3,min(int(payload.get("lookback",10)),30))
    values=[]; exposure=[]; source_match_ids=[]
    if player.sport.value=="cricket":
        if role in ("bowler","bowling"):
            stmt=select(CricketBowlingPerformance).join(CricketInnings).join(Match).where(
                CricketBowlingPerformance.player_id==player_id,Match.status==MatchStatus.completed)
            if match: stmt=stmt.where(Match.scheduled_at<match.scheduled_at)
            rows=db.scalars(stmt.order_by(Match.scheduled_at.desc()).limit(sample_limit)).all()
            if metric not in ("wickets","runs_conceded"): raise HTTPException(422,detail="bowler metric must be wickets or runs_conceded")
            for row in rows: values.append(float(getattr(row,metric))); exposure.append(float(row.legal_balls)); source_match_ids.append(db.get(CricketInnings,row.innings_id).match_id)
        else:
            stmt=select(CricketBattingPerformance).join(CricketInnings).join(Match).where(
                CricketBattingPerformance.player_id==player_id,Match.status==MatchStatus.completed)
            if match: stmt=stmt.where(Match.scheduled_at<match.scheduled_at)
            rows=db.scalars(stmt.order_by(Match.scheduled_at.desc()).limit(sample_limit)).all()
            if metric not in ("runs","fours","sixes"): raise HTTPException(422,detail="batter metric must be runs, fours or sixes")
            for row in rows: values.append(float(getattr(row,metric))); exposure.append(float(row.balls_faced)); source_match_ids.append(row.innings_id)
        if not values: raise HTTPException(404,detail="no prior completed player performances available before the target match")
        expected=sum(values)/len(values)
        thresholds=payload.get("thresholds",[20,30,50] if metric=="runs" else [1,2,3])
        version="historical-player-poisson-v1"
    else:
        allowed={"goals","assists","shots","shots_on_target","tackles","saves","passes_completed"}
        if metric not in allowed: raise HTTPException(422,detail="unsupported football player metric")
        stmt=select(FootballPlayerMatchStat).join(Match).where(
            FootballPlayerMatchStat.player_id==player_id,Match.status==MatchStatus.completed)
        if match: stmt=stmt.where(Match.scheduled_at<match.scheduled_at)
        rows=db.scalars(stmt.order_by(Match.scheduled_at.desc()).limit(sample_limit)).all()
        rows=[r for r in rows if r.minutes_played>0]
        if not rows: raise HTTPException(404,detail="no prior completed player performances available before the target match")
        total_minutes=sum(float(r.minutes_played) for r in rows)
        expected_minutes=max(0.0,min(120.0,float(payload.get("expected_minutes",90))))
        expected=sum(float(getattr(r,metric)) for r in rows)/total_minutes*expected_minutes
        values=[float(getattr(r,metric)) for r in rows]; exposure=[float(r.minutes_played) for r in rows]
        source_match_ids=[r.match_id for r in rows]
        thresholds=payload.get("thresholds",[1,2,3] if metric in ("shots","shots_on_target","passes_completed","tackles") else [1,2])
        version="historical-player-poisson-v1"
    try: thresholds=[int(x) for x in thresholds]
    except (TypeError,ValueError): raise HTTPException(422,detail="thresholds must be integers")
    if not thresholds or any(x<1 or x>1000 for x in thresholds): raise HTTPException(422,detail="thresholds must be positive integers")
    probabilities={str(t):_poisson_tail(expected,t) for t in sorted(set(thresholds))}
    result={"player_id":player_id,"match_id":match_id,"sport":player.sport.value,"role":role,"metric":metric,
        "expected_value":round(expected,4),"threshold_probabilities":probabilities,"sample_size":len(values),
        "lookback_requested":sample_limit,"source_match_ids":source_match_ids,"model_version":version,
        "status":"experimental_historical_rate_baseline","as_of":match.scheduled_at.isoformat() if match else None,
        "warning":"Uses only persisted completed performances before the target match; not a calibrated trained player model."}
    if match:
        row=PlayerPrediction(match_id=match.id,player_id=player_id,model_version=version,metric=metric,
            expected_value=expected,threshold_probabilities=json.dumps(probabilities),
            feature_snapshot=json.dumps({"sample_size":len(values),"source_match_ids":source_match_ids,
                "values":values,"exposure":exposure,"as_of":result["as_of"]}))
        db.add(row); db.add(LearningEvent(match_id=match.id,event_type="historical_player_forecast",
            status="recorded",detail=json.dumps({"player_id":player_id,"metric":metric,"sample_size":len(values)})))
        db.commit(); result["prediction_id"]=row.id
    return result
