"""Rolling evaluation of promoted models on later completed matches."""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Match, MatchStatus, Prediction
from app.sports.model_registry import ModelVersion
from app.sports.monitoring_models import ModelMonitoringSnapshot
from app.sports.platform_models import BackgroundJob


def _score_predictions(rows, classes):
    labels, probabilities = [], []
    for prediction, match in rows:
        result = str(match.result or "").strip().lower()
        if result not in classes:
            continue
        raw = {
            "home": prediction.probability_home,
            "draw": prediction.probability_draw,
            "away": prediction.probability_away,
        }
        values = [max(0.0, float(raw.get(label) or 0.0)) for label in classes]
        total = sum(values)
        if total <= 0:
            continue
        probabilities.append([value / total for value in values])
        labels.append(classes.index(result))
    if not labels:
        return {"sample_count": 0, "log_loss": None, "brier_score": None,
                "accuracy": None, "expected_calibration_error": None}
    eps = 1e-12
    losses, briers, correct, bins = [], [], 0, [[] for _ in range(10)]
    for probs, actual in zip(probabilities, labels):
        losses.append(-math.log(max(eps, probs[actual])))
        briers.append(sum((probs[index] - (1.0 if index == actual else 0.0)) ** 2
                          for index in range(len(classes))))
        predicted = max(range(len(probs)), key=lambda index: probs[index])
        is_correct = int(predicted == actual)
        correct += is_correct
        confidence = max(probs)
        bucket = min(9, int(confidence * 10))
        bins[bucket].append((confidence, is_correct))
    ece = 0.0
    count = len(labels)
    for bucket in bins:
        if bucket:
            mean_confidence = sum(item[0] for item in bucket) / len(bucket)
            mean_accuracy = sum(item[1] for item in bucket) / len(bucket)
            ece += (len(bucket) / count) * abs(mean_confidence - mean_accuracy)
    return {
        "sample_count": count,
        "log_loss": sum(losses) / count,
        "brier_score": sum(briers) / count,
        "accuracy": correct / count,
        "expected_calibration_error": ece,
    }


def _latest_predictions(db: Session, model: ModelVersion, start: datetime, end: datetime):
    rows = db.execute(
        select(Prediction, Match)
        .join(Match, Prediction.match_id == Match.id)
        .where(
            Prediction.model_version == model.model_version,
            Match.status == MatchStatus.completed,
            Match.scheduled_at >= start,
            Match.scheduled_at <= end,
            Prediction.created_at < Match.scheduled_at,
        )
        .order_by(Match.id.asc(), Prediction.created_at.desc(), Prediction.id.desc())
    ).all()
    latest, seen = [], set()
    for prediction, match in rows:
        if match.id in seen:
            continue
        seen.add(match.id)
        latest.append((prediction, match))
    return latest


def refresh_model_monitoring(db: Session, sport: str | None = None, window_days: int = 90,
                             min_samples: int = 20) -> dict:
    window_days = max(7, min(int(window_days), 365))
    min_samples = max(5, min(int(min_samples), 100))
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=window_days)
    query = db.query(ModelVersion).filter_by(status="champion")
    if sport:
        query = query.filter_by(sport=sport)
    models = query.order_by(ModelVersion.sport.asc(), ModelVersion.created_at.desc()).all()
    results = []
    monitored_sports = set()
    for model in models:
        if model.sport in monitored_sports:
            continue
        monitored_sports.add(model.sport)
        classes = json.loads(model.classes_json)
        rows = _latest_predictions(db, model, start, now)
        metrics = _score_predictions(rows, classes)
        reasons = []
        status = "insufficient_data"
        if metrics["sample_count"] >= min_samples:
            baseline_loss = model.log_loss
            baseline_brier = model.brier_score
            loss_limit = max(baseline_loss * 1.25, baseline_loss + 0.05)
            brier_limit = max(baseline_brier * 1.25, baseline_brier + 0.05)
            if metrics["log_loss"] > loss_limit:
                reasons.append("rolling_log_loss_exceeds_holdout_baseline")
            if metrics["brier_score"] > brier_limit:
                reasons.append("rolling_brier_exceeds_holdout_baseline")
            if metrics["expected_calibration_error"] > 0.15:
                reasons.append("rolling_calibration_error_above_0_15")
            status = "warning" if reasons else "healthy"
        snapshot = ModelMonitoringSnapshot(
            model_version_id=model.id, sport=model.sport, window_days=window_days,
            window_start=start, window_end=now, sample_count=metrics["sample_count"],
            log_loss=metrics["log_loss"], brier_score=metrics["brier_score"],
            accuracy=metrics["accuracy"], expected_calibration_error=metrics["expected_calibration_error"],
            baseline_log_loss=model.log_loss, baseline_brier_score=model.brier_score,
            status=status, warning_reasons_json=json.dumps(reasons), evaluated_at=now,
        )
        db.add(snapshot)
        results.append({
            "model_id": model.id, "model_version": model.model_version,
            **metrics, "baseline_log_loss": model.log_loss, "baseline_brier_score": model.brier_score,
            "status": status, "warning_reasons": reasons,
        })
        if status == "warning" and metrics["sample_count"] >= 35:
            candidate = db.query(ModelVersion).filter_by(sport=model.sport, status="candidate").first()
            queued_jobs = db.query(BackgroundJob).filter(
                BackgroundJob.job_type == "model_training",
                BackgroundJob.status.in_(["queued", "running"]),
            ).all()
            already_queued = any(json.loads(job.payload).get("sport") == model.sport for job in queued_jobs)
            if candidate is None and not already_queued:
                db.add(BackgroundJob(
                    job_type="model_training",
                    payload=json.dumps({"sport": model.sport, "reason": "monitoring_drift",
                                        "champion_model_version": model.model_version}),
                    status="queued", attempts=0, available_at=now, created_at=now,
                ))
    db.commit()
    return {"window_days": window_days, "minimum_samples": min_samples,
            "models_monitored": len(results), "items": results, "evaluated_at": now}


def latest_model_monitoring(db: Session, model_id: int, limit: int = 30) -> list[dict]:
    rows = db.scalars(select(ModelMonitoringSnapshot).where(
        ModelMonitoringSnapshot.model_version_id == model_id
    ).order_by(ModelMonitoringSnapshot.evaluated_at.desc()).limit(max(1, min(int(limit), 100)))).all()
    return [{
        "id": row.id, "model_version_id": row.model_version_id, "sport": row.sport,
        "window_days": row.window_days, "window_start": row.window_start,
        "window_end": row.window_end, "sample_count": row.sample_count,
        "log_loss": row.log_loss, "brier_score": row.brier_score, "accuracy": row.accuracy,
        "expected_calibration_error": row.expected_calibration_error,
        "baseline_log_loss": row.baseline_log_loss, "baseline_brier_score": row.baseline_brier_score,
        "status": row.status, "warning_reasons": json.loads(row.warning_reasons_json),
        "evaluated_at": row.evaluated_at,
    } for row in rows]
