"""Chronological Elo replay and walk-forward probability evaluation."""
from __future__ import annotations
import json
from itertools import groupby
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Match, MatchStatus, Sport, Team
from app.ml.baselines import cricket_match_baseline, football_match_baseline
from app.ml.evaluation import score_predictions
from app.sports.backtest_models import BacktestPrediction, BacktestRun


def _actual_result(match: Match, home_name: str, away_name: str, sport: str) -> str | None:
    result = (match.result or "").strip()
    if result in ({"home", "away"} if sport == "cricket" else {"home", "draw", "away"}):
        return result
    if result == home_name:
        return "home"
    if result == away_name:
        return "away"
    return None


def run_walk_forward_elo(db: Session, sport: str, k_factor: float = 20.0,
                         home_advantage: float = 55.0,
                         initial_rating: float = 1500.0) -> dict:
    if sport not in {"cricket", "football"}:
        raise ValueError("sport must be cricket or football")
    if not 1 <= k_factor <= 100 or not 0 <= home_advantage <= 200:
        raise ValueError("k_factor must be 1..100 and home_advantage 0..200")

    matches = db.scalars(select(Match).where(
        Match.sport == Sport(sport),
        Match.status == MatchStatus.completed,
    ).order_by(Match.scheduled_at.asc(), Match.id.asc())).all()
    ratings: dict[int, float] = {}
    scored_rows: list[dict] = []
    predictions: list[dict] = []
    latest_source = None

    for _, time_group in groupby(matches, key=lambda item: item.scheduled_at):
        pending_updates = []
        for match in time_group:
            home = db.get(Team, match.home_team_id)
            away = db.get(Team, match.away_team_id)
            if home is None or away is None:
                continue
            actual = _actual_result(match, home.name, away.name, sport)
            if actual is None:
                continue

            # Every match at the same scheduled instant sees the same pre-kickoff ratings.
            home_rating = ratings.get(home.id, initial_rating)
            away_rating = ratings.get(away.id, initial_rating)
            if sport == "cricket":
                p = cricket_match_baseline(home_rating, away_rating, home_advantage)
            else:
                p = football_match_baseline(home_rating, away_rating, home_advantage)
            probabilities = p["probabilities"]
            scored_rows.append({"probabilities": probabilities, "actual_result": actual})
            predictions.append({
                "match_id": match.id,
                "actual_result": actual,
                "probabilities": probabilities,
                "home_rating_before": home_rating,
                "away_rating_before": away_rating,
            })

            if sport == "cricket":
                expected_home_score = probabilities["home"]
                actual_home_score = 1.0 if actual == "home" else 0.0
            else:
                expected_home_score = probabilities["home"] + 0.5 * probabilities["draw"]
                actual_home_score = 1.0 if actual == "home" else 0.5 if actual == "draw" else 0.0
            change = k_factor * (actual_home_score - expected_home_score)
            pending_updates.append((home.id, away.id, change))
            latest_source = match.scheduled_at

        # Apply outcomes only after all fixtures at this kickoff time were predicted.
        for home_id, away_id, change in pending_updates:
            ratings[home_id] = ratings.get(home_id, initial_rating) + change
            ratings[away_id] = ratings.get(away_id, initial_rating) - change

    metrics = score_predictions(scored_rows, sport=sport)
    params = {
        "algorithm": "chronological_elo_replay_v1",
        "k_factor": k_factor,
        "home_advantage": home_advantage,
        "initial_rating": initial_rating,
        "prediction_before_update": True,
        "sort_order": ["scheduled_at", "match_id"],
    }
    run = BacktestRun(
        sport=sport,
        model_version=f"{sport}-elo-walkforward-1.0.0",
        parameters=json.dumps(params),
        sample_count=metrics["count"],
        log_loss=metrics["log_loss"],
        brier_score=metrics["brier_score"],
        ratings_after=json.dumps({str(k): round(v, 4) for k, v in ratings.items()}),
        source_cutoff_at=latest_source,
    )
    db.add(run)
    db.flush()
    for item in predictions:
        db.add(BacktestPrediction(
            run_id=run.id,
            match_id=item["match_id"],
            actual_result=item["actual_result"],
            probabilities=json.dumps(item["probabilities"], separators=(",", ":")),
            home_rating_before=item["home_rating_before"],
            away_rating_before=item["away_rating_before"],
        ))
    db.flush()
    return {
        "run_id": run.id,
        "sport": sport,
        "model_version": run.model_version,
        **metrics,
        "predictions_recorded": len(predictions),
        "ratings_after": json.loads(run.ratings_after),
        "source_cutoff_at": latest_source.isoformat() if latest_source else None,
        "parameters": params,
        "method": "Each prediction is scored before that match result updates Elo ratings.",
    }


def get_backtest_run(db: Session, run_id: int) -> dict | None:
    run = db.get(BacktestRun, run_id)
    if run is None:
        return None
    rows = db.scalars(select(BacktestPrediction).where(
        BacktestPrediction.run_id == run_id).order_by(BacktestPrediction.match_id.asc())).all()
    return {
        "run_id": run.id, "sport": run.sport, "model_version": run.model_version,
        "sample_count": run.sample_count, "log_loss": run.log_loss,
        "brier_score": run.brier_score, "parameters": json.loads(run.parameters),
        "ratings_after": json.loads(run.ratings_after),
        "source_cutoff_at": run.source_cutoff_at,
        "predictions": [{
            "match_id": row.match_id, "actual_result": row.actual_result,
            "probabilities": json.loads(row.probabilities),
            "home_rating_before": row.home_rating_before,
            "away_rating_before": row.away_rating_before,
        } for row in rows],
    }
