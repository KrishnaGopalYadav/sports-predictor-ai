"""Strictly time-aware match feature generation.

Only completed matches and verified evidence available by the explicit feature
as-of time may contribute to a snapshot. Inference uses prediction time; training
uses the target match kickoff as its simulated information cutoff.
"""
from __future__ import annotations
import json
from datetime import datetime, timezone
from statistics import mean
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Match, MatchStatus, Sport, Team, Player
from app.sports.models import CricketInnings, FootballMatchStat
from app.sports.feature_models import FeatureSnapshot
from app.sports.evidence import evidence_as_of

FEATURE_SET_VERSION = "team-form-v4"
PREVIOUS_FEATURE_SET_VERSION = "team-form-v3"
SECOND_PREVIOUS_FEATURE_SET_VERSION = "team-form-v2"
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
        "days_since_last_match": max(0, (_utc(as_of) - _utc(latest)).days) if latest else None,
        "average_scored": round(mean(scored), 4) if scored else None,
        "average_conceded": round(mean(conceded), 4) if conceded else None,
        "venue_matches_used": venue_count,
        "venue_win_rate": venue_rate,
        "competition_matches_used": competition_count,
        "competition_win_rate": competition_rate,
        "recent_form_momentum": momentum,
    }, source_ids)



def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _evidence_features(db: Session, target: Match, as_of: datetime, home: Team, away: Team) -> dict:
    records = evidence_as_of(db, target.id, as_of)
    team_scores = {home.id: [], away.id: []}
    lineup_confirmed = {home.id: 0.0, away.id: 0.0}
    lineup_known = {home.id: 0.0, away.id: 0.0}
    weather_known = 0.0
    toss_known = 0.0
    weather = {"rain_probability": None, "wind_kph": None,
               "pitch_spin_friendly": 0.0, "pitch_seam_friendly": 0.0,
               "toss_winner_home": 0.0, "toss_decision_bat": 0.0}
    evidence_sources = []

    def team_for(record: dict, value: dict) -> int | None:
        key = record.get("subject_key")
        explicit_team = value.get("team_id")
        if str(explicit_team) in {str(home.id), str(away.id)}:
            return int(explicit_team)
        if record.get("subject_type") == "team":
            candidate = value.get("team_id", key)
            if str(candidate) in {str(home.id), str(away.id)}:
                return int(candidate)
            if str(candidate).casefold() == home.name.casefold(): return home.id
            if str(candidate).casefold() == away.name.casefold(): return away.id
        if record.get("subject_type") == "player":
            candidate = value.get("player_id", key)
            player = None
            try: player = db.get(Player, int(candidate))
            except (TypeError, ValueError): pass
            if player is None and candidate:
                player = db.query(Player).filter(Player.name.ilike(str(candidate))).first()
            team_id = value.get("team_id") or (player.team_id if player else None)
            try:
                team_id = int(team_id) if team_id is not None else None
            except (TypeError, ValueError):
                team_id = None
            if team_id in (home.id, away.id):
                return team_id
        return None

    for record in records:
        value = record.get("value") if isinstance(record.get("value"), dict) else {}
        evidence_type = str(record.get("evidence_type", "")).lower()
        confidence = float(record.get("confidence") or 0.0)
        evidence_sources.append({
            "evidence_id": record["id"], "evidence_type": evidence_type,
            "subject_type": record["subject_type"], "subject_key": record.get("subject_key"),
            "source_name": record["source_name"], "source_url": record.get("source_url"),
            "confidence": confidence, "observed_at": record["observed_at"].isoformat() if record.get("observed_at") else None,
            "verified_at": record["verified_at"].isoformat() if record.get("verified_at") else None, "value": value,
        })
        if confidence < 0.6:
            continue
        team_id = team_for(record, value)
        if evidence_type in {"player_availability", "injury_status", "availability"} and team_id in team_scores:
            status = str(value.get("status") or value.get("availability") or value.get("injury_status") or "").lower()
            unavailable = 1.0 if status in {"out", "unavailable", "injured", "injury", "suspended"} else (
                0.5 if status in {"doubtful", "questionable", "limited"} else (
                    1.0 if value.get("available") is False else 0.0 if value.get("available") is True else None))
            if unavailable is not None:
                team_scores[team_id].append((unavailable, confidence))
        elif evidence_type in {"lineup_confirmation", "lineup_status"} and team_id in lineup_confirmed:
            status = str(value.get("status") or value.get("lineup_status") or "").lower()
            lineup_known[team_id] = 1.0
            if value.get("confirmed") is True or status in {"confirmed", "starting", "in_lineup", "announced"}:
                lineup_confirmed[team_id] = 1.0
        elif evidence_type in {"weather", "weather_forecast"}:
            weather_known = 1.0
            rain = value.get("rain_probability", value.get("precipitation_probability"))
            wind = value.get("wind_kph", value.get("wind_speed_kph"))
            try:
                rain_value = float(rain) if rain is not None else None
                if rain_value is not None and rain_value > 1: rain_value /= 100.0
                if rain_value is not None: weather["rain_probability"] = max(0.0, min(1.0, rain_value))
            except (TypeError, ValueError): pass
            try:
                wind_value = float(wind) if wind is not None else None
                if wind_value is not None: weather["wind_kph"] = max(0.0, min(150.0, wind_value))
            except (TypeError, ValueError): pass
        elif evidence_type == "pitch_condition":
            weather_known = 1.0
            condition = str(value.get("condition") or value.get("type") or "").lower()
            weather["pitch_spin_friendly"] = 1.0 if any(word in condition for word in ("spin", "slow", "dry")) else 0.0
            weather["pitch_seam_friendly"] = 1.0 if any(word in condition for word in ("seam", "fast", "green")) else 0.0
        elif evidence_type == "toss_result":
            toss_known = 1.0
            winner = str(value.get("winner") or value.get("winner_team") or "").lower()
            if winner in {"home", str(home.id), home.name.lower()}: weather["toss_winner_home"] = 1.0
            elif winner in {"away", str(away.id), away.name.lower()}: weather["toss_winner_home"] = -1.0
            decision = str(value.get("decision") or "").lower()
            if decision in {"bat", "batting"}: weather["toss_decision_bat"] = 1.0
            elif decision in {"field", "bowl", "bowling"}: weather["toss_decision_bat"] = -1.0

    def absence(team_id: int) -> tuple[float, float]:
        values = team_scores[team_id]
        if not values: return 0.0, 0.0
        weight = sum(conf for _, conf in values)
        score = sum(value * conf for value, conf in values) / weight if weight else 0.0
        return score, min(1.0, len(values) / 11.0)

    home_absence, home_coverage = absence(home.id)
    away_absence, away_coverage = absence(away.id)
    return {
        "home_absence_score": round(home_absence, 6),
        "away_absence_score": round(away_absence, 6),
        "home_availability_coverage": round(home_coverage, 6),
        "away_availability_coverage": round(away_coverage, 6),
        "home_lineup_confirmed": lineup_confirmed[home.id],
        "away_lineup_confirmed": lineup_confirmed[away.id],
        "home_lineup_known": lineup_known[home.id],
        "away_lineup_known": lineup_known[away.id],
        "weather_known": weather_known,
        "toss_known": toss_known,
        "rain_probability": weather["rain_probability"],
        "wind_kph": weather["wind_kph"],
        "pitch_spin_friendly": weather["pitch_spin_friendly"],
        "pitch_seam_friendly": weather["pitch_seam_friendly"],
        "toss_winner_home": weather["toss_winner_home"],
        "toss_decision_bat": weather["toss_decision_bat"],
        "evidence_count": len(evidence_sources),
        "evidence_as_of": as_of.isoformat(),
        "evidence_sources": evidence_sources,
    }


