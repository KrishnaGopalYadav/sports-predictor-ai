"""Strictly time-aware match feature generation.

Only completed matches with scheduled_at strictly before the target match's
scheduled time may contribute to a snapshot. The target and future matches are
never queried as feature evidence.
"""
from __future__ import annotations
import json
from datetime import datetime
from statistics import mean
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Match, MatchStatus, Team
from app.sports.models import CricketInnings, FootballMatchStat
from app.sports.feature_models import FeatureSnapshot

FEATURE_SET_VERSION = "team-form-v2"
LEGACY_FEATURE_SET_VERSION = "team-form-v1"


def _result_for_team(match: Match, team_id: int, team_name: str, opponent_name: str) -> str:
    result = (match.result or "").strip()
    if result == "draw":
        return "draw"
    if result == "home":
        return "win" if match.home_team_id == team_id else "loss"
    if result == "away":
        return "win" if match.away_team_id == team_id else "loss"
    if result == team_name:
        return "win"
    if result == opponent_name:
        return "loss"
    return "unknown"


def _team_features(db: Session, team: Team, matches: list[Match], lookback: int, as_of: datetime, venue_id: int | None = None, competition_id: int | None = None) -> tuple[dict, list[int]]:
    selected = [m for m in matches if team.id in (m.home_team_id, m.away_team_id)]
    selected.sort(key=lambda m: m.scheduled_at, reverse=True)
    selected = selected[:lookback]
    form = []
    scored, conceded = [], []
    source_ids = []
    opponent_ids = {m.away_team_id if m.home_team_id == team.id else m.home_team_id for m in selected}
    opponents = {row.id: row.name for row in db.scalars(select(Team).where(Team.id.in_(opponent_ids))).all()} if opponent_ids else {}
    for match in selected:
        opponent_id = match.away_team_id if match.home_team_id == team.id else match.home_team_id
        outcome = _result_for_team(match, team.id, team.name, opponents.get(opponent_id, ""))
        if outcome != "unknown":
            form.append(outcome)
        source_ids.append(match.id)
        if match.sport.value == "football":
            stat = db.get(FootballMatchStat, match.id)
            if stat is not None:
                is_home = match.home_team_id == team.id
                scored.append(float(stat.home_goals if is_home else stat.away_goals))
                conceded.append(float(stat.away_goals if is_home else stat.home_goals))
        elif match.sport.value == "cricket":
            innings = db.scalars(select(CricketInnings).where(CricketInnings.match_id == match.id)).all()
            opponent_runs = 0
            team_runs = 0
            for innings_row in innings:
                if innings_row.batting_team_id == team.id:
                    team_runs += innings_row.runs
                else:
                    opponent_runs += innings_row.runs
            if innings:
                scored.append(float(team_runs))
                conceded.append(float(opponent_runs))
    wins = form.count("win")
    draws = form.count("draw")
    losses = form.count("loss")
    total = len(form)
    latest = max((m.scheduled_at for m in selected), default=None)

    def scoped_summary(scope: list[Match]) -> tuple[int, float | None]:
        scoped = sorted(scope, key=lambda item: item.scheduled_at, reverse=True)[:lookback]
        scoped_form = []
        for item in scoped:
            opponent_id = item.away_team_id if item.home_team_id == team.id else item.home_team_id
            opponent = db.get(Team, opponent_id)
            outcome = _result_for_team(item, team.id, team.name, opponent.name if opponent else "")
            if outcome != "unknown":
                scoped_form.append(outcome)
        points = [1.0 if outcome == "win" else 0.5 if outcome == "draw" else 0.0 for outcome in scoped_form]
        return len(scoped_form), round(scoped_form.count("win") / len(scoped_form), 6) if scoped_form else None

    venue_matches = [item for item in matches if venue_id is not None and item.venue_id == venue_id
                     and team.id in (item.home_team_id, item.away_team_id)]
    competition_matches = [item for item in matches if competition_id is not None
                           and item.competition_id == competition_id
                           and team.id in (item.home_team_id, item.away_team_id)]
    venue_count, venue_rate = scoped_summary(venue_matches)
    competition_count, competition_rate = scoped_summary(competition_matches)
    recent_points = [1.0 if outcome == "win" else 0.5 if outcome == "draw" else 0.0
                     for outcome in form]
    recent = recent_points[:3]
    previous = recent_points[3:6]
    momentum = round(mean(recent) - mean(previous), 6) if recent and previous else None
    source_ids = sorted(set(source_ids + [item.id for item in venue_matches[:lookback]]
                            + [item.id for item in competition_matches[:lookback]]))
    return ({
        "team_id": team.id,
        "matches_used": len(selected),
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "win_rate": round(wins / total, 6) if total else None,
        "recent_form": list(reversed(form)),
        "days_since_last_match": max(0, (as_of - latest).days) if latest else None,
        "average_scored": round(mean(scored), 4) if scored else None,
        "average_conceded": round(mean(conceded), 4) if conceded else None,
        "venue_matches_used": venue_count,
        "venue_win_rate": venue_rate,
        "competition_matches_used": competition_count,
        "competition_win_rate": competition_rate,
        "recent_form_momentum": momentum,
    }, source_ids)


