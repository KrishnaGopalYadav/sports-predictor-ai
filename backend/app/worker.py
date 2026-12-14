"""Local polling worker for normalized sports feeds, RAG, model refresh and jobs."""
import json, os, time, urllib.request
from datetime import datetime, timezone, timedelta
from sqlalchemy import select
from app.database import SessionLocal
from app.models import Match, MatchStatus
from app.sports.platform_models import BackgroundJob, UserNotification
from app.sports.platform_models import ResearchSource

def _fetch_json(url, token=""):
    headers={"Accept":"application/json"}
    if token: headers["Authorization"]="Bearer "+token
    req=urllib.request.Request(url,headers=headers)
    with urllib.request.urlopen(req,timeout=20) as response:
        return json.loads(response.read().decode())

def poll_fixtures(db,sport=None):
    from app.api.platform_routes import sync_fixtures
    results=[]
    token=os.getenv("SPORTMONKS_API_TOKEN","").strip()
    if token:
        from app.ingestion.sportmonks import SportmonksClient, fetch_cricket_fixtures, fetch_football_fixtures
        client=SportmonksClient(token)
        today=datetime.now(timezone.utc).date()
        try:
            lookback_days=int(os.getenv("SPORTMONKS_FIXTURE_LOOKBACK_DAYS","7"))
            horizon_days=int(os.getenv("SPORTMONKS_FIXTURE_HORIZON_DAYS","89"))
        except (TypeError,ValueError):
            raise ValueError("Sportmonks fixture lookback/horizon settings must be integers")
        if not 0 <= lookback_days <= 30:
            raise ValueError("SPORTMONKS_FIXTURE_LOOKBACK_DAYS must be between 0 and 30")
        if not 1 <= horizon_days <= 365:
            raise ValueError("SPORTMONKS_FIXTURE_HORIZON_DAYS must be between 1 and 365")
        start=today-timedelta(days=lookback_days)
        end=today+timedelta(days=horizon_days)
        start_text,end_text=start.isoformat(),end.isoformat()
        codes=["cricket","football"] if sport is None else [sport]
        for code in codes:
            if code=="cricket":
                fixtures=fetch_cricket_fixtures(client,start_text,end_text)
                provider="sportmonks_cricket"
            elif code=="football":
                league_ids=[int(value.strip()) for value in os.getenv("SPORTMONKS_FOOTBALL_LEAGUE_IDS","").split(",") if value.strip()]
                fixtures=fetch_football_fixtures(client,start_text,end_text,league_ids or None)
                provider="sportmonks_football"
            else:
                continue
            results.append(sync_fixtures({"provider":provider,"sport":code,"fixtures":fixtures},
                os.getenv("INGESTION_API_TOKEN"),db))
    else:
        for code in (["cricket","football"] if sport is None else [sport]):
            prefix=code.upper(); url=os.getenv(prefix+"_FIXTURE_FEED_URL","")
            if not url: continue
            data=_fetch_json(url,os.getenv(prefix+"_PROVIDER_TOKEN",""))
            provider=os.getenv(prefix+"_PROVIDER_NAME",code+"_normalized_feed")
            results.append(sync_fixtures({"provider":provider,"sport":code,"fixtures":data.get("fixtures",[])},
                os.getenv("INGESTION_API_TOKEN"),db))
    if not results:
        raise RuntimeError("configure SPORTMONKS_API_TOKEN or a normalized CRICKET/FOOTBALL_FIXTURE_FEED_URL")
    return results

