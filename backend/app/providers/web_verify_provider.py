"""Free ($0/mo) Wikipedia/MediaWiki athlete verification & spelling canonicalizer."""

from __future__ import annotations

import re

import httpx
from rapidfuzz import fuzz

from app.models.schemas import CardIdentity, Sport

WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"

_SPORT_HINT_QUERY = {
    Sport.BASEBALL: "baseball",
    Sport.BASKETBALL: "basketball",
    Sport.FOOTBALL: "American football",
    Sport.HOCKEY: "ice hockey",
    Sport.UNKNOWN: "athlete",
}

_SNIPPET_TO_SPORT: list[tuple[Sport, tuple[str, ...]]] = [
    (Sport.BASEBALL, ("baseball", "major league baseball", "mlb", "pitcher", "outfielder", "infielder", "shortstop")),
    (Sport.BASKETBALL, ("basketball", "national basketball association", "nba", "point guard", "shooting guard", "power forward")),
    (Sport.FOOTBALL, ("american football", "national football league", "nfl", "quarterback", "wide receiver", "running back", "linebacker")),
    (Sport.HOCKEY, ("ice hockey", "national hockey league", "nhl", "goaltender", "defenseman", "winger")),
]


def _infer_sport_from_snippet(snippet: str) -> Sport:
    low = snippet.lower()
    for sport, cues in _SNIPPET_TO_SPORT:
        if any(c in low for c in cues):
            return sport
    return Sport.UNKNOWN


async def verify_athlete_on_web(identity: CardIdentity) -> CardIdentity:
    """Cross-check and canonicalize OCR player name & sport via free Wikipedia API ($0/mo)."""
    raw_name = identity.player_name.strip()
    if len(raw_name) < 4:
        return identity

    sport_hint = _SPORT_HINT_QUERY.get(identity.sport, "athlete")
    query = f"{raw_name} {sport_hint}"

    try:
        async with httpx.AsyncClient(
            timeout=5.0,
            headers={"User-Agent": "CardScrape/0.1 (Personal Sports Card Collector Tool)"},
        ) as client:
            resp = await client.get(
                WIKIPEDIA_API,
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": query,
                    "srlimit": "3",
                    "format": "json",
                },
            )
            if resp.status_code != 200:
                return identity
            hits = resp.json().get("query", {}).get("search") or []
    except Exception:
        return identity

    for hit in hits:
        title = str(hit.get("title") or "").strip()
        # Strip Wikipedia disambiguation suffix like " (baseball)"
        clean_title = re.sub(r"\s*\([^)]*\)\s*$", "", title).strip()
        snippet = re.sub(r"<[^>]+>", " ", str(hit.get("snippet") or ""))
        similarity = fuzz.ratio(raw_name.lower(), clean_title.lower())
        inferred_sport = _infer_sport_from_snippet(f"{title} {snippet}")

        if similarity >= 78 and inferred_sport != Sport.UNKNOWN:
            new_sport = identity.sport if identity.sport != Sport.UNKNOWN else inferred_sport
            return identity.model_copy(
                update={
                    "player_name": clean_title,
                    "sport": new_sport,
                    "confidence": round(min(0.96, identity.confidence + 0.08), 2),
                }
            )
    return identity
