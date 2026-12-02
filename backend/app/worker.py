"""Polling worker. Provider-dependent handlers fail visibly until adapters are configured."""
import json, os, time
from datetime import datetime, timezone, timedelta
from sqlalchemy import select
from app.database import SessionLocal
from app.sports.platform_models import BackgroundJob, UserNotification

def poll_research(db):
    from app.api.platform_routes import add_research_document
    url=os.getenv("RESEARCH_FEED_URL","")
    if not url: raise RuntimeError("set RESEARCH_FEED_URL to a permitted normalized research feed")
    token=os.getenv("RESEARCH_PROVIDER_TOKEN","")
    data=_fetch_json(url,token); results=[]
    for document in data.get("documents",[]):
        results.append(add_research_document(document,db))
    return {"documents_received":len(results)}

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
            elif job.job_type=="model_training":
                from app.ml.trained_models import train_candidate
                train_candidate(db,str(payload["sport"]))
            else:
                raise RuntimeError(f"{job.job_type} requires a configured provider/model handler; job was not silently marked complete")
            job.status,job.finished_at,job.last_error="completed",datetime.now(timezone.utc),None; db.commit()
        except Exception as exc:
            db.rollback(); job=db.get(BackgroundJob,job.id); job.last_error=str(exc)[:2000]
            if job.attempts>=5: job.status="failed"
            else: job.status="queued"; job.available_at=datetime.now(timezone.utc)+timedelta(seconds=min(3600,15*(2**job.attempts)))
            db.commit()
        return True
    finally: db.close()

def main():
    interval=max(1,int(os.getenv("WORKER_POLL_SECONDS","3")))
    while True:
        try:
            if not run_once(): time.sleep(interval)
        except Exception: time.sleep(interval)

if __name__=="__main__": main()
