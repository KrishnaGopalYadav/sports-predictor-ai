"""Cricsheet all-match JSON ZIP ingestion; raw archive members are never extracted."""
from __future__ import annotations
import argparse, json, logging, shutil, urllib.request, zipfile
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Any, Iterator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models import Competition, Match, MatchEvent, MatchStatus, Player, Sport, Team, Venue
from app.sports.models import CricketInnings, CricketBattingPerformance, CricketBowlingPerformance, PlayerTeamAffiliation, ExternalIdentity
from app.sports.cricket.aggregates import aggregate_innings

LOG = logging.getLogger("sports_predictor.ingestion.cricsheet")
DEFAULT_URL = "https://cricsheet.org/downloads/all_json.zip"

def read_json_members(archive_path: Path) -> Iterator[tuple[str, dict[str, Any]]]:
    with zipfile.ZipFile(archive_path) as archive:
        for member in archive.infolist():
            if member.is_dir() or not member.filename.lower().endswith(".json"):
                continue
            try:
                payload = json.loads(archive.read(member).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                LOG.warning("Skipping invalid JSON member %s: %s", member.filename, exc)
                continue
            if isinstance(payload, dict):
                yield Path(member.filename).name, payload

def normalize_match(filename: str, payload: dict[str, Any]) -> dict[str, Any]:
    info = payload.get("info") or {}
    teams, dates = info.get("teams") or [], info.get("dates") or []
    if len(teams) != 2 or not dates:
        raise ValueError(f"{filename}: expected two teams and a match date")
    match_date = date.fromisoformat(str(dates[0]))
    match_end_date = date.fromisoformat(str(dates[-1]))
    if match_end_date < match_date:
        raise ValueError(f"{filename}: match end date precedes start date")
    event, outcome = info.get("event") or {}, info.get("outcome") or {}
    deliveries = []
    for innings_no, innings in enumerate(payload.get("innings") or [], start=1):
        for over in innings.get("overs") or []:
            for ball_no, delivery in enumerate(over.get("deliveries") or [], start=1):
                deliveries.append({"innings": innings_no, "over": over.get("over"),
                    "delivery_in_over": ball_no, "batting_team": innings.get("team"), **delivery})
    rosters = info.get("players") or {}
    return {
        "source": "cricsheet", "source_file": filename,
        "external_id": f"cricsheet:{Path(filename).stem}", "sport": "cricket",
        "format": str(info.get("match_type") or "").upper(),
        "gender": str(info.get("gender") or "").lower() or None,
        "team_type": str(info.get("team_type") or "").lower() or None,
        "balls_per_over": int(info["balls_per_over"]) if info.get("balls_per_over") is not None else None,
        "scheduled_overs": int(info["overs"]) if info.get("overs") is not None else None,
        "match_date": match_date.isoformat(),
        "match_end_date": match_end_date.isoformat(),
        "scheduled_at": datetime.combine(match_date, time.min, tzinfo=timezone.utc).isoformat(),
        "competition": event.get("name") or "Unknown competition",
        "season": str(event["season"]) if event.get("season") is not None else None, "venue": info.get("venue"),
        "teams": [str(t) for t in teams], "winner": outcome.get("winner"),
        "result": outcome, "toss": info.get("toss"), "player_rosters": rosters,
        "players": sorted({str(p) for names in rosters.values() for p in (names or [])}),
        "player_registry": (info.get("registry") or {}).get("people") or {},
        "deliveries": deliveries, "delivery_count": len(deliveries), "raw_info": info,
        "raw_innings": payload.get("innings") or [],
    }

def validate_match(item: dict[str, Any]) -> list[str]:
    issues = []
    if len(item.get("teams", [])) != 2: issues.append("team_count_not_two")
    if item.get("winner") and item["winner"] not in item.get("teams", []): issues.append("winner_not_in_teams")
    if item.get("format", "").upper() not in {"T20", "IT20", "ODI", "ODM", "TEST", "MDM"}:
        issues.append("unsupported_match_format")
    if item.get("gender") not in (None, "male", "female"):
        issues.append("unsupported_gender")
    if item.get("team_type") not in (None, "international", "club"):
        issues.append("unsupported_team_type")
    balls_per_over = item.get("balls_per_over")
    if balls_per_over is not None and (
        not isinstance(balls_per_over, int) or balls_per_over <= 0
    ):
        issues.append("invalid_balls_per_over")
    if item.get("scheduled_overs") is not None and (
        not isinstance(item["scheduled_overs"], int) or item["scheduled_overs"] <= 0
    ):
        issues.append("invalid_scheduled_overs")
    return issues

def get_or_create_team(db: Session, name: str) -> Team:
    team = db.scalar(select(Team).where(Team.sport == Sport.cricket, Team.name == name))
    if team is None:
        team = Team(sport=Sport.cricket, name=name); db.add(team); db.flush()
    return team


def get_or_create_player(db: Session, name: str, team_id: int | None = None,
                         registry_id: str | None = None) -> Player:
    """Resolve Cricsheet's stable person ID first, with a legacy name fallback."""
    identity = None
    if registry_id:
        identity = db.scalar(select(ExternalIdentity).where(
            ExternalIdentity.provider == "cricsheet",
            ExternalIdentity.sport == "cricket",
            ExternalIdentity.entity_type == "player",
            ExternalIdentity.external_id == registry_id,
        ))
        if identity:
            player = db.get(Player, identity.internal_id)
            if player is not None:
                return player

    query = select(Player).where(Player.sport == Sport.cricket, Player.name == name)
    if team_id is not None:
        query = query.where((Player.team_id == team_id) | (Player.team_id.is_(None)))
    player = db.scalar(query.limit(1))
    if player is None:
        player = Player(sport=Sport.cricket, name=name, team_id=team_id)
        db.add(player)
        db.flush()
    elif player.team_id is None and team_id is not None:
        player.team_id = team_id

    if registry_id:
        if identity is None:
            db.add(ExternalIdentity(provider="cricsheet", sport="cricket", entity_type="player",
                                    external_id=registry_id, internal_id=player.id))
        else:
            identity.internal_id = player.id
        db.flush()
    return player


def insert_player_team_affiliations(db: Session, rows: list[dict[str, Any]]) -> int:
    """Insert affiliations idempotently using the database's natural unique key.

    Application-side SELECT checks are insufficient here: pending rows are not
    visible when autoflush is disabled, and concurrent ingestion workers can
    race between SELECT and INSERT. The database constraint remains authoritative.
    """
    if not rows:
        return 0

    # Collapse duplicates in the current match before issuing a multi-row INSERT.
    unique_rows: dict[tuple[str, int, int, datetime | None], dict[str, Any]] = {}
    for row in rows:
        key = (row["sport"], row["player_id"], row["team_id"], row["valid_from"])
        unique_rows.setdefault(key, row)
    values = list(unique_rows.values())

    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        statement = pg_insert(PlayerTeamAffiliation).values(values).on_conflict_do_nothing(
            constraint="uq_player_team_period"
        )
    elif dialect == "sqlite":
        statement = sqlite_insert(PlayerTeamAffiliation).values(values).on_conflict_do_nothing(
            index_elements=["sport", "player_id", "team_id", "valid_from"]
        )
    else:
        raise RuntimeError(f"Idempotent affiliation inserts are not implemented for {dialect}")
    result = db.execute(statement)
    return max(result.rowcount or 0, 0)


def persist_match(db: Session, item: dict[str, Any]) -> bool:
    """Create or reconcile one source match without duplicating its structured records."""
    provider_id = Path(item["source_file"]).stem
    identity = db.scalar(select(ExternalIdentity).where(
        ExternalIdentity.provider == "cricsheet", ExternalIdentity.sport == "cricket",
        ExternalIdentity.entity_type == "match", ExternalIdentity.external_id == provider_id))
    existing = db.get(Match, identity.internal_id) if identity is not None else None
    if existing is None:
        existing = db.scalar(select(Match).where(Match.external_id == item["external_id"]))
    is_new = existing is None

    home, away = (get_or_create_team(db, name) for name in item["teams"])
    competition = None
    if existing is not None and existing.competition_id and item.get("season") is None:
        current_competition = db.get(Competition, existing.competition_id)
        if current_competition is not None and current_competition.name == item["competition"]:
            competition = current_competition
    if competition is None:
        competition = db.scalar(select(Competition).where(
            Competition.sport == Sport.cricket, Competition.name == item["competition"],
            Competition.season == item.get("season")))
    if competition is None:
        competition = Competition(sport=Sport.cricket, name=item["competition"], season=item.get("season"))
        db.add(competition)
        db.flush()

    venue_id = existing.venue_id if existing is not None else None
    if item.get("venue"):
        venue = db.scalar(select(Venue).where(Venue.sport == Sport.cricket, Venue.name == item["venue"]))
        if venue is None:
            venue = Venue(sport=Sport.cricket, name=item["venue"])
            db.add(venue)
            db.flush()
        venue_id = venue.id

    raw_payload = json.dumps(
        {key: value for key, value in item.items() if key not in {"deliveries", "player_rosters"}},
        default=str,
    )
    result = str(item.get("winner") or json.dumps(item.get("result") or {}))
    if existing is None:
        match = Match(
            sport=Sport.cricket, external_id=item["external_id"],
            competition_id=competition.id, venue_id=venue_id,
            home_team_id=home.id, away_team_id=away.id,
            scheduled_at=datetime.fromisoformat(item["scheduled_at"]),
            match_end_date=date.fromisoformat(item["match_end_date"]) if item.get("match_end_date") else None,
            status=MatchStatus.completed, match_format=item.get("format"),
            gender=item.get("gender"), team_type=item.get("team_type"),
            balls_per_over=item.get("balls_per_over"), scheduled_overs=item.get("scheduled_overs"),
            result=result, raw_payload=raw_payload,
        )
        db.add(match)
        db.flush()
    else:
        match = existing
        match.competition_id = competition.id
        match.venue_id = venue_id
        match.home_team_id = home.id
        match.away_team_id = away.id
        match.scheduled_at = datetime.fromisoformat(item["scheduled_at"])
        if item.get("match_end_date"):
            match.match_end_date = date.fromisoformat(item["match_end_date"])
        match.status = MatchStatus.completed
        for field in ("format", "gender", "team_type", "balls_per_over", "scheduled_overs"):
            value = item.get(field)
            if value is not None:
                setattr(match, "match_format" if field == "format" else field, value)
        match.result = result
        match.raw_payload = raw_payload
        db.flush()

    if identity is None:
        db.add(ExternalIdentity(provider="cricsheet", sport="cricket", entity_type="match",
                                external_id=provider_id, internal_id=match.id))
        db.flush()
    elif identity.internal_id != match.id:
        identity.internal_id = match.id
        db.flush()

    team_ids = {name: get_or_create_team(db, name).id for name in item["teams"]}
    player_ids = {}
    registry = item.get("player_registry") or {}
    for team_name, names in (item.get("player_rosters") or {}).items():
        team_id = team_ids.get(team_name)
        for name in names or []:
            player = get_or_create_player(db, str(name), team_id, registry.get(str(name)))
            player_ids[str(name)] = player.id
    for name in item.get("players", []):
        if name not in player_ids:
            player = get_or_create_player(db, name, None, registry.get(name))
            player_ids[name] = player.id

    match_time = datetime.fromisoformat(item["scheduled_at"])
    affiliation_rows = []
    for team_name, names in (item.get("player_rosters") or {}).items():
        team_id = team_ids.get(team_name)
        if team_id is None:
            continue
        for player_name in names or []:
            player_id = player_ids.get(player_name)
            if player_id is not None:
                affiliation_rows.append({
                    "sport": "cricket", "player_id": player_id, "team_id": team_id,
                    "valid_from": match_time, "source_provider": "cricsheet",
                    "source_match_id": provider_id,
                })
    insert_player_team_affiliations(db, affiliation_rows)

    existing_innings = {
        row.innings_number: row
        for row in db.query(CricketInnings).filter(CricketInnings.match_id == match.id).all()
    }
    for innings_data in aggregate_innings({"raw_innings": item.get("raw_innings", [])}):
        batting_team_id = team_ids.get(innings_data["batting_team"])
        if batting_team_id is None:
            continue
        innings_row = existing_innings.get(innings_data["innings_number"])
        if innings_row is None:
            innings_row = CricketInnings(
                match_id=match.id, innings_number=innings_data["innings_number"],
                is_super_over=innings_data.get("is_super_over", False),
                batting_team_id=batting_team_id, runs=innings_data["runs"],
                wickets=innings_data["wickets"], legal_balls=innings_data["legal_balls"],
                extras=innings_data["extras"],
            )
            db.add(innings_row)
            db.flush()
            existing_innings[innings_row.innings_number] = innings_row
        else:
            innings_row.is_super_over = innings_data.get("is_super_over", False)
            innings_row.batting_team_id = batting_team_id
            innings_row.runs = innings_data["runs"]
            innings_row.wickets = innings_data["wickets"]
            innings_row.legal_balls = innings_data["legal_balls"]
            innings_row.extras = innings_data["extras"]

        batting_rows = {
            row.player_id: row
            for row in db.query(CricketBattingPerformance).filter(
                CricketBattingPerformance.innings_id == innings_row.id).all()
        }
        for player_name, stats in innings_data["batting"].items():
            player_id = player_ids.get(player_name)
            if player_id is None:
                continue
            performance = batting_rows.get(player_id)
            if performance is None:
                performance = CricketBattingPerformance(innings_id=innings_row.id, player_id=player_id, **stats)
                db.add(performance)
            else:
                for field, value in stats.items():
                    setattr(performance, field, value)

        bowling_rows = {
            row.player_id: row
            for row in db.query(CricketBowlingPerformance).filter(
                CricketBowlingPerformance.innings_id == innings_row.id).all()
        }
        for player_name, stats in innings_data["bowling"].items():
            player_id = player_ids.get(player_name)
            if player_id is None:
                continue
            performance = bowling_rows.get(player_id)
            if performance is None:
                performance = CricketBowlingPerformance(innings_id=innings_row.id, player_id=player_id, **stats)
                db.add(performance)
            else:
                for field, value in stats.items():
                    setattr(performance, field, value)

    existing_events = {
        row.sequence_no: row
        for row in db.query(MatchEvent).filter(
            MatchEvent.match_id == match.id, MatchEvent.event_type == "delivery").all()
        if row.sequence_no is not None
    }
    for sequence, delivery in enumerate(item.get("deliveries", []), start=1):
        payload = json.dumps(delivery, separators=(",", ":"), default=str)
        event = existing_events.get(sequence)
        if event is None:
            db.add(MatchEvent(match_id=match.id, external_id=f"cricsheet:{provider_id}:{sequence}",
                              sequence_no=sequence, event_type="delivery", payload=payload))
        else:
            event.payload = payload
            event.external_id = event.external_id or f"cricsheet:{provider_id}:{sequence}"
    return is_new


def ingest_archive(archive: Path, output: Path, load_db: bool = False) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=True)
    normalized = output / "matches.jsonl"
    counts = {"files_seen":0,"matches_normalized":0,"matches_loaded":0,
              "matches_reconciled":0,"invalid_matches":0,"deliveries":0,"matches_without_deliveries":0}
    issues: dict[str,int] = {}
    coverage = {key: {} for key in ("match_format", "gender", "team_type", "competition", "season")}
    db = SessionLocal() if load_db else None
    try:
        with normalized.open("w", encoding="utf-8") as target:
            for filename, payload in read_json_members(archive):
                counts["files_seen"] += 1
                try: item = normalize_match(filename, payload)
                except (ValueError, TypeError, KeyError) as exc:
                    counts["invalid_matches"] += 1; LOG.warning("Skipping %s: %s", filename, exc); continue
                found = validate_match(item)
                for issue in found: issues[issue] = issues.get(issue,0) + 1
                if found: counts["invalid_matches"] += 1; continue
                target.write(json.dumps(item, separators=(",",":"), default=str) + "\n")
                counts["matches_normalized"] += 1; counts["deliveries"] += item["delivery_count"]
                if item["delivery_count"] == 0:
                    counts["matches_without_deliveries"] += 1
                for key in coverage:
                    source_key = "format" if key == "match_format" else key
                    value = str(item.get(source_key) or "unknown")
                    coverage[key][value] = coverage[key].get(value, 0) + 1
                if db is not None:
                    try:
                        inserted = persist_match(db, item); db.commit()
                        counts["matches_loaded" if inserted else "matches_reconciled"] += 1
                    except Exception:
                        db.rollback(); LOG.exception("Database load failed for %s", filename); raise
    finally:
        if db is not None: db.close()
    manifest = {"provider":"Cricsheet","archive":archive.name,
        "generated_at":datetime.now(timezone.utc).isoformat(),"counts":counts,
        "coverage":coverage,"validation_issues":issues,"normalized_file":str(normalized),"database_loaded":load_db,
        "notes":["All-match JSON adapter; includes the formats and competitions present in the published all-match archive.",
        "Gender, team type, match format, balls per over and scheduled overs are normalized when provided.",
        "Deliveries are stored as MatchEvent JSON payloads; structured innings, batting, bowling, player registry identities and observed player-team affiliations are persisted when --load-db is enabled."]}
    (output / "manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    return manifest

def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest Cricsheet all-match JSON ZIP")
    parser.add_argument("--source",type=Path,help="Downloaded Cricsheet ZIP")
    parser.add_argument("--download",action="store_true",help="Download the Cricsheet all-match archive")
    parser.add_argument("--url",default=DEFAULT_URL)
    parser.add_argument("--output",type=Path,default=Path("/app/data/processed/cricsheet"))
    parser.add_argument("--load-db",action="store_true",help="Load normalized records into PostgreSQL")
    args = parser.parse_args()
    if bool(args.source) == bool(args.download): parser.error("provide exactly one of --source or --download")
    if args.download:
        raw = Path("/app/data/raw/cricsheet"); raw.mkdir(parents=True,exist_ok=True)
        archive = raw / "all_json.zip"
        request = urllib.request.Request(args.url,headers={"User-Agent":"SportsPredictorAI/0.3 historical-research-ingestion"})
        with urllib.request.urlopen(request,timeout=300) as response, archive.open("wb") as target:
            shutil.copyfileobj(response,target)
    else:
        archive = args.source.resolve()
        if not archive.is_file(): parser.error(f"archive not found: {archive}")
    print(json.dumps(ingest_archive(archive,args.output,args.load_db),indent=2))

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
