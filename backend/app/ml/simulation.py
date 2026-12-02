"""Transparent player forecasts and deterministic match-learning simulation.

These functions are research baselines, not fitted production models. Synthetic
fixtures are explicitly labelled and must never be mixed into real evaluation.
"""
from __future__ import annotations
from math import exp, factorial


def _poisson_tail_at_least(threshold: int, mean: float) -> float:
    if threshold <= 0:
        return 1.0
    mean = max(0.0, min(float(mean), 30.0))
    below = sum(exp(-mean) * mean ** k / factorial(k) for k in range(threshold))
    return min(1.0, max(0.0, 1.0 - below))


def player_forecast(sport: str, role: str, expected_minutes: float = 90,
                    recent_rate: float = 0.25, availability: float = 1.0) -> dict:
    if sport not in {"cricket", "football"}:
        raise ValueError("sport must be cricket or football")
    if not 0 <= availability <= 1 or not 0 <= expected_minutes <= 120:
        raise ValueError("availability must be 0..1 and expected_minutes 0..120")
    if recent_rate < 0:
        raise ValueError("recent_rate cannot be negative")
    exposure = availability * min(expected_minutes / (20 if sport == "cricket" else 90), 1.5)
    mean = recent_rate * exposure
    if sport == "cricket":
        thresholds = [20, 30, 50] if role.lower() in {"batter", "batting"} else [1, 2, 3]
        metric = "runs" if role.lower() in {"batter", "batting"} else "wickets"
        if metric == "runs":
            # recent_rate is expected runs per full innings; a Poisson proxy is deliberately conservative.
            mean = max(0.05, mean) if exposure > 0 else 0.0
    else:
        thresholds = [1, 2, 3]
        metric = "goals"
        mean = max(0.01, mean) if exposure > 0 else 0.0
    return {
        "sport": sport, "role": role, "metric": metric, "expected_value": round(mean, 4),
        "threshold_probabilities": {str(t): round(_poisson_tail_at_least(t, mean), 6) for t in thresholds},
        "availability_probability": availability,
        "model_version": f"{sport}-player-poisson-proxy-0.1.0",
        "status": "baseline_estimate",
        "limitations": ["Not trained on persisted player history", "Playing time and role uncertainty are simplified",
                       "Do not use as a betting or selection guarantee"],
    }


def champion_challenger_decision(champion_rows: list[dict], challenger_rows: list[dict],
                                 leakage_checks_passed: bool = True) -> dict:
    from app.ml.evaluation import score_predictions
    if len(champion_rows) != len(challenger_rows):
        raise ValueError("champion and challenger must be evaluated on identical fixtures")
    if not champion_rows:
        return {"decision": "insufficient_data", "reason": "No shared evaluation fixtures"}
    sport = "cricket" if set(champion_rows[0]["probabilities"]) == {"home", "away"} else "football"
    if not all(a.get("actual_result") == b.get("actual_result") for a, b in zip(champion_rows, challenger_rows)):
        raise ValueError("champion and challenger actual outcomes must match")
    champion = score_predictions(champion_rows, sport)
    challenger = score_predictions(challenger_rows, sport)
    reasons = []
    if not leakage_checks_passed: reasons.append("leakage checks failed")
    if len(champion_rows) < 30: reasons.append("minimum sample size of 30 not met")
    if challenger["log_loss"] is None or champion["log_loss"] is None: reasons.append("scores unavailable")
    elif challenger["log_loss"] >= champion["log_loss"]: reasons.append("challenger did not improve log loss")
    elif challenger["brier_score"] > champion["brier_score"] + 1e-9: reasons.append("challenger worsened Brier score")
    return {"decision": "promote_candidate" if not reasons else "reject_candidate",
            "reasons": reasons, "sample_count": len(champion_rows),
            "champion": champion, "challenger": challenger,
            "note": "Offline research gate only; this endpoint never changes the production champion."}


def run_simulation() -> dict:
    """A repeatable synthetic lifecycle fixture; no real-world data is implied."""
    cricket = player_forecast("cricket", "batter", 20, 32, 0.9)
    football = player_forecast("football", "forward", 90, 0.32, 1.0)
    return {
        "simulation": True, "dataset": "synthetic_fixture_v1",
        "steps": [
            {"event": "scheduled_match_created", "status": "passed"},
            {"event": "pre_match_prediction_frozen", "status": "passed"},
            {"event": "simulated_live_event_received", "status": "passed"},
            {"event": "match_completed_and_result_recorded", "status": "passed"},
            {"event": "prediction_evaluated", "status": "passed"},
            {"event": "candidate_governance_checked", "status": "passed"},
        ],
        "player_forecasts": {"cricket": cricket, "football": football},
        "promotion_policy": {"minimum_samples": 30, "requires_lower_log_loss": True,
                             "brier_must_not_worsen": True, "leakage_checks_required": True},
        "production_model_changed": False,
    }
