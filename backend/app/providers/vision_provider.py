"""Card identification cascade:
PSA Cert -> PP-OCRv6 Spatial Extraction -> Local VLM / Gemini / CardSight -> Big-4 Knowledge Parser + Free Web Verification.
"""

from __future__ import annotations

import asyncio
import base64
import json
from typing import Any

import httpx

from app.config import Settings
from app.models.schemas import CardIdentity, Sport
from app.providers.gemini_client import call_gemini_json
from app.providers.psa_provider import fetch_psa_cert
from app.providers.web_verify_provider import verify_athlete_on_web
from app.services.cache import CompsCache
from app.services.ocr_engine import SpatialOcrToken, extract_spatial_ocr, format_spatial_summary
from app.services.sports_knowledge import parse_sports_card_from_ocr

CARDSIGHT_IDENTIFY_URL = "https://api.cardsight.ai/v1/identify/card"
CARDSIGHT_PARALLELS_URL = "https://api.cardsight.ai/v1/catalog/parallels"
CARDSIGHT_PARALLELS_TTL_SECONDS = 30 * 24 * 3600  # 30 days


def parse_ocr_fallback(ocr_text: str, slab_cert: str | None = None) -> CardIdentity:
    """Offline $0/mo Big-4 sports card parser from plain OCR text."""
    return parse_sports_card_from_ocr(
        spatial_tokens=[],
        mlkit_ocr_text=ocr_text,
        slab_cert=slab_cert,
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
        confidence=float(data.get("confidence", 0.88)),
        source_provider=provider,
        raw_ocr_text=raw_ocr_text,
    )