def poll_live(db,sport=None):
    from app.api.platform_routes import ingest_live_events
    token=os.getenv("SPORTMONKS_API_TOKEN","").strip()
    active_from_provider=0
    events_ingested=0
    configured=0
    if token:
        from app.ingestion.sportmonks import SportmonksClient, fetch_cricket_livescores, fetch_football_livescores
        client=SportmonksClient(token)
        codes=["cricket","football"] if sport is None else [sport]
        for code in codes:
            if code=="cricket":
                fixtures=fetch_cricket_livescores(client)
                provider="sportmonks_cricket"
            elif code=="football":
                fixtures=fetch_football_livescores(client)
                provider="sportmonks_football"
            else:
                continue
            configured+=1
            for fixture in fixtures:
                match=db.query(Match).filter_by(sport=code,external_id=f"{provider}:{fixture['external_id']}").first()
                if match is None:
                    continue
                active_from_provider+=1
                if fixture.get("status")=="completed":
                    match.status=MatchStatus.completed
                    continue
                if fixture.get("status")=="cancelled":
                    match.status=MatchStatus.cancelled
                    continue
                match.status=MatchStatus.live
                events=fixture.get("events") or []
                if events:
                    ingest_live_events(match.id,{"provider":provider,"events":events,"stale_after_seconds":45},
                        os.getenv("INGESTION_API_TOKEN"),db)
                    events_ingested+=len(events)
                else:
                    db.commit()
    query=db.query(Match).filter(Match.status==MatchStatus.live)
    if sport: query=query.filter(Match.sport==sport)
    matches=query.all()
    for match in matches:
        code=match.sport.value
        # Sportmonks owns its live feed when a token is configured; do not also
        # replay a second provider into the same match state.
        if token and match.external_id and match.external_id.startswith(f"sportmonks_{code}:"):
            continue
        prefix=code.upper()
        template=os.getenv(prefix+"_LIVE_FEED_URL_TEMPLATE","")
        if not template:
            continue
        configured+=1
        url=template.replace("{match_id}",str(match.id)).replace("{external_id}",str(match.external_id or ""))
        data=_fetch_json(url,os.getenv(prefix+"_PROVIDER_TOKEN",""))
        if data.get("events"):
            ingest_live_events(match.id,{"provider":os.getenv(prefix+"_PROVIDER_NAME",code+"_normalized_feed"),
                "events":data["events"],"stale_after_seconds":int(data.get("stale_after_seconds",30))},
                os.getenv("INGESTION_API_TOKEN"),db)
            events_ingested+=len(data["events"])
    return {"active_matches":max(active_from_provider,len(matches)),"events_ingested":events_ingested,
            "provider_configured":configured>0}


def poll_completed_results(db,sport=None,limit=100):
    """Fetch final provider scorecards once and feed the canonical result pipeline."""
    token=os.getenv("SPORTMONKS_API_TOKEN","").strip()
    if not token:
        return {"configured":False,"matches_checked":0,"scorecards_ingested":0,"errors":[]}
    from app.ingestion.sportmonks import SportmonksClient
    from app.ingestion.sportmonks_results import fetch_cricket_result, fetch_football_result
    from app.api.platform_routes import ingest_completed_result
    from app.models import Sport, Prediction
    from app.sports.models import CricketInnings, FootballMatchStat
    from app.sports.learning_models import LearningEvent
    client=SportmonksClient(token)
    query=db.query(Match).filter(Match.status==MatchStatus.completed,
        Match.external_id.like("sportmonks_%:%"))
    if sport: query=query.filter(Match.sport==sport)
    checked=ingested=skipped=0
    errors=[]
    for match in query.order_by(Match.scheduled_at.desc()).all():
        if ingested>=max(1,min(500,int(limit))):
            break
        checked+=1
        if match.sport==Sport.cricket:
            if db.query(CricketInnings).filter_by(match_id=match.id).count():
                skipped+=1
                continue
            provider_prefix="sportmonks_cricket:"
            fetcher=fetch_cricket_result
        else:
            if db.query(FootballMatchStat).filter_by(match_id=match.id).first():
                skipped+=1
                continue
            provider_prefix="sportmonks_football:"
            fetcher=fetch_football_result
        if not (match.external_id or "").startswith(provider_prefix):
            skipped+=1
            continue
        fixture_id=match.external_id.split(":",1)[1]
        try:
            result_data=fetcher(client,fixture_id)
            ingest_completed_result(match.id,{"result_data":result_data},
                os.getenv("INGESTION_API_TOKEN"),db)
            ingested+=1
            evaluable=match.result in ({"home","away"} if match.sport==Sport.cricket else {"home","away","draw"})
            if evaluable and db.query(Prediction).filter_by(match_id=match.id).count() and not db.query(LearningEvent).filter_by(
                match_id=match.id,event_type="post_match_evaluation_completed").first():
                db.add(BackgroundJob(job_type="post_match_evaluation",
                    payload=json.dumps({"match_id":match.id}),status="queued",attempts=0,
                    available_at=datetime.now(timezone.utc),created_at=datetime.now(timezone.utc)))
            db.add(BackgroundJob(job_type="pre_match_refresh",
                payload=json.dumps({"sport":match.sport.value}),status="queued",attempts=0,
                available_at=datetime.now(timezone.utc),created_at=datetime.now(timezone.utc)))
            completed_count=db.query(Match).filter(Match.sport==match.sport,Match.status==MatchStatus.completed).count()
            if completed_count>=30:
                db.add(BackgroundJob(job_type="model_training",payload=json.dumps({"sport":match.sport.value}),
                    status="queued",attempts=0,available_at=datetime.now(timezone.utc),created_at=datetime.now(timezone.utc)))
            db.commit()
        except Exception as exc:
            db.rollback()
            errors.append({"match_id":match.id,"error":str(exc)[:500]})
    return {"configured":True,"matches_checked":checked,"scorecards_ingested":ingested,
            "already_complete_or_unmatched":skipped,"errors":errors}


