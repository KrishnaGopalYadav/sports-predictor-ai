"""Time-aware player forecasts using recency weighting and empirical-Bayes rate shrinkage.

These are transparent historical rate estimates, not calibrated production player models.
"""
import json
import math
from datetime import timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.api.auth_routes import require_admin
from app.user_models import User
from app.models import Match, MatchStatus, Player
from app.sports.models import (
    CricketInnings, CricketBattingPerformance, CricketBowlingPerformance,
    FootballPlayerMatchStat,
)
from app.sports.learning_models import PlayerPrediction, LearningEvent

router = APIRouter(prefix="/api/v1", tags=["player intelligence"])


def _poisson_tail(lam: float, threshold: int) -> float:
    if threshold <= 0:
        return 1.0
    term = math.exp(-max(0.0, lam))
    cumulative = term
    for k in range(1, threshold):
        term *= max(0.0, lam) / k
        cumulative += term
    return max(0.0, min(1.0, 1.0 - cumulative))


def _weights(count: int, half_life: float = 5.0) -> list[float]:
    return [0.5 ** (index / half_life) for index in range(count)]


def _weighted_rate(values: list[float], exposures: list[float], weights: list[float]) -> tuple[float, float, float]:
    weighted_value = sum(value * weight for value, weight in zip(values, weights))
    weighted_exposure = sum(exposure * weight for exposure, weight in zip(exposures, weights))
    rate = weighted_value / weighted_exposure if weighted_exposure > 0 else 0.0
    effective_n = (sum(weights) ** 2 / sum(weight ** 2 for weight in weights)) if weights else 0.0
    return rate, weighted_exposure, effective_n


def _peer_rate(db: Session, model, metric: str, player_id: int, match: Match | None) -> float | None:
    if model == "cricket_batting":
        exposure_col = CricketBattingPerformance.balls_faced
        value_col = getattr(CricketBattingPerformance, metric)
        query = select(value_col, exposure_col).join(
            CricketInnings, CricketBattingPerformance.innings_id == CricketInnings.id
        ).join(Match, CricketInnings.match_id == Match.id).where(
            CricketBattingPerformance.player_id != player_id,
            Match.status == MatchStatus.completed,
        )
    elif model == "cricket_bowling":
        exposure_col = CricketBowlingPerformance.legal_balls
        value_col = getattr(CricketBowlingPerformance, metric)
        query = select(value_col, exposure_col).join(
            CricketInnings, CricketBowlingPerformance.innings_id == CricketInnings.id
        ).join(Match, CricketInnings.match_id == Match.id).where(
            CricketBowlingPerformance.player_id != player_id,
            Match.status == MatchStatus.completed,
        )
    else:
        exposure_col = FootballPlayerMatchStat.minutes_played
        value_col = getattr(FootballPlayerMatchStat, metric)
        query = select(value_col, exposure_col).join(
            Match, FootballPlayerMatchStat.match_id == Match.id
        ).where(
            FootballPlayerMatchStat.player_id != player_id,
            Match.status == MatchStatus.completed,
            FootballPlayerMatchStat.minutes_played > 0,
        )
    if match:
        query = query.where(Match.scheduled_at < match.scheduled_at)
        if match.competition_id is not None:
            query = query.where(Match.competition_id == match.competition_id)
    rows = db.execute(query.limit(5000)).all()
    total_value = sum(float(value or 0) for value, exposure in rows if float(exposure or 0) > 0)
    total_exposure = sum(float(exposure or 0) for value, exposure in rows if float(exposure or 0) > 0)
    return total_value / total_exposure if total_exposure > 0 else None


def _thresholds(payload: dict, default: list[int]) -> list[int]:
    try:
        values = [int(value) for value in payload.get("thresholds", default)]
    except (TypeError, ValueError):
        raise HTTPException(422, detail="thresholds must be integers")
    if not values or any(value < 1 or value > 1000 for value in values):
        raise HTTPException(422, detail="thresholds must be positive integers")
    return sorted(set(values))


