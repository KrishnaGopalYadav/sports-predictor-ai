"""Dependency-free chronological softmax model for research baselines."""
import json, math
from datetime import datetime, timezone
from app.models import Match, MatchStatus, Team
from app.sports.feature_models import FeatureSnapshot
from app.sports.model_registry import ModelVersion
from app.ml.feature_engineering import build_match_features, FEATURE_SET_VERSION, PREVIOUS_FEATURE_SET_VERSION, SECOND_PREVIOUS_FEATURE_SET_VERSION, LEGACY_FEATURE_SET_VERSION

def _vector(features,sport,feature_set_version=FEATURE_SET_VERSION):
    h,a=features["home"],features["away"]; scale=200.0 if sport=="cricket" else 3.0
    def n(v): return float(v) if v is not None else 0.0
    hw,aw=n(h["win_rate"]),n(a["win_rate"]); hs,as_=n(h["average_scored"])/scale,n(a["average_scored"])/scale
    hc,ac=n(h["average_conceded"])/scale,n(a["average_conceded"])/scale
    hd,ad=min(1,n(h["days_since_last_match"])/30),min(1,n(a["days_since_last_match"])/30)
    hm,am=min(1,n(h["matches_used"])/10),min(1,n(a["matches_used"])/10)
    base=[hw,aw,hw-aw,hs,as_,hs-as_,hc,ac,hc-ac,hd-ad,hm,am]
    if feature_set_version==LEGACY_FEATURE_SET_VERSION:
        return base
    hv,av=n(h.get("venue_win_rate")),n(a.get("venue_win_rate"))
    cv,ca=n(h.get("competition_win_rate")),n(a.get("competition_win_rate"))
    hmom,amom=n(h.get("recent_form_momentum")),n(a.get("recent_form_momentum"))
    hvc,avc=min(1,n(h.get("venue_matches_used"))/5),min(1,n(a.get("venue_matches_used"))/5)
    hcc,acc=min(1,n(h.get("competition_matches_used"))/5),min(1,n(a.get("competition_matches_used"))/5)
    contextual=base+[hv,av,hv-av,cv,ca,cv-ca,hmom,amom,hmom-amom,hvc,avc,hcc,acc]
    if feature_set_version==SECOND_PREVIOUS_FEATURE_SET_VERSION:
        return contextual
    context=features.get("context") or {}
    ncontext=lambda key: n(context.get(key))
    evidence_vector = contextual+[
        ncontext("home_absence_score"),ncontext("away_absence_score"),
        ncontext("home_absence_score")-ncontext("away_absence_score"),
        ncontext("home_availability_coverage"),ncontext("away_availability_coverage"),
        ncontext("home_lineup_confirmed"),ncontext("away_lineup_confirmed"),
        ncontext("rain_probability"),ncontext("wind_kph")/150.0,
        ncontext("pitch_spin_friendly"),ncontext("pitch_seam_friendly"),
        ncontext("toss_winner_home"),ncontext("toss_decision_bat"),
        ncontext("home_lineup_known"),ncontext("away_lineup_known"),
        ncontext("weather_known"),ncontext("toss_known"),
    ]
    if feature_set_version==PREVIOUS_FEATURE_SET_VERSION:
        return evidence_vector
    metadata=features.get("match_context") or {}
    match_format=str(metadata.get("match_format") or "").upper()
    gender=str(metadata.get("gender") or "").lower()
    team_type=str(metadata.get("team_type") or "").lower()
    format_vector=[1.0 if match_format==value else 0.0 for value in ("TEST","ODI","T20","IT20","ODM","MDM")]
    gender_vector=[1.0 if gender==value else 0.0 for value in ("male","female")]
    team_type_vector=[1.0 if team_type==value else 0.0 for value in ("international","club")]
    return evidence_vector+format_vector+gender_vector+team_type_vector+[
        n(metadata.get("balls_per_over"))/6.0,
        n(metadata.get("scheduled_overs"))/50.0,
        n(metadata.get("format_known")),
        n(metadata.get("gender_known")),
        n(metadata.get("team_type_known")),
        n(metadata.get("metadata_completeness")),
    ]

