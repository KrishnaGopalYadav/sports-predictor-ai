"""Real post-match evaluation of frozen, persisted predictions."""
from __future__ import annotations
import json
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Match, MatchStatus, Prediction, Sport
from app.ml.evaluation import score_predictions
from app.sports.learning_models import LearningEvent


def _actual_result(match: Match, home_name: str, away_name: str) -> str | None:
    result = (match.result or "").strip()
    if result in {"home", "away", "draw"}:
        return result
    if result == home_name:
        return "home"
    if result == away_name:
        return "away"
    return None


def evaluate_completed_match(db: Session, match_id: int) -> dict:
    match = db.get(Match, match_id)
    if match is None:
        raise LookupError("match not found")
    if match.status != MatchStatus.completed:
        raise ValueError("only completed matches can be evaluated")
    from app.models import Team
    home = db.get(Team, match.home_team_id)
    away = db.get(Team, match.away_team_id)
    if home is None or away is None:
        raise ValueError("match is missing a participating team")
    actual = _actual_result(match, home.name, away.name)
    if actual is None or (match.sport == Sport.cricket and actual == "draw"):
        raise ValueError("match result cannot be mapped to the sport's outcome classes")

    rows = db.scalars(select(Prediction).where(
        Prediction.match_id == match_id,
        Prediction.actual_result.is_(None),
    ).order_by(Prediction.created_at.asc(), Prediction.id.asc())).all()
    evaluated = []
    for row in rows:
        if row.probability_home is None or row.probability_away is None:
            continue
        probabilities = {"home": row.probability_home, "away": row.probability_away}
        if match.sport == Sport.football:
            if row.probability_draw is None:
                continue
            probabilities["draw"] = row.probability_draw
        metric = score_predictions(
            [{"probabilities": probabilities, "actual_result": actual}],
            sport=match.sport.value,
        )
        if metric["count"] != 1:
            continue
        row.actual_result = actual
        row.log_loss = metric["log_loss"]
        row.brier_score = metric["brier_score"]
        evaluated.append({
            "prediction_id": row.id, "model_version": row.model_version,
            "log_loss": row.log_loss, "brier_score": row.brier_score,
        })

    aggregate = score_predictions(
        [{"probabilities": {
            "home": item.probability_home,
            **({"draw": item.probability_draw} if match.sport == Sport.football else {}),
            "away": item.probability_away,
        }, "actual_result": actual} for item in rows
         if item.actual_result == actual and item.probability_home is not None
         and item.probability_away is not None
         and (match.sport == Sport.cricket or item.probability_draw is not None)],
        sport=match.sport.value,
    )
    event = LearningEvent(
        match_id=match_id,
        event_type="post_match_evaluation_completed",
        status="recorded",
        detail=json.dumps({
            "actual_result": actual,
            "predictions_evaluated": len(evaluated),
            "metrics": aggregate,
            "prediction_ids": [item["prediction_id"] for item in evaluated],
        }),
        dataset_kind="real",
    )
    db.add(event)
    db.flush()
    return {
        "match_id": match_id, "sport": match.sport.value,
        "actual_result": actual, "predictions_evaluated": len(evaluated),
        "predictions": evaluated, "metrics": aggregate,
        "learning_event_id": event.id,
        "note": "Predictions are scored after the result; frozen probabilities are not modified.",
    }