def historical_player_forecast(player_id: int, payload: dict, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    player = db.get(Player, player_id)
    if player is None:
        raise HTTPException(404, detail="player not found")
    match_id = payload.get("match_id")
    match = db.get(Match, int(match_id)) if match_id is not None else None
    if match_id is not None and match is None:
        raise HTTPException(404, detail="target match not found")
    if match and player.sport.value != match.sport.value:
        raise HTTPException(422, detail="player and match sports differ")

    role = str(payload.get("role", "batter" if player.sport.value == "cricket" else "forward")).lower()
    metric = str(payload.get("metric", "runs" if player.sport.value == "cricket" else "goals")).lower()
    sample_limit = max(3, min(int(payload.get("lookback", 10)), 30))
    half_life = 5.0
    values: list[float] = []
    exposures: list[float] = []
    source_match_ids: list[int] = []
    prior_exposure = 0.0
    exposure_unit = "minutes"

    if player.sport.value == "cricket":
        if role in ("bowler", "bowling"):
            model_kind = "cricket_bowling"
            allowed = {"wickets", "runs_conceded"}
            stmt = select(CricketBowlingPerformance, Match).join(
                CricketInnings, CricketBowlingPerformance.innings_id == CricketInnings.id
            ).join(Match, CricketInnings.match_id == Match.id).where(
                CricketBowlingPerformance.player_id == player_id,
                Match.status == MatchStatus.completed,
            )
            exposure_unit = "legal_balls"
            prior_exposure = 120.0
            default_thresholds = [1, 2, 3]
        else:
            model_kind = "cricket_batting"
            allowed = {"runs", "fours", "sixes"}
            stmt = select(CricketBattingPerformance, Match).join(
                CricketInnings, CricketBattingPerformance.innings_id == CricketInnings.id
            ).join(Match, CricketInnings.match_id == Match.id).where(
                CricketBattingPerformance.player_id == player_id,
                Match.status == MatchStatus.completed,
            )
            exposure_unit = "balls_faced"
            prior_exposure = 120.0
            default_thresholds = [20, 30, 50] if metric == "runs" else [1, 2, 3]
        if metric not in allowed:
            raise HTTPException(422, detail="unsupported cricket player metric for selected role")
        if match:
            stmt = stmt.where(Match.scheduled_at < match.scheduled_at)
        history = db.execute(stmt.order_by(Match.scheduled_at.desc()).limit(sample_limit)).all()
        for performance, historical_match in history:
            values.append(float(getattr(performance, metric)))
            exposure = performance.legal_balls if model_kind == "cricket_bowling" else performance.balls_faced
            exposures.append(float(exposure))
            source_match_ids.append(historical_match.id)
        if not values:
            raise HTTPException(404, detail="no prior completed player performances available before the target match")
        expected_input = payload.get("expected_balls")
        if model_kind == "cricket_bowling" and payload.get("expected_overs") is not None:
            try:
                expected_exposure = float(payload["expected_overs"]) * 6.0
            except (TypeError, ValueError):
                raise HTTPException(422, detail="expected_overs must be numeric")
        elif expected_input is not None:
            try:
                expected_exposure = float(expected_input)
            except (TypeError, ValueError):
                raise HTTPException(422, detail="expected_balls must be numeric")
        else:
            recent_weights = _weights(len(exposures), half_life)
            expected_exposure = sum(value * weight for value, weight in zip(exposures, recent_weights)) / sum(recent_weights)
        if expected_exposure < 0 or expected_exposure > 600:
            raise HTTPException(422, detail="expected cricket exposure must be between 0 and 600 balls")
    else:
        model_kind = "football"
        allowed = {"goals", "assists", "shots", "shots_on_target", "tackles", "saves", "passes_completed"}
        if metric not in allowed:
            raise HTTPException(422, detail="unsupported football player metric")
        stmt = select(FootballPlayerMatchStat, Match).join(
            Match, FootballPlayerMatchStat.match_id == Match.id
        ).where(
            FootballPlayerMatchStat.player_id == player_id,
            Match.status == MatchStatus.completed,
            FootballPlayerMatchStat.minutes_played > 0,
        )
        if match:
            stmt = stmt.where(Match.scheduled_at < match.scheduled_at)
        history = db.execute(stmt.order_by(Match.scheduled_at.desc()).limit(sample_limit)).all()
        for performance, historical_match in history:
            values.append(float(getattr(performance, metric)))
            exposures.append(float(performance.minutes_played))
            source_match_ids.append(historical_match.id)
        if not values:
            raise HTTPException(404, detail="no prior completed player performances available before the target match")
        try:
            expected_exposure = float(payload.get("expected_minutes", 90))
        except (TypeError, ValueError):
            raise HTTPException(422, detail="expected_minutes must be numeric")
        if expected_exposure < 0 or expected_exposure > 120:
            raise HTTPException(422, detail="expected_minutes must be between 0 and 120")
        prior_exposure = 900.0
        default_thresholds = [1, 2, 3] if metric in ("shots", "shots_on_target", "passes_completed", "tackles") else [1, 2]

    recency_weights = _weights(len(values), half_life)
    player_rate, weighted_exposure, effective_n = _weighted_rate(values, exposures, recency_weights)
    peer_rate = _peer_rate(db, model_kind, metric, player_id, match)
    prior_rate = peer_rate if peer_rate is not None else player_rate
    shrunk_rate = ((player_rate * weighted_exposure) + (prior_rate * prior_exposure)) / (
        weighted_exposure + prior_exposure
    ) if weighted_exposure + prior_exposure > 0 else 0.0
    expected = max(0.0, shrunk_rate * expected_exposure)
    thresholds = _thresholds(payload, default_thresholds)
    source_match_ids = list(dict.fromkeys(source_match_ids))
    probabilities = {str(threshold): _poisson_tail(expected, threshold) for threshold in thresholds}
    version = "historical-player-shrinkage-v2"
    as_of = match.scheduled_at.isoformat() if match else None
    result = {
        "player_id": player_id, "match_id": match_id, "sport": player.sport.value,
        "role": role, "metric": metric, "expected_value": round(expected, 4),
        "threshold_probabilities": probabilities, "sample_size": len(values),
        "lookback_requested": sample_limit, "source_match_ids": source_match_ids,
        "model_version": version, "status": "experimental_shrunk_historical_rate",
        "as_of": as_of, "rate_per_exposure": round(shrunk_rate, 6),
        "unshrunk_player_rate": round(player_rate, 6), "peer_prior_rate": round(prior_rate, 6),
        "prior_exposure": prior_exposure, "weighted_player_exposure": round(weighted_exposure, 3),
        "expected_exposure": round(expected_exposure, 3), "exposure_unit": exposure_unit,
        "effective_sample_size": round(effective_n, 3),
        "recency_half_life_appearances": half_life,
        "warning": "Experimental empirical-Bayes historical rate estimate with Poisson tails; not a calibrated trained player model.",
    }
    if match:
        snapshot = {
            "sample_size": len(values), "source_match_ids": source_match_ids,
            "values": values, "exposures": exposures, "recency_weights": recency_weights,
            "peer_prior_rate": peer_rate, "prior_exposure": prior_exposure,
            "expected_exposure": expected_exposure, "exposure_unit": exposure_unit,
            "as_of": as_of,
        }
        row = PlayerPrediction(
            match_id=match.id, player_id=player_id, model_version=version, metric=metric,
            expected_value=expected, threshold_probabilities=json.dumps(probabilities),
            feature_snapshot=json.dumps(snapshot),
        )
        db.add(row)
        db.add(LearningEvent(match_id=match.id, event_type="historical_player_forecast",
            status="recorded", detail=json.dumps({
                "player_id": player_id, "metric": metric, "sample_size": len(values),
                "model_version": version, "prior_exposure": prior_exposure,
            })))
        db.commit()
        result["prediction_id"] = row.id
    return result


router.add_api_route("/players/{player_id}/historical-forecast", historical_player_forecast, methods=["POST"])