def _label(result,sport,home_name=None,away_name=None):
    result=(result or "").strip().lower()
    if result in ("home","1") or (home_name and result==home_name.strip().lower()): return 0
    if sport=="football" and result=="draw": return 1
    if result in ("away","2") or (away_name and result==away_name.strip().lower()): return 2 if sport=="football" else 1
    return None

def _softmax(logits):
    m=max(logits); ex=[math.exp(max(-40,min(40,x-m))) for x in logits]; total=sum(ex)
    return [v/total for v in ex]

def _fit(x,y,k,steps=700,lr=.12,reg=.015):
    n,d=len(x),len(x[0]); means=[sum(row[j] for row in x)/n for j in range(d)]
    scales=[math.sqrt(sum((row[j]-means[j])**2 for row in x)/n) or 1.0 for j in range(d)]
    z=[[(row[j]-means[j])/scales[j] for j in range(d)] for row in x]
    w=[[0.0]*d for _ in range(k)]; b=[0.0]*k
    for _ in range(steps):
        gw=[[0.0]*d for _ in range(k)]; gb=[0.0]*k
        for row,label in zip(z,y):
            p=_softmax([b[c]+sum(w[c][j]*row[j] for j in range(d)) for c in range(k)])
            for c in range(k):
                error=p[c]-(1.0 if c==label else 0.0); gb[c]+=error
                for j in range(d): gw[c][j]+=error*row[j]
        for c in range(k):
            b[c]-=lr*gb[c]/n
            for j in range(d): w[c][j]-=lr*(gw[c][j]/n+reg*w[c][j])
    return means,scales,w,b

def _predict(row,means,scales,w,b,temp=1.0):
    z=[(row[j]-means[j])/scales[j] for j in range(len(row))]
    return _softmax([(b[c]+sum(w[c][j]*z[j] for j in range(len(z))))/temp for c in range(len(w))])

def _metrics(probabilities,labels):
    eps=1e-12; losses=[]; briers=[]
    for p,y in zip(probabilities,labels):
        losses.append(-math.log(max(eps,p[y]))); briers.append(sum((p[c]-(1 if c==y else 0))**2 for c in range(len(p))))
    return sum(losses)/len(losses),sum(briers)/len(briers)

def _calibrate_temperature(rows,means,scales,w,b):
    """Choose a softmax temperature on a separate chronological calibration window."""
    labels=[row[2] for row in rows]
    best=None
    for step in range(51):
        temperature=0.5+step*0.05
        probabilities=[_predict(row[1],means,scales,w,b,temperature) for row in rows]
        logloss,brier=_metrics(probabilities,labels)
        candidate=(logloss,brier,abs(temperature-1.0),temperature)
        if best is None or candidate<best:
            best=candidate
    return best[3],best[0],best[1]


