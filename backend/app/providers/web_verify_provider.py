"""Free ($0/mo) Wikipedia/Wikidata P5421 athlete verification & BaseballCardPedia helper."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import httpx
from rapidfuzz import fuzz

from app.models.schemas import CardIdentity, Sport
from app.services.cache import CompsCache

WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
BASEBALLCARDPEDIA_API = "https://baseballcardpedia.com/api.php"

WIKIDATA_P5421_TTL_SECONDS = 30 * 86400  # 30 days
WIKIDATA_P5421_MISS_TTL_SECONDS = 7 * 86400  # 7 days for negative cache
BASEBALLCARDPEDIA_TTL_SECONDS = 30 * 86400  # 30 days

USER_AGENT = "CardScrape/0.2 (Personal Sports Card Collector Tool)"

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

_DEFAULT_CACHE: CompsCache | None = None


def _get_cache(cache: CompsCache | None) -> CompsCache | None:
    global _DEFAULT_CACHE
    if cache is not None:
        return cache
    if _DEFAULT_CACHE is None:
        try:
            _DEFAULT_CACHE = CompsCache()
        except Exception:
            return None
    return _DEFAULT_CACHE


def _infer_sport_from_snippet(snippet: str) -> Sport:
    low = snippet.lower()
    for sport, cues in _SNIPPET_TO_SPORT:
        if any(c in low for c in cues):
            return sport
    return Sport.UNKNOWN


async def resolve_tcdb_pid_via_wikidata(
    wikipedia_title: str,
    client: httpx.AsyncClient | None = None,
    cache: CompsCache | None = None,
) -> int | None:
    """Resolve TCDB Person ID (pid) at $0/mo via Wikipedia -> Wikidata P5421 (CC0).

    Makes ZERO HTTP requests to tcdb.com and caches results in SQLite CompsCache (30 days).
    """
    cleaned_title = wikipedia_title.strip()
    if not cleaned_title:
        return None

    active_cache = _get_cache(cache)
    cache_key = f"wikidata_p5421:{cleaned_title.lower()}"
    if active_cache is not None:
        cached = active_cache.get(cache_key)
        if cached is not None and "tcdb_pid" in cached:
            val = cached["tcdb_pid"]
            return int(val) if isinstance(val, int) and val > 0 else None

    async def _query(http_client: httpx.AsyncClient) -> int | None:
        # Step 1: Wikipedia title -> Wikidata QID
        pp_resp = await http_client.get(
            WIKIPEDIA_API,
            params={
                "action": "query",
                "titles": cleaned_title,
                "prop": "pageprops",
                "ppprop": "wikibase_item",
                "redirects": "1",
                "format": "json",
            },
        )
        if pp_resp.status_code != 200:
            return None
        pages = (pp_resp.json().get("query") or {}).get("pages") or {}
        qid = next(
            (
                p.get("pageprops", {}).get("wikibase_item")
                for p in pages.values()
                if isinstance(p, dict) and p.get("pageprops", {}).get("wikibase_item")
            ),
            None,
        )
        if not qid:
            return None

        # Step 2: Wikidata QID -> P5421 (Trading Card Database name ID)
        wd_resp = await http_client.get(
            WIKIDATA_API,
            params={
                "action": "wbgetentities",
                "ids": qid,
                "props": "claims",
                "format": "json",
            },
        )
        if wd_resp.status_code != 200:
            return None
        claims = (wd_resp.json().get("entities") or {}).get(qid, {}).get("claims") or {}
        for claim in claims.get("P5421") or []:
            val = (claim.get("mainsnak") or {}).get("datavalue", {}).get("value")
            if isinstance(val, str) and val.isdigit():
                return int(val)
            if isinstance(val, int) and val > 0:
                return val
        return None

    try:
        if client is not None:
            pid = await _query(client)
        else:
            async with httpx.AsyncClient(timeout=5.0, headers={"User-Agent": USER_AGENT}) as own_client:
                pid = await _query(own_client)
    except Exception:
        return None

    if active_cache is not None:
        ttl = WIKIDATA_P5421_TTL_SECONDS if pid is not None else WIKIDATA_P5421_MISS_TTL_SECONDS
        active_cache.set(cache_key, {"tcdb_pid": pid}, ttl_seconds=ttl)
    return pid


async def lookup_baseballcardpedia_set(
    year: int | None,
    set_name: str,
    maker: str = "",
    cache: CompsCache | None = None,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any] | None:
    """Optional cached BaseballCardPedia ($0/mo MediaWiki API) MLB set-checklist lookup.

    Gracefully returns None on any network/API failure or when no matching page exists.
    """
    parts = [str(year) if year else "", maker.strip(), set_name.strip()]
    query = " ".join(p for p in parts if p).strip()
    if len(query) < 4:
        return None

    active_cache = _get_cache(cache)
    cache_key = f"baseballcardpedia_set:{query.lower()}"
    if active_cache is not None:
        cached = active_cache.get(cache_key)
        if cached is not None:
            return cached.get("result")

    async def _query(http_client: httpx.AsyncClient) -> dict[str, Any] | None:
        search_resp = await http_client.get(
            BASEBALLCARDPEDIA_API,
            params={
                "action": "query",
                "list": "search",
                "srsearch": query,
                "srlimit": "3",
                "format": "json",
            },
        )
        if search_resp.status_code != 200:
            return None
        hits = (search_resp.json().get("query") or {}).get("search") or []
        if not hits:
            return None

        best_hit = max(
            hits,
            key=lambda h: fuzz.token_set_ratio(query.lower(), str(h.get("title") or "").lower()),
        )
        title = str(best_hit.get("title") or "").strip()
        if not title or fuzz.token_set_ratio(query.lower(), title.lower()) < 65:
            return None

        snippet = re.sub(r"<[^>]+>", " ", str(best_hit.get("snippet") or "")).strip()
        page_slug = quote(title.replace(" ", "_"), safe="_-()")
        return {
            "title": title,
            "page_id": best_hit.get("pageid"),
            "snippet": re.sub(r"\s+", " ", snippet),
            "url": f"https://baseballcardpedia.com/index.php/{page_slug}",
            "source": "baseballcardpedia_mediawiki",
        }

    try:
        if client is not None:
            result = await _query(client)
        else:
            async with httpx.AsyncClient(timeout=5.0, headers={"User-Agent": USER_AGENT}) as own_client:
                result = await _query(own_client)
    except Exception:
        return None

    if active_cache is not None:
        ttl = BASEBALLCARDPEDIA_TTL_SECONDS if result is not None else WIKIDATA_P5421_MISS_TTL_SECONDS
        active_cache.set(cache_key, {"result": result}, ttl_seconds=ttl)
    return result


async def verify_athlete_on_web(
    identity: CardIdentity,
    cache: CompsCache | None = None,
) -> CardIdentity:
    """Cross-check OCR player name/sport via Wikipedia & resolve TCDB pid via Wikidata P5421."""
    raw_name = identity.player_name.strip()
    if len(raw_name) < 4:
        return identity

    sport_hint = _SPORT_HINT_QUERY.get(identity.sport, "athlete")
    query = f"{raw_name} {sport_hint}"

    try:
        async with httpx.AsyncClient(
            timeout=5.0,
            headers={"User-Agent": USER_AGENT},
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

            for hit in hits:
                title = str(hit.get("title") or "").strip()
                # Strip Wikipedia disambiguation suffix like " (baseball)"
                clean_title = re.sub(r"\s*\([^)]*\)\s*$", "", title).strip()
                snippet = re.sub(r"<[^>]+>", " ", str(hit.get("snippet") or ""))
                similarity = fuzz.ratio(raw_name.lower(), clean_title.lower())
                inferred_sport = _infer_sport_from_snippet(f"{title} {snippet}")

                if similarity >= 78 and inferred_sport != Sport.UNKNOWN:
                    new_sport = identity.sport if identity.sport != Sport.UNKNOWN else inferred_sport
                    tcdb_pid = identity.tcdb_pid
                    if tcdb_pid is None:
                        tcdb_pid = await resolve_tcdb_pid_via_wikidata(title, client=client, cache=cache)
                    return identity.model_copy(
                        update={
                            "player_name": clean_title,
                            "sport": new_sport,
                            "tcdb_pid": tcdb_pid,
                            "confidence": round(min(0.96, identity.confidence + 0.08), 2),
                        }
                    )
    except Exception:
        return identity

    return identity