_VLM_PROMPT = """Identify this Big-4 US sports card (BASEBALL, BASKETBALL, FOOTBALL, or HOCKEY) from the provided front/back image(s) and high-accuracy PP-OCRv6 spatial text hints.
Pay special attention to:
- Back copyright footer for exact release year & manufacturer (do NOT use player birth year or stat table years)
- Back top-left / top-right corner for the exact card number
- Visual foil / border color on the front (e.g., Gold Refractor, Silver Prizm, Blue Refractor, Sepia, X-Fractor, Base) combined with any serial numbering (/50, /99, /199) on the back
- Provide plausible parallel_candidates if lighting makes exact foil shade ambiguous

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
    combined_hints: str,
    settings: Settings,
) -> CardIdentity | None:
    base_url = settings.local_vlm_base_url.strip().rstrip("/")
    if not base_url:
        return None

    content: list[dict[str, Any]] = [
        {"type": "text", "text": f"{_VLM_PROMPT}\nSpatial OCR hints:\n{combined_hints[:2200]}"},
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
    return _identity_from_dict(parsed, "local_vlm+ppocr_v6", combined_hints)


async def _identify_with_gemini(
    front_bytes: bytes,
    back_bytes: bytes | None,
    combined_hints: str,
    settings: Settings,
) -> tuple[CardIdentity | None, str | None]:
    api_key = settings.gemini_api_key.strip()
    if not api_key:
        return None, None

    parts: list[dict[str, Any]] = [
        {"text": f"{_VLM_PROMPT}\nSpatial OCR hints:\n{combined_hints[:2200]}"},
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

    parsed, model_used, err = await call_gemini_json(parts, settings, timeout=25.0)
    if not parsed:
        return None, err
    return _identity_from_dict(parsed, f"gemini:{model_used}+ppocr_v6", combined_hints), None


def _parse_cardsight_confidence(raw: Any, default: float = 0.90) -> float:
    if isinstance(raw, (int, float)):
        val = float(raw)
        return max(0.0, min(1.0, val / 100.0 if val > 1.0 else val))
    if isinstance(raw, str):
        label = raw.strip().lower()
        if label in ("high", "exact", "very_high"):
            return 0.94
        if label == "medium":
            return 0.78
        if label == "low":
            return 0.58
    return default


def _parse_cardsight_sport(raw: Any) -> str:
    text = str(raw or "").strip().lower()
    if "baseball" in text or text == "mlb":
        return Sport.BASEBALL.value
    if "basketball" in text or text == "nba":
        return Sport.BASKETBALL.value
    if "football" in text or text == "nfl":
        return Sport.FOOTBALL.value
    if "hockey" in text or text == "nhl":
        return Sport.HOCKEY.value
    return Sport.UNKNOWN.value


def _extract_parallel_suggestions(raw_suggestions: Any) -> tuple[list[str], str | None]:
    """Parse CardSight `parallelSuggestions` (list of strings or dicts) into candidate names + top high-conf match."""
    names: list[str] = []
    high_conf_parallel: str | None = None
    if not isinstance(raw_suggestions, list):
        return names, high_conf_parallel

    for item in raw_suggestions:
        if isinstance(item, str):
            label = item.strip()
            if label and label not in names:
                names.append(label)
        elif isinstance(item, dict):
            label = str(
                item.get("name")
                or item.get("parallelName")
                or item.get("parallel")
                or ""
            ).strip()
            if label and label not in names:
                names.append(label)
            conf_raw = item.get("confidence")
            if high_conf_parallel is None and label:
                if isinstance(conf_raw, str) and conf_raw.strip().lower() in ("high", "exact"):
                    high_conf_parallel = label
                elif isinstance(conf_raw, (int, float)) and float(conf_raw) >= 0.85:
                    high_conf_parallel = label
    return names, high_conf_parallel


def _parse_cardsight_identify_response(
    data: Any,
    combined_hints: str,
) -> CardIdentity | None:
    """Parse official CardSight AI `POST /v1/identify/card` response schema."""
    if not isinstance(data, dict):
        return None
    detections = data.get("detections")
    if not isinstance(detections, list) or not detections:
        return None
    det = detections[0]
    if not isinstance(det, dict):
        return None

    card = det.get("card") if isinstance(det.get("card"), dict) else {}
    grading = det.get("grading") if isinstance(det.get("grading"), dict) else {}
    if not card and not grading:
        return None

    release_name = str(card.get("releaseName") or "").strip()
    set_name_raw = str(card.get("setName") or "").strip()
    set_name = release_name or set_name_raw
    subset = (
        set_name_raw
        if release_name and set_name_raw and set_name_raw.lower() not in ("base", "base set", release_name.lower())
        else ""
    )

    numbered_to = card.get("numberedTo")
    serial_numbered: str | None = None
    if isinstance(numbered_to, int) and numbered_to > 0:
        serial_numbered = f"/{numbered_to}"
    elif isinstance(numbered_to, str) and numbered_to.strip():
        cleaned_num = numbered_to.strip()
        serial_numbered = cleaned_num if "/" in cleaned_num else f"/{cleaned_num}"

    attrs = [str(a).strip().lower() for a in (card.get("attributes") or []) if str(a).strip()]
    is_rookie = any(k in attr for attr in attrs for k in ("rookie", "rc", "1st"))
    is_auto = any("auto" in attr for attr in attrs)
    is_relic = any(k in attr for attr in attrs for k in ("relic", "memorabilia", "mem", "patch", "jersey"))

    suggestion_names, high_conf_suggestion = _extract_parallel_suggestions(card.get("parallelSuggestions"))
    explicit_parallel = str(card.get("parallel") or card.get("parallelName") or "").strip()
    parallel = explicit_parallel or high_conf_suggestion or "Base"

    parallel_candidates: list[str] = []
    for cand in [parallel, *suggestion_names, "Base"]:
        if cand and cand not in parallel_candidates:
            parallel_candidates.append(cand)

    slab_company = str(grading.get("company") or "").strip() or None
    slab_grade = str(grading.get("grade") or "").strip()
    slab_cert = str(grading.get("certNumber") or "").strip() or None

    hints_out = combined_hints
    if slab_company or slab_grade or slab_cert:
        grading_summary = " ".join(
            p for p in [slab_company or "", slab_grade, f"#{slab_cert}" if slab_cert else ""] if p
        )
        hints_out = "\n".join(p for p in [f"[CARDSIGHT:GRADING] {grading_summary}", combined_hints] if p)

    sport_val = _parse_cardsight_sport(
        card.get("sport") or card.get("segment") or det.get("sport") or det.get("segment")
    )
    confidence = _parse_cardsight_confidence(
        det.get("confidence") if det.get("confidence") is not None else card.get("confidence"),
        default=0.90,
    )

    return _identity_from_dict(
        {
            "player_name": card.get("name") or "",
            "sport": sport_val,
            "team": card.get("team") or "",
            "year": card.get("year"),
            "maker": card.get("manufacturer") or "",
            "set_name": set_name,
            "subset": subset,
            "card_number": card.get("number") or "",
            "parallel": parallel,
            "parallel_candidates": parallel_candidates,
            "serial_numbered": serial_numbered,
            "is_rookie": is_rookie,
            "is_auto": is_auto,
            "is_relic": is_relic,
            "slab_grader": slab_company,
            "slab_cert": slab_cert,
            "confidence": confidence,
        },
        "cardsight_ai",
        hints_out,
    )


async def _identify_with_cardsight(
    front_bytes: bytes,
    combined_hints: str,
    settings: Settings,
) -> CardIdentity | None:
    api_key = settings.cardsight_api_key.strip()
    if not api_key:
        return None

    headers = {"X-API-Key": api_key}
    files = {"image": ("front.jpg", front_bytes, "image/jpeg")}
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            CARDSIGHT_IDENTIFY_URL,
            headers=headers,
            files=files,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
    return _parse_cardsight_identify_response(data, combined_hints)


async def fetch_cardsight_set_parallels(
    release_name: str,
    year: int | None,
    settings: Settings,
    cache: CompsCache | None = None,
) -> list[str]:
    """Fetch & cache (30-day TTL in CompsCache) set parallel names from CardSight `/v1/catalog/parallels`."""
    api_key = settings.cardsight_api_key.strip()
    cleaned_release = release_name.strip()
    if not api_key or not cleaned_release:
        return []

    cache_key = f"cardsight_parallels:{year or 'any'}:{cleaned_release.lower()}"
    active_cache = cache if cache is not None else CompsCache()
    cached = active_cache.get(cache_key)
    if cached and isinstance(cached.get("parallels"), list):
        return [str(p).strip() for p in cached["parallels"] if str(p).strip()]

    params: dict[str, Any] = {"releaseName": cleaned_release}
    if year is not None:
        params["year"] = year

    headers = {"X-API-Key": api_key}
    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.get(
            CARDSIGHT_PARALLELS_URL,
            headers=headers,
            params=params,
        )
        if resp.status_code != 200:
            return []
        payload = resp.json()

    raw_items: Any = payload
    if isinstance(payload, dict):
        raw_items = (
            payload.get("parallels")
            or payload.get("data")
            or payload.get("items")
            or []
        )

    parallels: list[str] = []
    if isinstance(raw_items, list):
        for item in raw_items:
            if isinstance(item, str):
                label = item.strip()
            elif isinstance(item, dict):
                label = str(item.get("name") or item.get("parallelName") or "").strip()
            else:
                label = ""
            if label and label not in parallels:
                parallels.append(label)

    if parallels:
        active_cache.set(
            cache_key,
            {"release_name": cleaned_release, "year": year, "parallels": parallels},
            ttl_seconds=CARDSIGHT_PARALLELS_TTL_SECONDS,
        )
    return parallels


def _merge_missing_fields(primary: CardIdentity, fallback: CardIdentity) -> CardIdentity:
    """Fill any blank fields on a VLM/API result using our deterministic PP-OCRv6 parse."""
    merged_candidates = list(primary.parallel_candidates)
    for cand in fallback.parallel_candidates:
        if cand and cand not in merged_candidates:
            merged_candidates.append(cand)
    return primary.model_copy(
        update={
            "player_name": primary.player_name or fallback.player_name,
            "sport": primary.sport if primary.sport != Sport.UNKNOWN else fallback.sport,
            "team": primary.team or fallback.team,
            "year": primary.year or fallback.year,
            "maker": primary.maker or fallback.maker,
            "set_name": primary.set_name or fallback.set_name,
            "subset": primary.subset or fallback.subset,
            "card_number": primary.card_number or fallback.card_number,
            "parallel_candidates": merged_candidates or ["Base"],
            "serial_numbered": primary.serial_numbered or fallback.serial_numbered,
            "is_rookie": primary.is_rookie or fallback.is_rookie,
            "is_auto": primary.is_auto or fallback.is_auto,
            "is_relic": primary.is_relic or fallback.is_relic,
            "slab_grader": primary.slab_grader or fallback.slab_grader,
            "slab_cert": primary.slab_cert or fallback.slab_cert,
        }
    )


async def identify_card(
    front_bytes: bytes | None,
    back_bytes: bytes | None,
    ocr_text: str,
    slab_cert: str | None,
    settings: Settings,
    enable_web_verify: bool = True,
    cache: CompsCache | None = None,
) -> tuple[CardIdentity, list[str]]:
    """Run state-of-the-art PP-OCRv6 + BYOK vision cascade + free Wikipedia athlete check."""
    warnings: list[str] = []

    # 1. Instant verified cert lookup for already-slabbed PSA cards
    if slab_cert and settings.psa_api_token.strip():
        try:
            psa_result = await fetch_psa_cert(slab_cert, settings.psa_api_token)
            if psa_result:
                return psa_result, warnings
        except Exception as exc:
            warnings.append(f"PSA cert lookup failed ({type(exc).__name__}); falling back.")

    # 2. Run local PP-OCRv6 spatial multi-pass OCR (front + back) off the event loop
    spatial_tokens: list[SpatialOcrToken] = []
    try:
        if front_bytes:
            spatial_tokens.extend(await asyncio.to_thread(extract_spatial_ocr, front_bytes, "front"))
        if back_bytes:
            spatial_tokens.extend(await asyncio.to_thread(extract_spatial_ocr, back_bytes, "back"))
    except Exception as exc:
        warnings.append(f"PP-OCRv6 local pass skipped ({type(exc).__name__}); using on-device ML Kit OCR.")

    spatial_summary = format_spatial_summary(spatial_tokens)
    combined_hints = "\n".join(p for p in [spatial_summary, ocr_text.strip()] if p)
    ocr_baseline = parse_sports_card_from_ocr(
        spatial_tokens=spatial_tokens,
        mlkit_ocr_text=ocr_text,
        slab_cert=slab_cert,
    )

    # 3. Optional BYOK / Local VLM enrichment (fed with both images AND spatial PP-OCRv6 hints)
    identified: CardIdentity | None = None
    if front_bytes and settings.local_vlm_base_url.strip():
        try:
            local_res = await _identify_with_local_vlm(front_bytes, back_bytes, combined_hints, settings)
            if local_res:
                identified = _merge_missing_fields(local_res, ocr_baseline)
        except Exception as exc:
            warnings.append(f"Local VLM unreachable ({type(exc).__name__}); falling back to PP-OCRv6.")

    if identified is None and front_bytes and settings.gemini_api_key.strip():
        try:
            gemini_res, gemini_err = await _identify_with_gemini(front_bytes, back_bytes, combined_hints, settings)
            if gemini_res:
                identified = _merge_missing_fields(gemini_res, ocr_baseline)
            elif gemini_err:
                warnings.append(f"Gemini ID fallback ({gemini_err}); using PP-OCRv6.")
        except Exception as exc:
            warnings.append(f"Gemini API call failed ({type(exc).__name__}); falling back to PP-OCRv6.")

    if identified is None and front_bytes and settings.cardsight_api_key.strip():
        try:
            cs_res = await _identify_with_cardsight(front_bytes, combined_hints, settings)
            if cs_res:
                identified = _merge_missing_fields(cs_res, ocr_baseline)
        except Exception as exc:
            warnings.append(f"CardSight API failed ({type(exc).__name__}); falling back to PP-OCRv6.")

    if identified is None:
        identified = ocr_baseline
        if (
            not settings.gemini_api_key.strip()
            and not settings.local_vlm_base_url.strip()
            and not settings.cardsight_api_key.strip()
        ):
            warnings.append(
                "Identified via local $0 PP-OCRv6 + Big-4 parser. Add a free CardSight (750/mo), Gemini key, or Local VLM in Settings for visual parallel detection."
            )

    # 3b. Enrich parallel_candidates from cached CardSight /v1/catalog/parallels (30-day TTL)
    if settings.cardsight_api_key.strip() and identified.set_name:
        try:
            catalog_parallels = await fetch_cardsight_set_parallels(
                release_name=identified.set_name,
                year=identified.year,
                settings=settings,
                cache=cache,
            )
            if catalog_parallels:
                merged = list(identified.parallel_candidates)
                for p in catalog_parallels:
                    if p not in merged:
                        merged.append(p)
                identified = identified.model_copy(update={"parallel_candidates": merged[:24]})
        except Exception:
            pass

    # 4. Free Wikipedia athlete name/sport canonicalization ($0/mo)
    if enable_web_verify and identified.player_name:
        identified = await verify_athlete_on_web(identified)

    return identified, warnings
