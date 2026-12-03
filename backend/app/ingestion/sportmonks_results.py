"""Sportmonks completed match scorecard normalization and detail fetchers."""
import urllib.parse
from typing import Any

from app.ingestion.sportmonks import (
    ProviderError, SportmonksClient, _items, _object, _overs_to_balls, _number,
)


def _innings_number(item: dict[str, Any]) -> int:
    raw = str(item.get("inning") or item.get("scoreboard") or "1")
    digits = "".join(character for character in raw if character.isdigit())
    return int(digits or 1)


def _player_name(item: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = item.get(key)
        if isinstance(value, dict):
            value = value.get("fullname") or value.get("name") or value.get("display_name")
        if value:
            return str(value).strip()
    return None


def _as_int(value: Any) -> int:
    number = _number(value)
    return int(number) if number is not None else 0


def normalize_cricket_result(fixture: dict[str, Any]) -> dict[str, Any]:
    fixture_id = fixture.get("id")
    if fixture_id is None:
        raise ValueError("completed cricket fixture requires id")
    home = _object(fixture.get("localteam")).get("name") or fixture.get("localteam_name")
    away = _object(fixture.get("visitorteam")).get("name") or fixture.get("visitorteam_name")
    if not home or not away:
        raise ValueError("completed cricket fixture requires localteam and visitorteam includes")
    local_id, visitor_id = fixture.get("localteam_id"), fixture.get("visitorteam_id")
    run_rows = _items(fixture.get("runs")) or _items(fixture.get("scoreboards"))
    batting_rows, bowling_rows = _items(fixture.get("batting")), _items(fixture.get("bowling"))
    grouped: dict[int, dict[str, Any]] = {}
    for row in run_rows:
        number = _innings_number(row)
        team_id = row.get("team_id")
        batting_team = home if str(team_id) == str(local_id) else away if str(team_id) == str(visitor_id) else None
        grouped[number] = {
            "innings_number": number, "batting_team": batting_team,
            "runs": _as_int(row.get("score", row.get("total"))),
            "wickets": _as_int(row.get("wickets")),
            "legal_balls": _overs_to_balls(row.get("overs")) or 0,
            "extras": _as_int(row.get("extras", row.get("extra_runs"))),
            "batting": [], "bowling": [], "_team_id": team_id,
        }
    for row in batting_rows:
        number = _innings_number(row)
        innings = grouped.setdefault(number, {
            "innings_number": number, "batting_team": None, "runs": 0, "wickets": 0,
            "legal_balls": 0, "extras": 0, "batting": [], "bowling": [], "_team_id": row.get("team_id"),
        })
        player = _object(row.get("batsman")) or _object(row.get("player"))
        name = _player_name(row, ("player_name", "fullname", "name")) or _player_name(
            player, ("fullname", "name", "display_name"))
        if not name:
            continue
        innings["batting"].append({
            "player_name": name, "runs": _as_int(row.get("score", row.get("runs"))),
            "balls_faced": _as_int(row.get("ball", row.get("balls"))),
            "fours": _as_int(row.get("four_x", row.get("fours"))),
            "sixes": _as_int(row.get("six_x", row.get("sixes"))),
            "dismissal": row.get("how_out") or row.get("dismissal"),
        })
    for row in bowling_rows:
        number = _innings_number(row)
        innings = grouped.setdefault(number, {
            "innings_number": number, "batting_team": None, "runs": 0, "wickets": 0,
            "legal_balls": 0, "extras": 0, "batting": [], "bowling": [], "_team_id": None,
        })
        player = _object(row.get("bowler")) or _object(row.get("player"))
        name = _player_name(row, ("player_name", "fullname", "name")) or _player_name(
            player, ("fullname", "name", "display_name"))
        if not name:
            continue
        innings["bowling"].append({
            "player_name": name, "legal_balls": _overs_to_balls(row.get("overs")) or _as_int(row.get("balls")),
            "runs_conceded": _as_int(row.get("runs", row.get("runs_conceded"))),
            "wickets": _as_int(row.get("wickets")),
        })
    innings_list = []
    for number, innings in sorted(grouped.items()):
        team_id = innings.pop("_team_id", None)
        if innings["batting_team"] is None:
            innings["batting_team"] = home if str(team_id) == str(local_id) else away if str(team_id) == str(visitor_id) else None
        if innings["batting_team"] == home:
            innings["bowling_team"] = away
        elif innings["batting_team"] == away:
            innings["bowling_team"] = home
        if innings.get("batting_team"):
            innings_list.append(innings)
    if not innings_list:
        raise ValueError("completed cricket fixture has no usable innings scorecard")
    winner = fixture.get("winner_team_id")
    result = "home" if winner is not None and str(winner) == str(local_id) else (
        "away" if winner is not None and str(winner) == str(visitor_id) else (
            "draw" if str(fixture.get("status", "")).strip().lower() == "draw" else "no_result"))
    return {"provider": "sportmonks_cricket", "result": result, "innings": innings_list,
            "source_fixture_id": str(fixture_id), "note": fixture.get("note")}


def _detail_type(detail: dict[str, Any]) -> str:
    value = _object(detail.get("type"))
    raw = value.get("developer_name") or value.get("name") or value.get("code") or detail.get("type_name")
    return str(raw or "").upper().replace("-", "_").replace(" ", "_")


def _detail_number(detail: dict[str, Any]) -> float | None:
    value = detail.get("value")
    if isinstance(value, dict):
        value = value.get("value", value.get("total", value.get("goals")))
    return _number(value)


def normalize_football_result(fixture: dict[str, Any]) -> dict[str, Any]:
    fixture_id = fixture.get("id")
    if fixture_id is None:
        raise ValueError("completed football fixture requires id")
    participants = _items(fixture.get("participants"))
    names = {
        str((item.get("meta") or {}).get("location", "")).lower(): str(item.get("name"))
        for item in participants if item.get("name")
    }
    team_names_by_id = {str(item.get("id")): str(item.get("name"))
        for item in participants if item.get("id") is not None and item.get("name")}
    if not names.get("home") or not names.get("away"):
        raise ValueError("completed football fixture requires home and away participants")
    scores: dict[str, int] = {}
    for item in _items(fixture.get("scores")):
        if str(item.get("description", "")).upper() != "CURRENT":
            continue
        score = item.get("score")
        if isinstance(score, dict):
            side, goals = str(score.get("participant", "")).lower(), _number(score.get("goals"))
            if side in {"home", "away"} and goals is not None:
                scores[side] = int(goals)
    if "home" not in scores or "away" not in scores:
        raise ValueError("completed football fixture has no CURRENT home/away score")
    players = []
    aliases = {
        "MINUTES_PLAYED": "minutes_played", "GOALS": "goals", "ASSISTS": "assists",
        "SHOTS_TOTAL": "shots", "SHOTS": "shots", "SHOTS_ON_TARGET": "shots_on_target",
        "ACCURATE_PASSES": "passes_completed", "TACKLES": "tackles", "SAVES": "saves",
    }
    for lineup in _items(fixture.get("lineups")):
        player = _object(lineup.get("player"))
        player_name = _player_name(player, ("display_name", "common_name", "fullname", "name"))
        team_name = team_names_by_id.get(str(lineup.get("team_id", "")))
        if not player_name or not team_name:
            continue
        stats: dict[str, Any] = {"player_name": player_name, "team_name": team_name}
        for detail in _items(lineup.get("details")):
            field, value = aliases.get(_detail_type(detail)), _detail_number(detail)
            if field and value is not None:
                stats[field] = value
        if len(stats) > 2:
            players.append(stats)
    return {
        "provider": "sportmonks_football",
        "result": "home" if scores["home"] > scores["away"] else "away" if scores["away"] > scores["home"] else "draw",
        "match_stats": {"home_goals": scores["home"], "away_goals": scores["away"]},
        "players": players, "source_fixture_id": str(fixture_id),
    }


def fetch_cricket_result(client: SportmonksClient, fixture_id: str) -> dict[str, Any]:
    url = "https://cricket.sportmonks.com/api/v2.0/fixtures/" + urllib.parse.quote(str(fixture_id), safe="")
    params = {"include": "localteam,visitorteam,runs,scoreboards,batting.batsman,bowling.bowler"}
    payload = client.get_json(url + "?" + urllib.parse.urlencode(params))
    fixture = payload.get("data")
    if not isinstance(fixture, dict):
        raise ProviderError("Sportmonks cricket fixture detail response is missing data")
    return normalize_cricket_result(fixture)


def fetch_football_result(client: SportmonksClient, fixture_id: str) -> dict[str, Any]:
    url = "https://api.sportmonks.com/v3/football/fixtures/" + urllib.parse.quote(str(fixture_id), safe="")
    params = {"include": "participants;scores;lineups.player;lineups.details.type"}
    payload = client.get_json(url + "?" + urllib.parse.urlencode(params))
    fixture = payload.get("data")
    if not isinstance(fixture, dict):
        raise ProviderError("Sportmonks football fixture detail response is missing data")
    return normalize_football_result(fixture)