def train_candidate(db,sport):
    if sport not in ("cricket","football"): raise ValueError("sport must be cricket or football")
    matches=db.query(Match).filter(Match.sport==sport,Match.status==MatchStatus.completed).order_by(Match.scheduled_at.asc(),Match.id.asc()).all()
    rows=[]
    for match in matches:
        home,away=db.get(Team,match.home_team_id),db.get(Team,match.away_team_id)
        label=_label(match.result,sport,home.name if home else None,away.name if away else None)
        if label is None: continue
        snapshot=db.query(FeatureSnapshot).filter_by(match_id=match.id,feature_set_version=FEATURE_SET_VERSION).first()
        if snapshot is None:
            build_match_features(db,match.id)
            snapshot=db.query(FeatureSnapshot).filter_by(match_id=match.id,feature_set_version=FEATURE_SET_VERSION).first()
        rows.append((match,_vector(json.loads(snapshot.features),sport),label))
    if len(rows)<35: raise ValueError(f"need at least 35 completed matches with supported results for train/calibration/holdout splits; found {len(rows)}")
    test_count=max(5,int(len(rows)*.2))
    calibration_count=max(5,int(len(rows)*.1))
    train_count=len(rows)-test_count-calibration_count
    if train_count<20: raise ValueError("at least twenty chronological training matches are required")
    train=rows[:train_count]
    calibration=rows[train_count:train_count+calibration_count]
    test=rows[train_count+calibration_count:]
    classes=["home","away"] if sport=="cricket" else ["home","draw","away"]
    if len({r[2] for r in train})<len(classes): raise ValueError("training window does not contain every outcome class")
    means,scales,w,b=_fit([r[1] for r in train],[r[2] for r in train],len(classes))
    temperature,calibration_logloss,calibration_brier=_calibrate_temperature(calibration,means,scales,w,b)
    probs=[_predict(r[1],means,scales,w,b,temperature) for r in test]
    logloss,brier=_metrics(probs,[r[2] for r in test])
    version=f"{sport}-softmax-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}"
    model=ModelVersion(sport=sport,model_name="Chronological team-form softmax",model_version=version,
        feature_set_version=FEATURE_SET_VERSION,classes_json=json.dumps(classes),test_match_ids_json=json.dumps([r[0].id for r in test]),means_json=json.dumps(means),
        scales_json=json.dumps(scales),coefficients_json=json.dumps(w),intercepts_json=json.dumps(b),temperature=temperature,
        calibration_match_ids_json=json.dumps([r[0].id for r in calibration]),calibration_count=len(calibration),
        calibration_log_loss=calibration_logloss,calibration_brier=calibration_brier,
        calibration_start=calibration[0][0].scheduled_at,calibration_cutoff=calibration[-1][0].scheduled_at,
        train_count=len(train),test_count=len(test),log_loss=logloss,brier_score=brier,status="candidate",
        train_cutoff=train[-1][0].scheduled_at,test_start=test[0][0].scheduled_at,created_at=datetime.now(timezone.utc))
    db.add(model); db.flush()
    return {"model_id":model.id,"model_version":version,"sport":sport,"status":"candidate",
        "train_count":len(train),"calibration_count":len(calibration),"test_count":len(test),
        "temperature":temperature,"calibration_log_loss":calibration_logloss,"calibration_brier":calibration_brier,
        "log_loss":logloss,"brier_score":brier,"train_cutoff":model.train_cutoff,
        "calibration_start":model.calibration_start,"calibration_cutoff":model.calibration_cutoff,
        "test_start":model.test_start,"classes":classes,
        "note":"Chronological holdout metrics; not a guarantee of future performance."}

def predict_with_champion(db,match_id):
    match=db.get(Match,match_id)
    if match is None: raise LookupError("match not found")
    model=db.query(ModelVersion).filter_by(sport=match.sport.value,status="champion").order_by(ModelVersion.created_at.desc()).first()
    if model is None: raise LookupError("no promoted trained model for this sport")
    target_match=db.get(Match,match_id)
    target_time=target_match.scheduled_at.replace(tzinfo=timezone.utc) if target_match.scheduled_at.tzinfo is None else target_match.scheduled_at.astimezone(timezone.utc)
    prediction_as_of=min(datetime.now(timezone.utc),target_time)
    build_match_features(db,match_id,feature_set_version=model.feature_set_version,as_of=prediction_as_of)
    snap=db.query(FeatureSnapshot).filter_by(match_id=match_id,feature_set_version=model.feature_set_version).first()
    if snap is None: raise LookupError("feature snapshot unavailable")
    p=_predict(_vector(json.loads(snap.features),match.sport.value,model.feature_set_version),json.loads(model.means_json),
        json.loads(model.scales_json),json.loads(model.coefficients_json),json.loads(model.intercepts_json),model.temperature)
    classes=json.loads(model.classes_json); result={classes[i]:p[i] for i in range(len(classes))}
    from app.models import Prediction
    latest=db.query(Prediction).filter_by(match_id=match_id).order_by(Prediction.created_at.desc()).first()
    if latest and latest.model_version==model.model_version and latest.feature_snapshot==snap.features:
        prediction=latest
    else:
        prediction=Prediction(match_id=match_id,model_version=model.model_version,created_at=datetime.now(timezone.utc),
            feature_snapshot=snap.features,probability_home=result["home"],probability_draw=result.get("draw"),probability_away=result["away"])
        db.add(prediction); db.flush()
    return {"prediction_id":prediction.id,"match_id":match_id,"model_version":model.model_version,
        "probabilities":result,"as_of":snap.as_of,"status":"trained_candidate_promoted","refreshed":prediction is not latest}
