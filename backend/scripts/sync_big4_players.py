"""Standalone $0/mo CLI script to populate `backend/.players_catalog.db` with Big-4 athletes.

Uses verified free, unauthenticated public endpoints (no scraping, no API keys required):
- MLB: Official MLB Stats API (`https://statsapi.mlb.com/api/v1/sports/1/players?season=YYYY`)
- NHL: Official NHL Stats REST API (`https://api.nhle.com/stats/rest/en/skater|goalie/bios`)
       + NHL search index (`https://search.d3.nhle.com/api/v1/search/player`)
- NFL: `nflverse/nflverse-data` CC-BY-4.0 GitHub Release (`players.csv`)
       + Sleeper NFL (`https://api.sleeper.app/v1/players/nfl`) fallback
- NBA: Sleeper NBA (`https://api.sleeper.app/v1/players/nba`)
       + optional `nba_api` offline static players if installed

Usage:
    cd h:\\Projects\\CardScrape\\backend
    uv run python scripts/sync_big4_players.py
    uv run python scripts/sync_big4_players.py --sports mlb,nhl --mlb-seasons 2023,2024,2025,2026
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.models.schemas import Sport
from app.services.player_catalog import DEFAULT_PLAYER_CATALOG_DB, PlayerCatalog

USER_AGENT = "CardScrape-CatalogSync/1.0 (personal local collector tool)"

MLB_PLAYERS_URL = "https://statsapi.mlb.com/api/v1/sports/{sport_id}/players?season={season}"
NHL_BIOS_URL = "https://api.nhle.com/stats/rest/en/{role}/bios"
NHL_SEARCH_URL = "https://search.d3.nhle.com/api/v1/search/player"
NFLVERSE_PLAYERS_CSV_URL = "https://github.com/nflverse/nflverse-data/releases/download/players/players.csv"
SLEEPER_NFL_URL = "https://api.sleeper.app/v1/players/nfl"
SLEEPER_NBA_URL = "https://api.sleeper.app/v1/players/nba"


def _parse_year_prefix(value: Any) -> int | None:
    if not value:
        return None
    text = str(value).strip()
    if len(text) >= 4 and text[:4].isdigit():
        yr = int(text[:4])
        if 1870 <= yr <= 2035:
            return yr
    return None


def fetch_mlb_players(
    client: httpx.Client,
    seasons: list[int],
    include_aaa: bool = False,
) -> list[dict[str, Any]]:
    """Fetch MLB (and optionally Triple-A Bowman prospect) rosters from official MLB Stats API."""
    records: list[dict[str, Any]] = []
    sport_ids = [1, 11] if include_aaa else [1]
    for sport_id in sport_ids:
        for season in seasons:
            url = MLB_PLAYERS_URL.format(sport_id=sport_id, season=season)
            resp = client.get(url)
            resp.raise_for_status()
            people = resp.json().get("people") or []
            for person in people:
                full_name = str(person.get("fullName") or "").strip()
                if not full_name:
                    continue
                debut_yr = _parse_year_prefix(person.get("mlbDebutDate"))
                draft_yr = _parse_year_prefix(person.get("draftYear"))
                team_obj = person.get("currentTeam") or {}
                team_name = str(team_obj.get("name") or "").strip()
                records.append(
                    {
                        "full_name": full_name,
                        "sport": Sport.BASEBALL.value,
                        "team": team_name,
                        "jersey_number": str(person.get("primaryNumber") or "").strip(),
                        "rookie_year": debut_yr,
                        "draft_year": draft_yr,
                        "active_from": debut_yr or draft_yr or season,
                        "active_to": season,
                        "is_hof": False,
                        "source": "mlb_statsapi",
                        "source_id": str(person.get("id") or ""),
                    }
                )
    return records


def fetch_nhl_players(client: httpx.Client, max_bios_per_role: int = 2000) -> list[dict[str, Any]]:
    """Fetch NHL skaters & goalies from official NHL Stats REST API + bulk search endpoint."""
    records: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for role, name_key in (("skater", "skaterFullName"), ("goalie", "goalieFullName")):
        start = 0
        page_size = 100
        while start < max_bios_per_role:
            resp = client.get(
                NHL_BIOS_URL.format(role=role),
                params={"limit": page_size, "start": start},
            )
            resp.raise_for_status()
            batch = resp.json().get("data") or []
            if not batch:
                break
            for item in batch:
                full_name = str(item.get(name_key) or "").strip()
                pid = str(item.get("playerId") or "")
                if not full_name:
                    continue
                if pid:
                    seen_ids.add(pid)
                rookie_yr = _parse_year_prefix(item.get("firstSeasonForGameType"))
                draft_yr = _parse_year_prefix(item.get("draftYear"))
                records.append(
                    {
                        "full_name": full_name,
                        "sport": Sport.HOCKEY.value,
                        "team": str(item.get("currentTeamName") or "").strip(),
                        "jersey_number": str(item.get("sweaterNumber") or "").strip(),
                        "rookie_year": rookie_yr,
                        "draft_year": draft_yr,
                        "active_from": rookie_yr or draft_yr,
                        "active_to": None,
                        "is_hof": str(item.get("isInHallOfFameYn") or "").upper() == "Y",
                        "source": "nhl_stats_rest",
                        "source_id": pid,
                    }
                )
            if len(batch) < page_size:
                break
            start += page_size

    # Supplement with fast NHL master search index for additional historical/recent coverage
    try:
        resp = client.get(
            NHL_SEARCH_URL,
            params={"culture": "en-us", "limit": 5000, "q": "*"},
        )
        if resp.status_code == 200:
            for item in resp.json() or []:
                pid = str(item.get("playerId") or "")
                full_name = str(item.get("name") or "").strip()
                if not full_name or (pid and pid in seen_ids):
                    continue
                last_season = _parse_year_prefix(item.get("lastSeasonId"))
                records.append(
                    {
                        "full_name": full_name,
                        "sport": Sport.HOCKEY.value,
                        "team": str(item.get("teamAbbrev") or item.get("lastTeamAbbrev") or "").strip(),
                        "jersey_number": str(item.get("sweaterNumber") or "").strip(),
                        "rookie_year": None,
                        "draft_year": None,
                        "active_from": None,
                        "active_to": last_season,
                        "is_hof": False,
                        "source": "nhl_search",
                        "source_id": pid,
                    }
                )
    except httpx.HTTPError:
        pass

    return records


def fetch_nfl_players(client: httpx.Client) -> list[dict[str, Any]]:
    """Fetch NFL players from nflverse-data CC-BY-4.0 players.csv (with Sleeper NFL fallback)."""
    records: list[dict[str, Any]] = []
    try:
        resp = client.get(NFLVERSE_PLAYERS_CSV_URL, follow_redirects=True)
        resp.raise_for_status()
        reader = csv.DictReader(io.StringIO(resp.text))
        for row in reader:
            full_name = str(row.get("display_name") or "").strip()
            if not full_name:
                continue
            rookie_yr = _parse_year_prefix(row.get("rookie_season"))
            draft_yr = _parse_year_prefix(row.get("draft_year"))
            last_yr = _parse_year_prefix(row.get("last_season"))
            records.append(
                {
                    "full_name": full_name,
                    "sport": Sport.FOOTBALL.value,
                    "team": str(row.get("latest_team") or "").strip(),
                    "jersey_number": str(row.get("jersey_number") or "").strip(),
                    "rookie_year": rookie_yr,
                    "draft_year": draft_yr,
                    "active_from": rookie_yr or draft_yr,
                    "active_to": last_yr,
                    "is_hof": False,
                    "source": "nflverse",
                    "source_id": str(row.get("gsis_id") or row.get("pfr_id") or full_name),
                }
            )
        if records:
            return records
    except httpx.HTTPError:
        pass

    # Fallback: Sleeper public NFL player feed
    return _fetch_sleeper_players(client, SLEEPER_NFL_URL, Sport.FOOTBALL, "sleeper_nfl")


def fetch_nba_players(client: httpx.Client) -> list[dict[str, Any]]:
    """Fetch NBA players from Sleeper NBA API + optional `nba_api` offline static list."""
    records = _fetch_sleeper_players(client, SLEEPER_NBA_URL, Sport.BASKETBALL, "sleeper_nba")

    # Optional enrichment if `nba_api` is installed in the local Python environment
    try:
        from nba_api.stats.static import players as nba_static_players  # type: ignore[import-not-found]

        for p in nba_static_players.get_players():
            full_name = str(p.get("full_name") or "").strip()
            if not full_name:
                continue
            records.append(
                {
                    "full_name": full_name,
                    "sport": Sport.BASKETBALL.value,
                    "team": "",
                    "jersey_number": "",
                    "rookie_year": None,
                    "draft_year": None,
                    "active_from": None,
                    "active_to": datetime.now(timezone.utc).year if p.get("is_active") else None,
                    "is_hof": False,
                    "source": "nba_api_static",
                    "source_id": str(p.get("id") or ""),
                }
            )
    except Exception:
        pass

    return records


def _fetch_sleeper_players(
    client: httpx.Client,
    url: str,
    sport: Sport,
    source_name: str,
) -> list[dict[str, Any]]:
    resp = client.get(url)
    resp.raise_for_status()
    payload = resp.json()
    if not isinstance(payload, dict):
        return []
    current_year = datetime.now(timezone.utc).year
    records: list[dict[str, Any]] = []
    for pid, item in payload.items():
        if not isinstance(item, dict):
            continue
        full_name = str(item.get("full_name") or "").strip()
        if not full_name:
            first = str(item.get("first_name") or "").strip()
            last = str(item.get("last_name") or "").strip()
            full_name = f"{first} {last}".strip()
        if not full_name:
            continue

        years_exp = item.get("years_exp")
        rookie_yr: int | None = None
        if isinstance(years_exp, int) and 0 <= years_exp <= 25:
            rookie_yr = current_year - years_exp

        records.append(
            {
                "full_name": full_name,
                "sport": sport.value,
                "team": str(item.get("team") or "").strip(),
                "jersey_number": str(item.get("number") or "").strip(),
                "rookie_year": rookie_yr,
                "draft_year": None,
                "active_from": rookie_yr,
                "active_to": current_year if item.get("active") else None,
                "is_hof": False,
                "source": source_name,
                "source_id": str(pid),
            }
        )
    return records


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sync free ($0/mo) Big-4 player & rookie metadata into backend/.players_catalog.db"
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_PLAYER_CATALOG_DB,
        help=f"SQLite output path (default: {DEFAULT_PLAYER_CATALOG_DB})",
    )
    parser.add_argument(
        "--sports",
        default="mlb,nhl,nfl,nba",
        help="Comma-separated leagues to sync: mlb,nhl,nfl,nba",
    )
    parser.add_argument(
        "--mlb-seasons",
        default="2018,2019,2020,2021,2022,2023,2024,2025,2026",
        help="Comma-separated MLB seasons to fetch from statsapi.mlb.com",
    )
    parser.add_argument(
        "--include-milb-aaa",
        action="store_true",
        help="Also fetch Triple-A (sportId=11) rosters for Bowman prospect cards",
    )
    parser.add_argument(
        "--nhl-bios-limit",
        type=int,
        default=2500,
        help="Max NHL skater/goalie bios to page from api.nhle.com/stats/rest",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=45.0,
        help="HTTP timeout in seconds",
    )
    args = parser.parse_args()

    selected = {s.strip().lower() for s in args.sports.split(",") if s.strip()}
    mlb_seasons = [int(y.strip()) for y in args.mlb_seasons.split(",") if y.strip().isdigit()]
    catalog = PlayerCatalog(db_path=args.db)
    catalog.init_schema()

    headers = {"User-Agent": USER_AGENT, "Accept": "application/json, text/csv;q=0.9"}
    with httpx.Client(timeout=args.timeout, headers=headers) as client:
        if "mlb" in selected:
            try:
                recs = fetch_mlb_players(client, mlb_seasons, include_aaa=args.include_milb_aaa)
                saved = catalog.upsert_players(recs, source_tag="mlb_statsapi")
                print(f"[MLB] Synced {saved} player records.")
            except Exception as exc:
                print(f"[MLB] Sync failed ({type(exc).__name__}: {exc})", file=sys.stderr)

        if "nhl" in selected:
            try:
                recs = fetch_nhl_players(client, max_bios_per_role=args.nhl_bios_limit)
                saved = catalog.upsert_players(recs, source_tag="nhl_stats_rest")
                print(f"[NHL] Synced {saved} player records.")
            except Exception as exc:
                print(f"[NHL] Sync failed ({type(exc).__name__}: {exc})", file=sys.stderr)

        if "nfl" in selected:
            try:
                recs = fetch_nfl_players(client)
                saved = catalog.upsert_players(recs, source_tag="nflverse")
                print(f"[NFL] Synced {saved} player records.")
            except Exception as exc:
                print(f"[NFL] Sync failed ({type(exc).__name__}: {exc})", file=sys.stderr)

        if "nba" in selected:
            try:
                recs = fetch_nba_players(client)
                saved = catalog.upsert_players(recs, source_tag="sleeper_nba")
                print(f"[NBA] Synced {saved} player records.")
            except Exception as exc:
                print(f"[NBA] Sync failed ({type(exc).__name__}: {exc})", file=sys.stderr)

    stats = catalog.get_stats()
    print(f"Done! Local Big-4 catalog at {stats['db_path']}: {stats['total_players']} total players -> {stats['by_sport']}")


if __name__ == "__main__":
    main()