def build_match_features(db: Session, match_id: int, lookback: int = 5, feature_set_version: str = FEATURE_SET_VERSION) -> dict:
    if not 1 <= lookback <= 20:
        raise ValueError("lookback must be between 1 and 20")
    if feature_set_version not in {FEATURE_SET_VERSION, LEGACY_FEATURE_SET_VERSION}:
        raise ValueError("unsupported feature_set_version")
    target = db.get(Match, match_id)
    if target is None:
        raise LookupError("match not found")
    home = db.get(Team, target.home_team_id)
    away = db.get(Team, target.away_team_id)
    if home is None or away is None:
        raise ValueError("target match is missing a participating team")

    # Critical leakage guard: strictly earlier scheduled matches only.
    prior_matches = db.scalars(select(Match).where(
        Match.sport == target.sport,
        Match.status == MatchStatus.completed,
        Match.scheduled_at < target.scheduled_at,
        or_(
            Match.home_team_id.in_([home.id, away.id]),
            Match.away_team_id.in_([home.id, away.id]),
        ),
    ).order_by(Match.scheduled_at.desc())).all()

    home_features, home_sources = _team_features(db, home, prior_matches, lookback, target.scheduled_at,
        target.venue_id, target.competition_id)
    away_features, away_sources = _team_features(db, away, prior_matches, lookback, target.scheduled_at,
        target.venue_id, target.competition_id)
    source_ids = sorted(set(home_sources + away_sources))
    source_by_id = {m.id: m.scheduled_at for m in prior_matches}
    source_cutoff = max((source_by_id[mid] for mid in source_ids), default=None)
    features = {
        "feature_set_version": feature_set_version,
        "sport": target.sport.value,
        "as_of": target.scheduled_at.isoformat(),
        "home": home_features,
        "away": away_features,
        "source_match_ids": source_ids,
        "leakage_policy": "completed_matches_only_and_scheduled_at_strictly_before_target",
    }

    snapshot = db.scalar(select(FeatureSnapshot).where(
        FeatureSnapshot.match_id == target.id,
        FeatureSnapshot.feature_set_version == feature_set_version,
    ))
    values = {
        "sport": target.sport.value,
        "as_of": target.scheduled_at,
        "source_cutoff_at": source_cutoff,
        "source_match_ids": json.dumps(source_ids),
        "features": json.dumps(features, separators=(",", ":")),
    }
    if snapshot is None:
        snapshot = FeatureSnapshot(match_id=target.id,
            feature_set_version=feature_set_version, **values)
        db.add(snapshot)
    else:
        for key, value in values.items():
            setattr(snapshot, key, value)
    db.flush()
    return {"snapshot_id": snapshot.id, **features, "source_cutoff_at": source_cutoff.isoformat() if source_cutoff else None}
