"""Lightweight offline SQLite Big-4 player & rookie catalog with <5 ms RapidFuzz lookup.

Degrades gracefully with zero errors (and creates no DB file on disk) when
`backend/.players_catalog.db` has not been synced yet via `scripts/sync_big4_players.py`.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz, process

from app.config import BACKEND_DIR
from app.models.schemas import Sport

DEFAULT_PLAYER_CATALOG_DB = BACKEND_DIR / ".players_catalog.db"

_SUFFIX_RE = re.compile(r"\b(jr|sr|ii|iii|iv|v)\b\.?", re.IGNORECASE)


def normalize_player_name(name: str) -> str:
    """Normalize accents, punctuation, and whitespace for fast exact/fuzzy matching."""
    decomposed = unicodedata.normalize("NFKD", name or "")
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = re.sub(r"[^A-Za-z0-9\s]", " ", ascii_only).lower()
    return re.sub(r"\s+", " ", cleaned).strip()


def _strip_suffix(norm_name: str) -> str:
    return re.sub(r"\s+", " ", _SUFFIX_RE.sub("", norm_name)).strip()


@dataclass(frozen=True)
class PlayerRecord:
    full_name: str
    sport: Sport
    team: str = ""
    jersey_number: str = ""
    rookie_year: int | None = None
    draft_year: int | None = None
    active_from: int | None = None
    active_to: int | None = None
    is_hof: bool = False
    source: str = ""
    source_id: str = ""
    match_score: float = 100.0


class PlayerCatalog:
    """SQLite-backed Big-4 player & rookie lookup with lazy in-memory RapidFuzz index."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or DEFAULT_PLAYER_CATALOG_DB
        self._loaded_mtime: float | None = None
        self._records_by_norm: dict[str, list[PlayerRecord]] = {}
        self._records_by_base: dict[str, list[PlayerRecord]] = {}
        self._all_names: list[str] = []
        self._names_by_sport: dict[Sport, list[str]] = {}

    def is_available(self) -> bool:
        """Return True only if the SQLite catalog file exists and is non-empty."""
        try:
            return self.db_path.is_file() and self.db_path.stat().st_size > 0
        except OSError:
            return False

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path))

    def init_schema(self) -> None:
        """Create catalog tables (called by sync script or tests, never during read-only lookups)."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS players (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    full_name TEXT NOT NULL,
                    normalized_name TEXT NOT NULL,
                    sport TEXT NOT NULL,
                    team TEXT DEFAULT '',
                    jersey_number TEXT DEFAULT '',
                    rookie_year INTEGER,
                    draft_year INTEGER,
                    active_from INTEGER,
                    active_to INTEGER,
                    is_hof INTEGER DEFAULT 0,
                    source TEXT DEFAULT '',
                    source_id TEXT DEFAULT '',
                    UNIQUE(normalized_name, sport, source, source_id)
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_players_norm_name ON players(normalized_name)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_players_sport ON players(sport)")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS catalog_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )

    def upsert_players(self, records: list[dict[str, Any]], source_tag: str | None = None) -> int:
        """Insert or update player rows in a single transaction."""
        self.init_schema()
        rows: list[tuple[Any, ...]] = []
        for rec in records:
            full_name = str(rec.get("full_name") or "").strip()
            norm = normalize_player_name(full_name)
            if not full_name or not norm:
                continue
            sport_raw = str(rec.get("sport") or "UNKNOWN").upper()
            try:
                sport_val = Sport(sport_raw).value
            except ValueError:
                continue
            if sport_val == Sport.UNKNOWN.value:
                continue

            rookie_year = _to_int(rec.get("rookie_year"))
            draft_year = _to_int(rec.get("draft_year"))
            active_from = _to_int(rec.get("active_from")) or rookie_year
            active_to = _to_int(rec.get("active_to"))
            source = str(rec.get("source") or source_tag or "manual").strip()
            source_id = str(rec.get("source_id") or f"{norm}:{rookie_year or ''}:{draft_year or ''}").strip()

            rows.append(
                (
                    full_name,
                    norm,
                    sport_val,
                    str(rec.get("team") or "").strip(),
                    str(rec.get("jersey_number") or "").strip(),
                    rookie_year,
                    draft_year,
                    active_from,
                    active_to,
                    1 if rec.get("is_hof") else 0,
                    source,
                    source_id,
                )
            )

        if not rows:
            return 0

        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO players (
                    full_name, normalized_name, sport, team, jersey_number,
                    rookie_year, draft_year, active_from, active_to, is_hof,
                    source, source_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(normalized_name, sport, source, source_id) DO UPDATE SET
                    full_name = excluded.full_name,
                    team = CASE WHEN excluded.team != '' THEN excluded.team ELSE players.team END,
                    jersey_number = CASE WHEN excluded.jersey_number != '' THEN excluded.jersey_number ELSE players.jersey_number END,
                    rookie_year = COALESCE(excluded.rookie_year, players.rookie_year),
                    draft_year = COALESCE(excluded.draft_year, players.draft_year),
                    active_from = COALESCE(excluded.active_from, players.active_from),
                    active_to = COALESCE(excluded.active_to, players.active_to),
                    is_hof = MAX(players.is_hof, excluded.is_hof)
                """,
                rows,
            )
            conn.execute(
                """
                INSERT INTO catalog_meta (key, value) VALUES ('last_synced_utc', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (now_iso,),
            )

        self._loaded_mtime = None
        return len(rows)

    def _ensure_index(self) -> bool:
        if not self.is_available():
            return False
        try:
            mtime = self.db_path.stat().st_mtime
        except OSError:
            return False
        if self._loaded_mtime == mtime and self._all_names:
            return True

        records_by_norm: dict[str, list[PlayerRecord]] = {}
        records_by_base: dict[str, list[PlayerRecord]] = {}
        names_by_sport: dict[Sport, set[str]] = {
            Sport.BASEBALL: set(),
            Sport.BASKETBALL: set(),
            Sport.FOOTBALL: set(),
            Sport.HOCKEY: set(),
        }
        try:
            with self._connect() as conn:
                cur = conn.execute(
                    """
                    SELECT full_name, normalized_name, sport, team, jersey_number,
                           rookie_year, draft_year, active_from, active_to, is_hof,
                           source, source_id
                    FROM players
                    """
                )
                for row in cur.fetchall():
                    try:
                        sport_enum = Sport(row[2])
                    except ValueError:
                        continue
                    rec = PlayerRecord(
                        full_name=row[0],
                        sport=sport_enum,
                        team=row[3] or "",
                        jersey_number=row[4] or "",
                        rookie_year=row[5],
                        draft_year=row[6],
                        active_from=row[7],
                        active_to=row[8],
                        is_hof=bool(row[9]),
                        source=row[10] or "",
                        source_id=row[11] or "",
                    )
                    norm = row[1]
                    records_by_norm.setdefault(norm, []).append(rec)
                    base = _strip_suffix(norm)
                    if base and base != norm:
                        records_by_base.setdefault(base, []).append(rec)
                    if sport_enum in names_by_sport:
                        names_by_sport[sport_enum].add(norm)
        except sqlite3.Error:
            return False

        self._records_by_norm = records_by_norm
        self._records_by_base = records_by_base
        self._all_names = list(records_by_norm.keys())
        self._names_by_sport = {s: list(names) for s, names in names_by_sport.items()}
        self._loaded_mtime = mtime
        return bool(self._all_names)

    def _score_candidate(
        self,
        rec: PlayerRecord,
        base_score: float,
        sport: Sport,
        card_year: int | None,
        team: str,
    ) -> float:
        """Rank duplicate/fuzzy player matches using sport, career-span overlap, and team."""
        score = base_score

        if sport != Sport.UNKNOWN:
            if rec.sport == sport:
                score += 15.0
            else:
                score -= 12.0

        if card_year is not None:
            start_yr = rec.active_from or rec.rookie_year or rec.draft_year
            end_yr = rec.active_to
            if start_yr is not None and end_yr is not None:
                if (start_yr - 1) <= card_year <= (end_yr + 1):
                    score += 14.0
                elif card_year < start_yr - 2:
                    score -= 16.0
                elif card_year > end_yr + 4:
                    score -= 8.0
            elif start_yr is not None:
                if card_year >= start_yr - 1:
                    score += 8.0
                elif card_year < start_yr - 2:
                    score -= 14.0
            if rec.rookie_year is not None and card_year == rec.rookie_year:
                score += 4.0
            elif rec.draft_year is not None and card_year == rec.draft_year:
                score += 3.0

        if team and rec.team:
            t_q = team.lower()
            t_r = rec.team.lower()
            if t_q == t_r or t_q in t_r or t_r in t_q or fuzz.WRatio(t_q, t_r) >= 80:
                score += 10.0

        if rec.is_hof:
            score += 2.0

        return score

    def lookup_player(
        self,
        name: str,
        sport: Sport = Sport.UNKNOWN,
        card_year: int | None = None,
        team: str = "",
        score_cutoff: float = 84.0,
    ) -> PlayerRecord | None:
        """Look up a player with <5 ms RapidFuzz matching & career-span disambiguation."""
        norm = normalize_player_name(name)
        if not norm or len(norm) < 4:
            return None
        if not self._ensure_index():
            return None

        candidate_pairs: list[tuple[PlayerRecord, float]] = []

        # 1. Exact normalized match (and base-name match without Jr/Sr when query omits suffix)
        exact = self._records_by_norm.get(norm, [])
        for rec in exact:
            candidate_pairs.append((rec, 100.0))

        base_norm = _strip_suffix(norm)
        if base_norm:
            for rec in self._records_by_base.get(base_norm, []):
                if rec not in exact:
                    candidate_pairs.append((rec, 97.0))
            if base_norm != norm:
                for rec in self._records_by_norm.get(base_norm, []):
                    if rec not in exact:
                        candidate_pairs.append((rec, 96.0))

        # 2. RapidFuzz fuzzy match if no exact match (or exact match has wrong sport)
        need_fuzzy = not candidate_pairs or (
            sport != Sport.UNKNOWN and all(r.sport != sport for r, _ in candidate_pairs)
        )
        if need_fuzzy:
            search_pool = (
                self._names_by_sport.get(sport, [])
                if sport != Sport.UNKNOWN and self._names_by_sport.get(sport)
                else self._all_names
            )
            hits = process.extract(
                norm,
                search_pool,
                scorer=fuzz.WRatio,
                score_cutoff=score_cutoff,
                limit=8,
            )
            # Fall back to all sports if sport-filtered search had no match
            if not hits and sport != Sport.UNKNOWN and search_pool is not self._all_names:
                hits = process.extract(
                    norm,
                    self._all_names,
                    scorer=fuzz.WRatio,
                    score_cutoff=score_cutoff,
                    limit=8,
                )
            for matched_norm, match_score, _ in hits:
                for rec in self._records_by_norm.get(matched_norm, []):
                    candidate_pairs.append((rec, float(match_score)))

        if not candidate_pairs:
            return None

        best_rec, best_base = max(
            candidate_pairs,
            key=lambda pair: self._score_candidate(pair[0], pair[1], sport, card_year, team),
        )
        return PlayerRecord(
            full_name=best_rec.full_name,
            sport=best_rec.sport,
            team=best_rec.team,
            jersey_number=best_rec.jersey_number,
            rookie_year=best_rec.rookie_year,
            draft_year=best_rec.draft_year,
            active_from=best_rec.active_from,
            active_to=best_rec.active_to,
            is_hof=best_rec.is_hof,
            source=best_rec.source,
            source_id=best_rec.source_id,
            match_score=round(best_base, 2),
        )

    def verify_rookie(
        self,
        record: PlayerRecord,
        card_year: int | None,
        set_name: str = "",
    ) -> bool:
        """Return True when card_year matches the player's rookie_year or draft_year."""
        if card_year is None:
            return False
        if record.rookie_year is not None and card_year == record.rookie_year:
            return True
        if record.draft_year is not None and card_year == record.draft_year:
            return True
        # NHL / NBA split-season sets often print the start year matching debut season
        if record.active_from is not None and card_year == record.active_from and record.rookie_year is None:
            return True
        _ = set_name  # reserved for Bowman Draft / prospect set heuristics
        return False

    def get_stats(self) -> dict[str, Any]:
        """Return player counts by sport for `/api/v1/catalog/stats`."""
        base_by_sport = {
            Sport.BASEBALL.value: 0,
            Sport.BASKETBALL.value: 0,
            Sport.FOOTBALL.value: 0,
            Sport.HOCKEY.value: 0,
        }
        if not self.is_available():
            return {
                "available": False,
                "db_path": str(self.db_path),
                "total_players": 0,
                "by_sport": base_by_sport,
                "last_synced_utc": None,
            }

        try:
            with self._connect() as conn:
                rows = conn.execute("SELECT sport, COUNT(*) FROM players GROUP BY sport").fetchall()
                for sport_val, count in rows:
                    if sport_val in base_by_sport:
                        base_by_sport[sport_val] = int(count)
                meta_row = conn.execute(
                    "SELECT value FROM catalog_meta WHERE key = 'last_synced_utc'"
                ).fetchone()
                last_synced = meta_row[0] if meta_row else None
        except sqlite3.Error:
            return {
                "available": False,
                "db_path": str(self.db_path),
                "total_players": 0,
                "by_sport": base_by_sport,
                "last_synced_utc": None,
            }

        total = sum(base_by_sport.values())
        return {
            "available": total > 0,
            "db_path": str(self.db_path),
            "total_players": total,
            "by_sport": base_by_sport,
            "last_synced_utc": last_synced,
        }


def _to_int(val: Any) -> int | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    text = str(val).strip()
    if not text:
        return None
    # Handle float-like CSV values e.g. "2023.0"
    if re.fullmatch(r"\d{4}\.0+", text):
        return int(text.split(".", 1)[0])
    if text.isdigit():
        return int(text)
    return None


_DEFAULT_CATALOG: PlayerCatalog | None = None


def get_default_player_catalog() -> PlayerCatalog:
    """Return the process-wide default PlayerCatalog pointing at `backend/.players_catalog.db`."""
    global _DEFAULT_CATALOG
    if _DEFAULT_CATALOG is None:
        _DEFAULT_CATALOG = PlayerCatalog()
    return _DEFAULT_CATALOG