def poll_research(db):
    from app.api.platform_routes import add_research_document
    url=os.getenv("RESEARCH_FEED_URL","")
    if not url: raise RuntimeError("set RESEARCH_FEED_URL to a permitted normalized research feed")
    data=_fetch_json(url,os.getenv("RESEARCH_PROVIDER_TOKEN","")); results=[]
    for document in data.get("documents",[]): results.append(add_research_document(document,db))
    return {"documents_received":len(results)}

def poll_research_sources(db,limit=50):
    """Queue due, approved feeds; fetching itself runs in the durable job loop."""
    now=datetime.now(timezone.utc)
    sources=db.query(ResearchSource).filter(ResearchSource.enabled.is_(True),
        ResearchSource.license_status=="approved",
        (ResearchSource.next_crawl_at.is_(None)) | (ResearchSource.next_crawl_at<=now))\
        .order_by(ResearchSource.next_crawl_at.asc().nullsfirst(),ResearchSource.id.asc())\
        .limit(max(1,min(int(limit),500))).all()
    queued=0
    for source in sources:
        payload=json.dumps({"source_id":source.id},sort_keys=True)
        active=db.query(BackgroundJob).filter(BackgroundJob.job_type=="research_source_crawl",
            BackgroundJob.payload==payload,BackgroundJob.status.in_(["queued","running"])).first()
        if active: continue
        db.add(BackgroundJob(job_type="research_source_crawl",payload=payload,status="queued",attempts=0,
            available_at=now,created_at=now))
        queued+=1
    if queued: db.commit()
    return {"sources_due":len(sources),"jobs_queued":queued}

def refresh_upcoming_predictions(db,sport=None):
    from app.ml.trained_models import predict_with_champion
    query=db.query(Match).filter(Match.status==MatchStatus.scheduled,Match.scheduled_at>=datetime.now(timezone.utc))
    if sport: query=query.filter(Match.sport==sport)
    available=created=skipped=0
    for match in query.order_by(Match.scheduled_at.asc()).limit(500).all():
        try:
            result=predict_with_champion(db,match.id)
            available+=1; created+=int(result.get("refreshed",False))
        except LookupError: skipped+=1
    db.commit()
    return {"predictions_available":available,"created_or_refreshed":created,"skipped":skipped}

