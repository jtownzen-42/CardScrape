"""Card identification cascade: PSA Cert -> Local VLM -> Gemini -> CardSight -> Offline OCR."""

from __future__ import annotations

import base64
import json
import re
from typing import Any

import httpx

from app.config import Settings
from app.models.schemas import CardIdentity, Sport
from app.providers.psa_provider import fetch_psa_cert

MAKER_PATTERNS = [
    ("Topps", r"\btopps\b"),
    ("Bowman", r"\bbowman\b"),
    ("Panini", r"\bpanini\b"),
    ("Upper Deck", r"\bupper\s*deck\b"),
    ("Fleer", r"\bfleer\b"),
    ("Donruss", r"\bdonruss\b"),
    ("Score", r"\bscore\b"),
    ("SkyBox", r"\bskybox\b"),
    ("O-Pee-Chee", r"\bo-?pee-?chee\b"),
    ("Leaf", r"\bleaf\b"),
]

SET_PATTERNS = [
    ("Prizm", r"\bprizm\b"),
    ("Optic", r"\boptic\b"),
    ("Topps Chrome", r"\btopps\s+chrome\b"),
    ("Bowman Chrome", r"\bbowman\s+chrome\b"),
    ("Select", r"\bselect\b"),
    ("Mosaic", r"\bmosaic\b"),
    ("Young Guns", r"\byoung\s+guns\b"),
    ("Series 1", r"\bseries\s*1\b"),
    ("Series 2", r"\bseries\s*2\b"),
    ("Update", r"\bupdate\b"),
    ("Heritage", r"\bheritage\b"),
    ("Stadium Club", r"\bstadium\s+club\b"),
    ("SP Authentic", r"\bsp\s+authentic\b"),
    ("Rated Rookie", r"\brated\s+rookie\b"),
    ("Finest", r"\bfinest\b"),
    ("National Treasures", r"\bnational\s+treasures\b"),
]

SPORT_KEYWORDS: dict[Sport, tuple[str, ...]] = {
    Sport.BASEBALL: (
        "mlb", "baseball", "pitcher", "outfield", "infield", "shortstop", "catcher",
        "home run", "batting", "rbi", "era", "yankees", "dodgers", "red sox", "cubs",
        "braves", "astros", "phillies", "mets", "cardinals", "orioles", "padres",
    ),
    Sport.BASKETBALL: (
        "nba", "basketball", "guard", "forward", "center", "rebounds", "assists",
        "3-pt", "lakers", "celtics", "warriors", "bulls", "knicks", "spurs",
        "bucks", "heat", "nuggets", "mavericks", "76ers",
    ),
    Sport.FOOTBALL: (
        "nfl", "football", "quarterback", "wide receiver", "running back", "tight end",
        "linebacker", "touchdown", "passing yds", "rushing", "chiefs", "cowboys",
        "49ers", "eagles", "packers", "bills", "ravens", "steelers", "lions",
    ),
    Sport.HOCKEY: (
        "nhl", "hockey", "young guns", "o-pee-chee", "o pee chee", "defenseman",
        "left wing", "right wing", "goalie", "goals", "maple leafs", "bruins",
        "canadiens", "oilers", "rangers", "blackhawks", "penguins", "avalanche",
    ),
}

PARALLEL_PRESETS_BY_MAKER = {
    "Panini": ["Base", "Silver Prizm", "Holo", "Red White Blue", "Green Prizm", "Blue /199", "Gold /10"],
    "Topps": ["Base", "Refractor", "Prism Refractor", "Sepia Refractor", "Pink Refractor", "Gold /50"],
    "Bowman": ["Base", "Chrome", "Refractor", "Mojo Refractor", "Purple /250", "Gold /50"],
    "Upper Deck": ["Base", "Young Guns", "Canvas", "Exclusives /100", "Clear Cut", "High Gloss /10"],
}


def _guess_sport(text: str) -> Sport:
    lowered = text.lower()
    scores = {
        sport: sum(1 for kw in kws if kw in lowered)
        for sport, kws in SPORT_KEYWORDS.items()
    }
    best_sport, best_score = max(scores.items(), key=lambda item: item[1])
    return best_sport if best_score > 0 else Sport.UNKNOWN


