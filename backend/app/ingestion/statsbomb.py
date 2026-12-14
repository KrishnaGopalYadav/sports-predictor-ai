"""Ingest local StatsBomb Open Data match/event JSON exports.

The adapter accepts a checkout/export root with data/matches and data/events folders.
It does not download data or imply commercial/redistribution rights.
"""
from __future__ import annotations
import argparse, json
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models import Competition, Match, MatchEvent, MatchStatus, Player, Sport, Team, Venue
from app.sports.models import ExternalIdentity, FootballMatchStat, FootballPlayerMatchStat
from pathlib import Path
from typing import Any


def normalize_match(match: dict[str, Any], events: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(match, dict):
        raise ValueError("StatsBomb match must be a JSON object")
    home_data = match.get("home_team") or {}
    away_data = match.get("away_team") or {}
    if not isinstance(home_data, dict) or not isinstance(away_data, dict):
        raise ValueError("StatsBomb home/away team metadata must be JSON objects")
    home = home_data.get("home_team_name")
    away = away_data.get("away_team_name")
    if not home or not away:
        raise ValueError("StatsBomb match is missing home or away team")
    if match.get("match_id") is None:
        raise ValueError("StatsBomb match is missing match_id")
    if match.get("home_score") is None or match.get("away_score") is None:
        raise ValueError("StatsBomb completed match is missing a final score")
    home_goals = int(match["home_score"])
    away_goals = int(match["away_score"])
    if home_goals < 0 or away_goals < 0:
        raise ValueError("StatsBomb final scores cannot be negative")
    match_date = str(match.get("match_date") or "")
    if not match_date:
        raise ValueError("StatsBomb match is missing match_date")
    datetime.fromisoformat(match_date)
    if events is None:
        events = []
    if not isinstance(events, list) or any(not isinstance(event, dict) for event in events):
        raise ValueError("StatsBomb events must be a list of JSON objects")
    players: dict[str, dict[str, Any]] = {}
    team_xg: dict[str, float] = {}
    for event in events:
        player = (event.get("player") or {}).get("name")
        if not player:
            continue
        row = players.setdefault(player, {"goals": 0, "assists": 0, "shots": 0,
            "shots_on_target": 0, "passes_completed": 0, "tackles": 0, "saves": 0,
            "team_name": None, "provider_player_id": None})
        row["team_name"] = ((event.get("team") or {}).get("name")
                            or (event.get("team") or {}).get("team_name")
                            or row["team_name"])
        row["provider_player_id"] = (event.get("player") or {}).get("id") or row["provider_player_id"]
        kind = (event.get("type") or {}).get("name")
        if kind == "Shot":
            row["shots"] += 1
            shot = event.get("shot") or {}
            xg_value = shot.get("statsbomb_xg", shot.get("xg"))
            if xg_value is not None and row["team_name"]:
                team_xg[row["team_name"]] = team_xg.get(row["team_name"], 0.0) + float(xg_value)
            outcome = (shot.get("outcome") or {}).get("name")
            if outcome in {"Goal", "Saved", "Saved to Post"}:
                row["shots_on_target"] += 1
            if outcome == "Goal":
                row["goals"] += 1
        elif kind == "Pass":
            pass_data = event.get("pass") or {}
            if pass_data.get("outcome") is None:
                row["passes_completed"] += 1
            if pass_data.get("goal_assist"):
                row["assists"] += 1
        elif kind == "Duel" and (event.get("duel") or {}).get("type", {}).get("name") == "Tackle":
            row["tackles"] += 1
        elif kind == "Goal Keeper":
            row["saves"] += 1
    return {
        "provider": "statsbomb_open_data", "sport": "football",
        "external_id": str(match["match_id"]),
        "match_date": match_date,
        "competition": (match.get("competition") or {}).get("competition_name"),
        "season": str((match.get("season") or {}).get("season_name", "")),
        "home_team": home, "away_team": away,
        "home_score": home_goals, "away_score": away_goals,
        "result": "home" if home_goals > away_goals else "away" if away_goals > home_goals else "draw",
        "venue": (match.get("stadium") or {}).get("name"),
        "events_count": len(events), "players": players,
        "home_xg": team_xg.get(home, 0.0) if events else None,
        "away_xg": team_xg.get(away, 0.0) if events else None,
        "raw_events": events,
    }




def _team(db: Session, name: str) -> Team:
    row = db.scalar(select(Team).where(Team.sport == Sport.football, Team.name == name))
    if row is None:
        row = Team(sport=Sport.football, name=name)
        db.add(row)
        db.flush()
    return row


def persist_match(db: Session, item: dict[str, Any]) -> bool:
    """Persist one normalized StatsBomb match and its structured player statistics.

    The provider-scoped identity makes repeated imports safe. Raw match JSON is
    retained on the match row; event-derived aggregates are stored separately.
    """
    external_id = str(item["external_id"])
    identity = db.scalar(select(ExternalIdentity).where(
        ExternalIdentity.provider == "statsbomb_open_data",
        ExternalIdentity.sport == "football",
        ExternalIdentity.entity_type == "match",
        ExternalIdentity.external_id == external_id,
    ))
    if identity is not None:
        return False

    existing = db.scalar(select(Match).where(Match.external_id == f"statsbomb:{external_id}"))
    if existing is not None:
        db.add(ExternalIdentity(provider="statsbomb_open_data", sport="football",
            entity_type="match", external_id=external_id, internal_id=existing.id))
        db.flush()
        return False

    home = _team(db, item["home_team"])
    away = _team(db, item["away_team"])
    competition = None
    if item.get("competition"):
        competition = db.scalar(select(Competition).where(
            Competition.sport == Sport.football,
            Competition.name == item["competition"],
            Competition.season == item.get("season"),
        ))
        if competition is None:
            competition = Competition(sport=Sport.football, name=item["competition"],
                season=item.get("season"))
            db.add(competition)
            db.flush()

    venue_id = None
    if item.get("venue"):
        venue = db.scalar(select(Venue).where(
            Venue.sport == Sport.football, Venue.name == item["venue"]))
        if venue is None:
            venue = Venue(sport=Sport.football, name=item["venue"])
            db.add(venue)
            db.flush()
        venue_id = venue.id

    match_date = datetime.fromisoformat(str(item["match_date"])).replace(
        tzinfo=timezone.utc)
    match = Match(
        sport=Sport.football,
        external_id=f"statsbomb:{external_id}",
        competition_id=competition.id if competition else None,
        venue_id=venue_id,
        home_team_id=home.id,
        away_team_id=away.id,
        scheduled_at=match_date,
        status=MatchStatus.completed,
        result=item["result"],
        raw_payload=json.dumps(item, separators=(",", ":"), default=str),
    )
    db.add(match)
    db.flush()
    db.add(ExternalIdentity(provider="statsbomb_open_data", sport="football",
        entity_type="match", external_id=external_id, internal_id=match.id))
    for sequence, event in enumerate(item.get("raw_events", []), start=1):
        event_type = (event.get("type") or {}).get("name") or "unknown"
        db.add(MatchEvent(
            match_id=match.id,
            external_id=str(event["id"]) if event.get("id") is not None else None,
            sequence_no=sequence,
            event_type=event_type,
            payload=json.dumps(event, separators=(",", ":"), default=str),
        ))
    db.add(FootballMatchStat(
        match_id=match.id, home_goals=item["home_score"],
        away_goals=item["away_score"], home_xg=item.get("home_xg"),
        away_xg=item.get("away_xg"), source_provider="statsbomb_open_data",
    ))

    for player_name, stats in item.get("players", {}).items():
        team = _team(db, stats["team_name"]) if stats.get("team_name") else None
        player = db.scalar(select(Player).where(
            Player.sport == Sport.football, Player.name == player_name))
        if player is None:
            player = Player(sport=Sport.football, name=player_name,
                team_id=team.id if team else None)
            db.add(player)
            db.flush()
        elif player.team_id is None and team is not None:
            player.team_id = team.id

        db.add(FootballPlayerMatchStat(
            match_id=match.id, player_id=player.id,
            team_id=team.id if team else None,
            goals=int(stats.get("goals", 0)),
            assists=int(stats.get("assists", 0)),
            shots=int(stats.get("shots", 0)),
            shots_on_target=int(stats.get("shots_on_target", 0)),
            passes_completed=int(stats.get("passes_completed", 0)),
            tackles=int(stats.get("tackles", 0)),
            saves=int(stats.get("saves", 0)),
        ))
        provider_player_id = stats.get("provider_player_id")
        if provider_player_id is not None:
            player_identity = db.scalar(select(ExternalIdentity).where(
                ExternalIdentity.provider == "statsbomb_open_data",
                ExternalIdentity.sport == "football",
                ExternalIdentity.entity_type == "player",
                ExternalIdentity.external_id == str(provider_player_id),
            ))
            if player_identity is None:
                db.add(ExternalIdentity(provider="statsbomb_open_data",
                    sport="football", entity_type="player",
                    external_id=str(provider_player_id), internal_id=player.id))
    return True


def ingest_directory(root: Path, output: Path, load_db: bool = False) -> dict[str, Any]:
    matches_root = root / "data" / "matches"
    events_root = root / "data" / "events"
    if not matches_root.is_dir() or not events_root.is_dir():
        raise ValueError("expected StatsBomb Open Data layout: data/matches and data/events")
    output.mkdir(parents=True, exist_ok=True)
    normalized = output / "matches.jsonl"
    counts = {
        "matches_seen": 0, "matches_normalized": 0, "matches_loaded": 0,
        "duplicates_skipped": 0, "missing_events": 0, "matches_with_events": 0,
        "matches_without_events": 0, "events": 0, "player_stat_rows": 0, "invalid": 0,
    }
    coverage = {key: {} for key in ("competitions", "seasons", "competition_seasons", "teams")}
    match_dates: list[str] = []
    db = SessionLocal() if load_db else None
    try:
        with normalized.open("w", encoding="utf-8") as target:
            for match_file in sorted(matches_root.glob("*/*.json")):
                try:
                    matches = json.loads(match_file.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    counts["invalid"] += 1
                    continue
                if not isinstance(matches, list):
                    counts["invalid"] += 1
                    continue
                for match in matches:
                    counts["matches_seen"] += 1
                    provider_match_id = match.get("match_id") if isinstance(match, dict) else None
                    if provider_match_id is None or not str(provider_match_id).isdigit():
                        counts["invalid"] += 1
                        continue
                    event_file = events_root / f"{provider_match_id}.json"
                    if event_file.exists():
                        try:
                            events = json.loads(event_file.read_text(encoding="utf-8"))
                        except (OSError, json.JSONDecodeError):
                            counts["invalid"] += 1
                            continue
                    else:
                        counts["missing_events"] += 1
                        events = []
                    try:
                        item = normalize_match(match, events)
                    except (KeyError, TypeError, ValueError):
                        counts["invalid"] += 1
                        continue

                    target.write(json.dumps(item, separators=(",", ":"), default=str) + "\n")
                    counts["matches_normalized"] += 1
                    counts["events"] += item["events_count"]
                    counts["player_stat_rows"] += len(item["players"])
                    if item["events_count"]:
                        counts["matches_with_events"] += 1
                    else:
                        counts["matches_without_events"] += 1

                    competition = str(item.get("competition") or "unknown")
                    season = str(item.get("season") or "unknown")
                    for key, value in (
                        ("competitions", competition),
                        ("seasons", season),
                        ("competition_seasons", f"{competition} / {season}"),
                    ):
                        coverage[key][value] = coverage[key].get(value, 0) + 1
                    for team_name in (item["home_team"], item["away_team"]):
                        coverage["teams"][team_name] = coverage["teams"].get(team_name, 0) + 1
                    match_dates.append(item["match_date"])

                    if db is not None:
                        try:
                            inserted = persist_match(db, item)
                            db.commit()
                            counts["matches_loaded" if inserted else "duplicates_skipped"] += 1
                        except Exception:
                            db.rollback()
                            raise
    finally:
        if db is not None:
            db.close()
    manifest = {
        "provider": "StatsBomb Open Data",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_repository_url": "https://github.com/statsbomb/open-data",
        "counts": counts,
        "coverage": coverage,
        "date_range": {
            "start": min(match_dates) if match_dates else None,
            "end": max(match_dates) if match_dates else None,
        },
        "database_loaded": load_db,
        "normalized_file": str(normalized),
        "notice": (
            "Use the official StatsBomb Open Data repository and follow its current "
            "licence, attribution and reuse terms. This adapter does not download data "
            "or imply rights to non-public StatsBomb feeds."
        ),
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True, help="StatsBomb Open Data checkout root")
    parser.add_argument("--output", type=Path, default=Path("/app/data/processed/statsbomb"))
    parser.add_argument("--load-db", action="store_true", help="Load normalized matches and player statistics into PostgreSQL")
    args = parser.parse_args()
    print(json.dumps(ingest_directory(args.source, args.output, args.load_db), indent=2))


if __name__ == "__main__":
    main()