def run_once():
    db=SessionLocal()
    try:
        now=datetime.now(timezone.utc)
        job=db.execute(select(BackgroundJob).where(BackgroundJob.status=="queued",BackgroundJob.available_at<=now)
            .order_by(BackgroundJob.available_at,BackgroundJob.id).limit(1)).scalar_one_or_none()
        if job is None: return False
        job.status,job.locked_at="running",now; job.attempts+=1; db.commit()
        payload=json.loads(job.payload)
        try:
            if job.job_type=="notification_dispatch":
                item=payload.get("notification",{})
                db.add(UserNotification(match_id=item.get("match_id"),notification_type=item.get("type","system"),
                    title=item.get("title","Sports Predictor update"),body=item.get("body",""),
                    payload=json.dumps(item.get("payload",{})),created_at=datetime.now(timezone.utc)))
            elif job.job_type=="post_match_evaluation":
                from app.ml.post_match_learning import evaluate_completed_match
                evaluate_completed_match(db,int(payload["match_id"]))
            elif job.job_type=="live_prediction_evaluation":
                from app.ml.live_evaluation import evaluate_live_predictions
                evaluate_live_predictions(db,int(payload["match_id"]))
            elif job.job_type=="model_training":
                from app.ml.trained_models import train_candidate
                train_candidate(db,str(payload["sport"]))
            elif job.job_type=="model_monitoring":
                from app.ml.model_monitoring import refresh_model_monitoring
                refresh_model_monitoring(db,payload.get("sport"),int(payload.get("window_days",90)),
                    int(payload.get("min_samples",20)))
            elif job.job_type=="fixture_sync": poll_fixtures(db,payload.get("sport"))
            elif job.job_type=="live_refresh": poll_live(db,payload.get("sport"))
            elif job.job_type=="research_ingestion": poll_research(db)
            elif job.job_type=="research_source_crawl":
                from app.ingestion.research_crawler import crawl_research_source
                crawl_research_source(db,int(payload["source_id"]))
            elif job.job_type=="pre_match_refresh": refresh_upcoming_predictions(db,payload.get("sport"))
            else: raise RuntimeError(f"unsupported job type: {job.job_type}")
            job.status,job.finished_at,job.last_error="completed",datetime.now(timezone.utc),None; db.commit()
        except Exception as exc:
            db.rollback(); job=db.get(BackgroundJob,job.id); job.last_error=str(exc)[:2000]
            if job.attempts>=5: job.status="failed"
            else: job.status="queued"; job.available_at=datetime.now(timezone.utc)+timedelta(seconds=min(3600,15*(2**job.attempts)))
            db.commit()
        return True
    finally: db.close()

def main():
    live_interval=max(5,int(os.getenv("LIVE_POLL_SECONDS","15")))
    fixture_interval=max(60,int(os.getenv("FIXTURE_POLL_SECONDS","900")))
    research_interval=max(300,int(os.getenv("RESEARCH_POLL_SECONDS","3600")))
    prediction_interval=max(300,int(os.getenv("PREDICTION_REFRESH_SECONDS","21600")))
    result_interval=max(300,int(os.getenv("RESULT_POLL_SECONDS","3600")))
    monitoring_interval=max(3600,int(os.getenv("MODEL_MONITORING_REFRESH_SECONDS","86400")))
    next_live=next_fixture=next_research=next_prediction=next_result=next_monitoring=0.0
    while True:
        now=time.monotonic()
        if now>=next_fixture:
            db=SessionLocal()
            try:
                try: poll_fixtures(db)
                except Exception as exc: print("fixture poll:",str(exc),flush=True)
            finally: db.close()
            next_fixture=now+fixture_interval
        if now>=next_live:
            db=SessionLocal()
            try:
                try: poll_live(db)
                except Exception as exc: print("live poll:",str(exc),flush=True)
            finally: db.close()
            next_live=now+live_interval
        if now>=next_research:
            db=SessionLocal()
            try:
                try:
                    if os.getenv("RESEARCH_FEED_URL","").strip(): poll_research(db)
                    result=poll_research_sources(db)
                    if result.get("jobs_queued"): print("research source queue:",json.dumps(result),flush=True)
                except Exception as exc: print("research poll:",str(exc),flush=True)
            finally: db.close()
            next_research=now+research_interval
        if now>=next_prediction:
            db=SessionLocal()
            try:
                try: refresh_upcoming_predictions(db)
                except Exception as exc: print("prediction refresh:",str(exc),flush=True)
            finally: db.close()
            next_prediction=now+prediction_interval
        if now>=next_result:
            db=SessionLocal()
            try:
                try:
                    result=poll_completed_results(db)
                    if result.get("scorecards_ingested") or result.get("errors"):
                        print("completed result sync:",json.dumps(result),flush=True)
                except Exception as exc: print("completed result sync:",str(exc),flush=True)
            finally: db.close()
            next_result=now+result_interval
        if now>=next_monitoring:
            db=SessionLocal()
            try:
                try:
                    from app.ml.model_monitoring import refresh_model_monitoring
                    result=refresh_model_monitoring(db)
                    if result.get("models_monitored"):
                        print("model monitoring:",json.dumps(result),flush=True)
                except Exception as exc: print("model monitoring:",str(exc),flush=True)
            finally: db.close()
            next_monitoring=now+monitoring_interval
        try:
            if not run_once(): time.sleep(2)
        except Exception as exc:
            print("worker error:",str(exc),flush=True); time.sleep(3)

if __name__=="__main__": main()
