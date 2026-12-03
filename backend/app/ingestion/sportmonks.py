"""Sportmonks API adapters for fixtures with bounded pagination and safe retries.

This module only normalizes provider responses. It never writes secrets to logs
or database payloads and does not activate a subscription by itself.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.parse import urlparse


class ProviderError(RuntimeError):
    pass


class SportmonksClient:
    def __init__(
        self,
        token: str,
        *,
        timeout: int = 20,
        max_retries: int = 4,
        max_pages: int = 1000,
        sleep: Callable[[float], None] = time.sleep,
        opener: Callable[..., Any] = urllib.request.urlopen,
    ) -> None:
        if not token.strip():
            raise ValueError("Sportmonks API token is required")
        self.token = token.strip()
        self.timeout = timeout
        self.max_retries = max(0, max_retries)
        self.max_pages = max(1, max_pages)
        self.sleep = sleep
        self.opener = opener

    def _with_token(self, url: str) -> str:
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname not in {
            "api.sportmonks.com", "cricket.sportmonks.com"
        }:
            raise ProviderError("Refusing to send provider credentials to an untrusted host")
        query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        if not any(key == "api_token" for key, _ in query):
            query.append(("api_token", self.token))
        return parsed._replace(query=urllib.parse.urlencode(query)).geturl()

    def get_json(self, url: str) -> dict[str, Any]:
        safe_url = self._with_token(url)
        for attempt in range(self.max_retries + 1):
            request = urllib.request.Request(
                safe_url,
                headers={"Accept": "application/json", "User-Agent": "SportsPredictorAI/0.3"},
            )
            try:
                with self.opener(request, timeout=self.timeout) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ProviderError("Provider response must be a JSON object")
                if payload.get("message") and not payload.get("data"):
                    raise ProviderError("Sportmonks returned an API error response")
                return payload
            except urllib.error.HTTPError as exc:
                if exc.code not in {429, 500, 502, 503, 504} or attempt >= self.max_retries:
                    raise ProviderError(f"Sportmonks request failed with HTTP {exc.code}") from None
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                delay = min(60.0, float(retry_after)) if retry_after and retry_after.isdigit() else min(30.0, 2.0 ** attempt)
                self.sleep(delay)
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                if attempt >= self.max_retries:
                    raise ProviderError(f"Sportmonks request failed: {type(exc).__name__}") from None
                self.sleep(min(30.0, 2.0 ** attempt))
        raise ProviderError("Sportmonks request exhausted retries")

    def fetch_all(self, url: str, params: dict[str, str] | None = None) -> list[dict[str, Any]]:
        query = dict(params or {})
        query.setdefault("per_page", "50")
        query.setdefault("page", "1")
        separator = "&" if "?" in url else "?"
        next_url = url + separator + urllib.parse.urlencode(query)
        results: list[dict[str, Any]] = []
        visited: set[str] = set()
        for _ in range(self.max_pages):
            safe_url = self._with_token(next_url)
            if safe_url in visited:
                raise ProviderError("Provider pagination loop detected")
            visited.add(safe_url)
            payload = self.get_json(safe_url)
            data = payload.get("data", [])
            if isinstance(data, dict):
                data = [data]
            if not isinstance(data, list):
                raise ProviderError("Sportmonks data field must be an array or object")
            results.extend(item for item in data if isinstance(item, dict))
            pagination = payload.get("pagination") or (payload.get("meta") or {}).get("pagination") or {}
            has_more = pagination.get("has_more")
            if has_more is None and pagination.get("total_pages") is not None:
                current_page = int(pagination.get("current_page") or query.get("page", "1"))
                has_more = current_page < int(pagination.get("total_pages") or 0)
            if not has_more:
                return results
            next_page = pagination.get("next_page")
            if next_page:
                candidate = urllib.parse.urljoin(safe_url, str(next_page))
                parsed = urlparse(candidate)
                if parsed.hostname != urlparse(safe_url).hostname or parsed.scheme != "https":
                    raise ProviderError("Provider pagination attempted to leave the trusted host")
                next_url = candidate
            else:
                current = int(pagination.get("current_page") or query.get("page", "1"))
                next_url = url + "?" + urllib.parse.urlencode({**query, "page": str(current + 1)})
        raise ProviderError(f"Provider pagination exceeded max_pages={self.max_pages}")


def _object(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        nested = value.get("data")
        return nested if isinstance(nested, dict) else value
    return {}


def _iso_utc(value: Any) -> str:
    if not value:
        raise ValueError("provider fixture is missing starting_at")
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


def _cricket_status(fixture: dict[str, Any]) -> str:
    status = str(fixture.get("status") or "").strip().lower()
    if status in {"finished", "aban.", "abandoned", "no result", "no-result"}:
        return "completed"
    if status in {"cancelled", "canceled", "cancl."}:
        return "cancelled"
    if fixture.get("live") is True or fixture.get("live") == 1:
        return "live"
    return "scheduled"


def normalize_cricket_fixture(fixture: dict[str, Any]) -> dict[str, Any]:
    local = _object(fixture.get("localteam"))
    visitor = _object(fixture.get("visitorteam"))
    home = local.get("name") or fixture.get("localteam_name")
    away = visitor.get("name") or fixture.get("visitorteam_name")
    if not home or not away:
        raise ValueError("Cricket fixture requires localteam and visitorteam includes")
    league = _object(fixture.get("league"))
    season = _object(fixture.get("season"))
    status = _cricket_status(fixture)
    winner_id = fixture.get("winner_team_id")
    result = None
    if status == "completed":
        if winner_id is not None and str(winner_id) == str(fixture.get("localteam_id")):
            result = "home"
        elif winner_id is not None and str(winner_id) == str(fixture.get("visitorteam_id")):
            result = "away"
        else:
            result = str(fixture.get("note") or fixture.get("draw_noresult") or "no_result")
    return {
        "provider": "sportmonks_cricket",
        "sport": "cricket",
        "external_id": str(fixture["id"]),
        "scheduled_at": _iso_utc(fixture.get("starting_at")),
        "home_team": str(home),
        "away_team": str(away),
        "competition": league.get("name") or f"Sportmonks league {fixture.get('league_id')}",
        "season": str(season.get("name") or fixture.get("season_id") or ""),
        "status": status,
        "result": result,
        "format": str(fixture.get("type") or ""),
        "source_status": fixture.get("status"),
    }


def _football_participants(fixture: dict[str, Any]) -> tuple[str | None, str | None]:
    participants = fixture.get("participants")
    if isinstance(participants, dict):
        participants = participants.get("data")
    home = away = None
    for participant in participants or []:
        meta = participant.get("meta") or {}
        location = str(meta.get("location") or "").lower()
        name = participant.get("name")
        if location == "home":
            home = name
        elif location == "away":
            away = name
    return home, away


def _football_status(fixture: dict[str, Any]) -> str:
    state = _object(fixture.get("state"))
    code = str(state.get("short_name") or state.get("developer_name") or state.get("name") or "").upper()
    if code in {"FT", "AET", "FT_PEN", "FINISHED", "FULL TIME", "AFTER EXTRA TIME"}:
        return "completed"
    if code in {"CANC", "CANCELLED", "CANCELED", "ABD", "ABANDONED"}:
        return "cancelled"
    if code in {"1H", "HT", "2H", "ET", "P", "LIVE", "INPLAY", "IN PLAY"}:
        return "live"
    return "scheduled"


def normalize_football_fixture(fixture: dict[str, Any]) -> dict[str, Any]:
    home, away = _football_participants(fixture)
    if not home or not away:
        raise ValueError("Football fixture requires participants include with home/away metadata")
    league, season = _object(fixture.get("league")), _object(fixture.get("season"))
    status = _football_status(fixture)
    return {
        "provider": "sportmonks_football",
        "sport": "football",
        "external_id": str(fixture["id"]),
        "scheduled_at": _iso_utc(fixture.get("starting_at")),
        "home_team": str(home),
        "away_team": str(away),
        "competition": league.get("name") or f"Sportmonks league {fixture.get('league_id')}",
        "season": str(season.get("name") or fixture.get("season_id") or ""),
        "status": status,
        "result": fixture.get("result_info") if status == "completed" else None,
        "source_status": (_object(fixture.get("state")).get("short_name")
                          or _object(fixture.get("state")).get("name")),
    }


def fetch_cricket_fixtures(client: SportmonksClient, start_date: str, end_date: str) -> list[dict[str, Any]]:
    url = "https://cricket.sportmonks.com/api/v2.0/fixtures"
    params = {
        "include": "localteam,visitorteam,league,season",
        "filter[starts_between]": f"{start_date},{end_date}",
        "sort": "starting_at",
    }
    return [normalize_cricket_fixture(item) for item in client.fetch_all(url, params)]


def fetch_football_fixtures(client: SportmonksClient, start_date: str, end_date: str,
                           league_ids: list[int] | None = None) -> list[dict[str, Any]]:
    url = f"https://api.sportmonks.com/v3/football/fixtures/between/{start_date}/{end_date}"
    params = {"include": "participants;league;season;state", "order": "asc"}
    if league_ids:
        params["filters"] = "fixtureLeagues:" + ",".join(str(value) for value in league_ids)
    return [normalize_football_fixture(item) for item in client.fetch_all(url, params)]
