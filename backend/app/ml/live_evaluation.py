"""Post-match scoring of frozen live prediction snapshots."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Match, MatchStatus, Sport, Team
from app.ml.evaluation import score_predictions
from app.sports.platform_models import LivePredictionSnapshot, LivePredictionEvaluation


def _actual_result(match: Match, home_name: str, away_name: str) -> str | None:
    result = str(match.result or "").strip().lower()
    if result in {"home", "away", "draw"}:
        return result
    if result == home_name.lower():
        return "home"
    if result == away_name.lower():
        return "away"
    return None


def evaluate_live_predictions(db: Session, match_id: int) -> dict:
    match = db.get(Match, match_id)
    if match is None:
        raise LookupError("match not found")
    if match.status != MatchStatus.completed:
        raise ValueError("only completed matches can be evaluated")
    home, away = db.get(Team, match.home_team_id), db.get(Team, match.away_team_id)
    if home is None or away is None:
        raise ValueError("match is missing a participating team")
    actual = _actual_result(match, home.name, away.name)
    if actual is None or (match.sport == Sport.cricket and actual == "draw"):
        raise ValueError("match result cannot be mapped to the sport's outcome classes")

    snapshots = db.scalars(select(LivePredictionSnapshot).where(
        LivePredictionSnapshot.match_id == match_id
    ).order_by(LivePredictionSnapshot.created_at.asc(), LivePredictionSnapshot.id.asc())).all()
    existing_ids = set(db.scalars(select(LivePredictionEvaluation.snapshot_id).where(
        LivePredictionEvaluation.match_id == match_id
    )).all())
    evaluated_now = []
    skipped = 0

    for snapshot in snapshots:
        if snapshot.id in existing_ids:
            continue
        probabilities = {
            "home": snapshot.probability_home,
            "away": snapshot.probability_away,
        }
        if match.sport == Sport.football:
            probabilities["draw"] = snapshot.probability_draw
        if any(value is None for value in probabilities.values()):
            skipped += 1
            continue
        values = {key: float(value) for key, value in probabilities.items()}
        if any(not math.isfinite(value) or value < 0 for value in values.values()) or sum(values.values()) <= 0:
            skipped += 1
            continue
        metric = score_predictions([{"probabilities": values, "actual_result": actual}], match.sport.value)
        if metric["count"] != 1:
            skipped += 1
            continue
        total = sum(values.values())
        normalized = {key: value / total for key, value in values.items()}
        predicted = max(normalized, key=normalized.get)
        confidence = normalized[predicted]
        row = LivePredictionEvaluation(
            snapshot_id=snapshot.id,
            match_id=match.id,
            sport=match.sport.value,
            model_version=snapshot.model_version,
            actual_result=actual,
            predicted_result=predicted,
            confidence=confidence,
            log_loss=metric["log_loss"],
            brier_score=metric["brier_score"],
            evaluated_at=datetime.now(timezone.utc),
        )
        db.add(row)
        evaluated_now.append({
            "snapshot_id": snapshot.id,
            "model_version": snapshot.model_version,
            "log_loss": metric["log_loss"],
            "brier_score": metric["brier_score"],
        })

    db.flush()
    all_rows = db.scalars(select(LivePredictionEvaluation).where(
        LivePredictionEvaluation.match_id == match_id
    ).order_by(LivePredictionEvaluation.id.asc())).all()
    metrics = {
        "count": len(all_rows),
        "log_loss": sum(row.log_loss for row in all_rows) / len(all_rows) if all_rows else None,
        "brier_score": sum(row.brier_score for row in all_rows) / len(all_rows) if all_rows else None,
    }
    return {
        "match_id": match_id,
        "sport": match.sport.value,
        "actual_result": actual,
        "snapshots_found": len(snapshots),
        "evaluated_now": len(evaluated_now),
        "skipped": skipped,
        "already_evaluated": len(existing_ids),
        "metrics": metrics,
        "evaluations": evaluated_now,
        "note": "Frozen live probabilities are scored after completion and never rewritten. Metrics are observational, not calibration guarantees.",
    }