def _extract_player_candidate(lines: list[str], maker: str, set_name: str) -> str:
    skip_words = {
        "rookie", "rc", "panini", "topps", "bowman", "upper", "deck", "fleer",
        "donruss", "prizm", "optic", "chrome", "select", "mosaic", "official",
        "mlb", "nba", "nfl", "nhl", "tm", "inc", "printed", "usa", "card",
    }
    for line in lines:
        cleaned = re.sub(r"[^A-Za-z\s\.\-']", " ", line).strip()
        words = [w for w in cleaned.split() if len(w) > 1]
        if 2 <= len(words) <= 4:
            lowered_words = {w.lower() for w in words}
            if lowered_words & skip_words:
                continue
            if maker and maker.lower() in cleaned.lower():
                continue
            if set_name and set_name.lower() in cleaned.lower():
                continue
            return " ".join(w.title() for w in words)
    return ""


def parse_ocr_fallback(ocr_text: str, slab_cert: str | None = None) -> CardIdentity:
    """Offline $0/mo Big-4 sports card heuristic parser from on-device OCR text."""
    lines = [ln.strip() for ln in ocr_text.splitlines() if ln.strip()]
    joined = " ".join(lines)

    # Extract realistic modern/vintage sports card year (1948-2026), preferring copyright lines
    year_match = re.search(r"(?:©|copyright|\(c\))?\s*(19[4-9]\d|20[0-2]\d)\b", joined, re.IGNORECASE)
    year = int(year_match.group(1)) if year_match else None

    maker = ""
    for canonical, pattern in MAKER_PATTERNS:
        if re.search(pattern, joined, re.IGNORECASE):
            maker = canonical
            break

    set_name = ""
    for canonical, pattern in SET_PATTERNS:
        if re.search(pattern, joined, re.IGNORECASE):
            set_name = canonical
            break
    if not set_name and maker == "Panini" and "donruss" in joined.lower():
        set_name = "Donruss"

    # Card number patterns like "#123", "No. 201", "RC-45", "US110"
    card_number = ""
    num_match = re.search(
        r"(?:#|no\.?\s*)([A-Z]{0,4}-?\d{1,4}[A-Z]?)\b",
        joined,
        re.IGNORECASE,
    )
    if num_match:
        card_number = num_match.group(1).upper()

    serial_match = re.search(r"\b(\d{1,4}\s*/\s*\d{1,4})\b", joined)
    serial_numbered = serial_match.group(1).replace(" ", "") if serial_match else None

    is_rookie = bool(re.search(r"\b(rc|rookie|young\s+guns|rated\s+rookie|1st\s+bowman)\b", joined, re.IGNORECASE))
    is_auto = bool(re.search(r"\b(autograph|auto|certified\s+autograph)\b", joined, re.IGNORECASE))
    is_relic = bool(re.search(r"\b(patch|jersey|relic|memorabilia)\b", joined, re.IGNORECASE))

    sport = _guess_sport(joined)
    player_name = _extract_player_candidate(lines, maker, set_name)

    candidates = list(PARALLEL_PRESETS_BY_MAKER.get(maker, ["Base", "Refractor / Silver", "Numbered Parallel"]))
    if serial_numbered and f"Numbered /{serial_numbered.split('/')[-1]}" not in candidates:
        candidates.insert(1, f"Numbered /{serial_numbered.split('/')[-1]}")

    confidence = 0.25
    if player_name:
        confidence += 0.20
    if year:
        confidence += 0.15
    if maker:
        confidence += 0.15
    if card_number:
        confidence += 0.15

    return CardIdentity(
        player_name=player_name,
        sport=sport,
        year=year,
        maker=maker,
        set_name=set_name,
        card_number=card_number,
        parallel=candidates[0],
        parallel_candidates=candidates,
        serial_numbered=serial_numbered,
        is_rookie=is_rookie,
        is_auto=is_auto,
        is_relic=is_relic,
        slab_cert=slab_cert,
        confidence=round(min(0.90, confidence), 2),
        source_provider="offline_ocr_heuristic",
        raw_ocr_text=ocr_text.strip(),
    )