def build_match_features(db: Session, match_id: int, lookback: int = 5, feature_set_version: str = FEATURE_SET_VERSION, as_of: datetime | None = None) -> dict:
    if not 1 <= lookback <= 20:
        raise ValueError("lookback must be between 1 and 20")
    if feature_set_version not in {
        FEATURE_SET_VERSION, PREVIOUS_FEATURE_SET_VERSION,
        SECOND_PREVIOUS_FEATURE_SET_VERSION, LEGACY_FEATURE_SET_VERSION,
    }:
        raise ValueError("unsupported feature_set_version")
    target = db.get(Match, match_id)
    if target is None:
        raise LookupError("match not found")
    home = db.get(Team, target.home_team_id)
    away = db.get(Team, target.away_team_id)
    if home is None or away is None:
        raise ValueError("target match is missing a participating team")
    target_time = _utc(target.scheduled_at)
    cutoff = _utc(as_of) if as_of is not None else target_time
    if cutoff > target_time:
        raise ValueError("as_of cannot be later than the target match scheduled time")

    # Critical leakage guard: only completed matches known by the feature as-of time.
    prior_query = select(Match).where(
        Match.sport == target.sport,
        Match.status == MatchStatus.completed,
        Match.scheduled_at < cutoff,
        or_(
            Match.home_team_id.in_([home.id, away.id]),
            Match.away_team_id.in_([home.id, away.id]),
        ),
    )
    # v4 keeps cricket form comparisons within the same known format/gender/team class.
    # Older feature versions retain their original cross-format behavior for champion replay.
    if feature_set_version == FEATURE_SET_VERSION and target.sport == Sport.cricket:
        if target.match_format:
            prior_query = prior_query.where(Match.match_format == target.match_format)
        if target.gender:
            prior_query = prior_query.where(Match.gender == target.gender)
        if target.team_type:
            prior_query = prior_query.where(Match.team_type == target.team_type)
        if target.balls_per_over is not None:
            prior_query = prior_query.where(Match.balls_per_over == target.balls_per_over)
    prior_matches = db.scalars(prior_query.order_by(Match.scheduled_at.desc())).all()

    home_features, home_sources = _team_features(db, home, prior_matches, lookback, cutoff,
        target.venue_id, target.competition_id)
    away_features, away_sources = _team_features(db, away, prior_matches, lookback, cutoff,
        target.venue_id, target.competition_id)
    source_ids = sorted(set(home_sources + away_sources))
    source_by_id = {m.id: m.scheduled_at for m in prior_matches}
    source_cutoff = max((source_by_id[mid] for mid in source_ids), default=None)
    features = {
        "feature_set_version": feature_set_version,
        "sport": target.sport.value,
        "as_of": cutoff.isoformat(),
        "home": home_features,
        "away": away_features,
        "source_match_ids": source_ids,
        "leakage_policy": "completed_matches_scheduled_strictly_before_feature_as_of",
    }
    if feature_set_version == FEATURE_SET_VERSION:
        known = [bool(target.match_format), bool(target.gender), bool(target.team_type), target.balls_per_over is not None]
        features["match_context"] = {
            "match_format": target.match_format,
            "gender": target.gender,
            "team_type": target.team_type,
            "balls_per_over": target.balls_per_over,
            "scheduled_overs": target.scheduled_overs,
            "format_known": float(bool(target.match_format)),
            "gender_known": float(bool(target.gender)),
            "team_type_known": float(bool(target.team_type)),
            "balls_per_over_known": float(target.balls_per_over is not None),
            "metadata_completeness": round(sum(known) / len(known), 6),
        }
    if feature_set_version in {FEATURE_SET_VERSION, PREVIOUS_FEATURE_SET_VERSION}:
        evidence_features = _evidence_features(db, target, cutoff, home, away)
        features["context"] = {key: value for key, value in evidence_features.items() if key not in {"evidence_sources", "evidence_as_of"}}
        features["context_evidence"] = evidence_features["evidence_sources"]
        features["evidence_as_of"] = evidence_features["evidence_as_of"]

    snapshot = db.scalar(select(FeatureSnapshot).where(
        FeatureSnapshot.match_id == target.id,
        FeatureSnapshot.feature_set_version == feature_set_version,
    ))
    snapshot_features = dict(features)
    snapshot_features.pop("as_of", None)
    snapshot_features.pop("evidence_as_of", None)
    values = {
        "sport": target.sport.value,
        "as_of": cutoff,
        "source_cutoff_at": source_cutoff,
        "source_match_ids": json.dumps(source_ids),
        "features": json.dumps(snapshot_features, separators=(",", ":")),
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