def _identity_from_dict(data: dict[str, Any], provider: str, raw_ocr_text: str) -> CardIdentity:
    sport_raw = str(data.get("sport") or "UNKNOWN").upper()
    try:
        sport = Sport(sport_raw)
    except ValueError:
        sport = Sport.UNKNOWN

    candidates = [str(c) for c in (data.get("parallel_candidates") or []) if str(c).strip()]
    parallel = str(data.get("parallel") or (candidates[0] if candidates else "Base")).strip()
    if parallel and parallel not in candidates:
        candidates.insert(0, parallel)
    if not candidates:
        candidates = ["Base"]

    year_val = data.get("year")
    parsed_year = int(year_val) if isinstance(year_val, (int, str)) and str(year_val).isdigit() else None

    return CardIdentity(
        player_name=str(data.get("player_name") or "").strip(),
        sport=sport,
        team=str(data.get("team") or "").strip(),
        year=parsed_year,
        maker=str(data.get("maker") or "").strip(),
        set_name=str(data.get("set_name") or "").strip(),
        subset=str(data.get("subset") or "").strip(),
        card_number=str(data.get("card_number") or "").strip().lstrip("#"),
        parallel=parallel,
        parallel_candidates=candidates,
        serial_numbered=data.get("serial_numbered"),
        is_rookie=bool(data.get("is_rookie", False)),
        is_auto=bool(data.get("is_auto", False)),
        is_relic=bool(data.get("is_relic", False)),
        slab_grader=data.get("slab_grader"),
        slab_cert=data.get("slab_cert"),
        confidence=float(data.get("confidence", 0.85)),
        source_provider=provider,
        raw_ocr_text=raw_ocr_text,
    )


_VLM_PROMPT = """Identify this Big-4 US sports card (BASEBALL, BASKETBALL, FOOTBALL, or HOCKEY) from the provided front/back image(s) and OCR hints.
Return strictly valid JSON with keys:
{
  "player_name": string,
  "sport": "BASEBALL"|"BASKETBALL"|"FOOTBALL"|"HOCKEY"|"UNKNOWN",
  "team": string,
  "year": integer|null,
  "maker": string,
  "set_name": string,
  "subset": string,
  "card_number": string,
  "parallel": string,
  "parallel_candidates": string[],
  "serial_numbered": string|null,
  "is_rookie": boolean,
  "is_auto": boolean,
  "is_relic": boolean,
  "confidence": number
}
"""


async def _identify_with_local_vlm(
    front_bytes: bytes,
    back_bytes: bytes | None,
    ocr_text: str,
    settings: Settings,
) -> CardIdentity | None:
    base_url = settings.local_vlm_base_url.strip().rstrip("/")
    if not base_url:
        return None

    content: list[dict[str, Any]] = [
        {"type": "text", "text": f"{_VLM_PROMPT}\nOCR hints:\n{ocr_text[:1200]}"},
        {
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{base64.b64encode(front_bytes).decode()}"},
        },
    ]
    if back_bytes:
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{base64.b64encode(back_bytes).decode()}"},
            }
        )

    payload = {
        "model": settings.local_vlm_model,
        "messages": [{"role": "user", "content": content}],
        "response_format": {"type": "json_object"},
        "temperature": 0.1,
    }
    async with httpx.AsyncClient(timeout=45.0) as client:
        resp = await client.post(f"{base_url}/v1/chat/completions", json=payload)
        if resp.status_code != 200:
            return None
        data = resp.json()
    text = data["choices"][0]["message"]["content"]
    parsed = json.loads(text)
    return _identity_from_dict(parsed, "local_vlm", ocr_text)


async def _identify_with_gemini(
    front_bytes: bytes,
    back_bytes: bytes | None,
    ocr_text: str,
    settings: Settings,
) -> CardIdentity | None:
    api_key = settings.gemini_api_key.strip()
    if not api_key:
        return None

    parts: list[dict[str, Any]] = [
        {"text": f"{_VLM_PROMPT}\nOCR hints:\n{ocr_text[:1200]}"},
        {
            "inline_data": {
                "mime_type": "image/jpeg",
                "data": base64.b64encode(front_bytes).decode(),
            }
        },
    ]
    if back_bytes:
        parts.append(
            {
                "inline_data": {
                    "mime_type": "image/jpeg",
                    "data": base64.b64encode(back_bytes).decode(),
                }
            }
        )

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent"
    )
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.1,
        },
    }
    async with httpx.AsyncClient(timeout=25.0) as client:
        resp = await client.post(url, params={"key": api_key}, json=payload)
        if resp.status_code != 200:
            return None
        body = resp.json()

    text = body["candidates"][0]["content"]["parts"][0]["text"]
    parsed = json.loads(text)
    return _identity_from_dict(parsed, f"gemini:{settings.gemini_model}", ocr_text)


async def _identify_with_cardsight(
    front_bytes: bytes,
    ocr_text: str,
    settings: Settings,
) -> CardIdentity | None:
    api_key = settings.cardsight_api_key.strip()
    if not api_key:
        return None

    headers = {"X-API-Key": api_key}
    files = {"image": ("front.jpg", front_bytes, "image/jpeg")}
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            "https://api.cardsight.ai/v1/identify",
            headers=headers,
            files=files,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
    top = data.get("matches", [{}])[0] if isinstance(data, dict) else {}
    if not top:
        return None
    return _identity_from_dict(
        {
            "player_name": top.get("player") or top.get("name") or "",
            "sport": top.get("sport", "UNKNOWN"),
            "year": top.get("year"),
            "maker": top.get("manufacturer") or top.get("brand") or "",
            "set_name": top.get("set") or "",
            "card_number": top.get("number") or "",
            "parallel": top.get("parallel") or "Base",
            "confidence": top.get("confidence", 0.9),
        },
        "cardsight_ai",
        ocr_text,
    )


async def identify_card(
    front_bytes: bytes | None,
    back_bytes: bytes | None,
    ocr_text: str,
    slab_cert: str | None,
    settings: Settings,
) -> tuple[CardIdentity, list[str]]:
    """Run BYOK identification cascade and always return a structured identity."""
    warnings: list[str] = []

    if slab_cert and settings.psa_api_token.strip():
        try:
            psa_result = await fetch_psa_cert(slab_cert, settings.psa_api_token)
            if psa_result:
                return psa_result, warnings
        except Exception as exc:
            warnings.append(f"PSA cert lookup failed ({type(exc).__name__}); falling back.")

    if front_bytes and settings.local_vlm_base_url.strip():
        try:
            local_res = await _identify_with_local_vlm(front_bytes, back_bytes, ocr_text, settings)
            if local_res:
                return local_res, warnings
        except Exception as exc:
            warnings.append(f"Local VLM unreachable ({type(exc).__name__}); falling back.")

    if front_bytes and settings.gemini_api_key.strip():
        try:
            gemini_res = await _identify_with_gemini(front_bytes, back_bytes, ocr_text, settings)
            if gemini_res:
                return gemini_res, warnings
        except Exception as exc:
            warnings.append(f"Gemini API call failed ({type(exc).__name__}); falling back.")

    if front_bytes and settings.cardsight_api_key.strip():
        try:
            cs_res = await _identify_with_cardsight(front_bytes, ocr_text, settings)
            if cs_res:
                return cs_res, warnings
        except Exception as exc:
            warnings.append(f"CardSight API failed ({type(exc).__name__}); falling back.")

    if not settings.gemini_api_key.strip() and not settings.local_vlm_base_url.strip():
        warnings.append(
            "Running in $0 offline OCR mode. Verify/edit fields or add a free Gemini/Local VLM token in Settings for automatic photo ID."
        )

    return parse_ocr_fallback(ocr_text, slab_cert=slab_cert), warnings
