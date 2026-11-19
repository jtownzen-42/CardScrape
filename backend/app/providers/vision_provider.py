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
from app.providers.psa_provider import fetch_psa_cert
from app.providers.web_verify_provider import verify_athlete_on_web
from app.services.ocr_engine import SpatialOcrToken, extract_spatial_ocr, format_spatial_summary
from app.services.sports_knowledge import parse_sports_card_from_ocr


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
- Exact foil/parallel name (plus plausible parallel_candidates if lighting is ambiguous)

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
) -> CardIdentity | None:
    api_key = settings.gemini_api_key.strip()
    if not api_key:
        return None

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
    return _identity_from_dict(parsed, f"gemini:{settings.gemini_model}+ppocr_v6", combined_hints)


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
        combined_hints,
    )


def _merge_missing_fields(primary: CardIdentity, fallback: CardIdentity) -> CardIdentity:
    """Fill any blank fields on a VLM/API result using our deterministic PP-OCRv6 parse."""
    return primary.model_copy(
        update={
            "player_name": primary.player_name or fallback.player_name,
            "sport": primary.sport if primary.sport != Sport.UNKNOWN else fallback.sport,
            "team": primary.team or fallback.team,
            "year": primary.year or fallback.year,
            "maker": primary.maker or fallback.maker,
            "set_name": primary.set_name or fallback.set_name,
            "card_number": primary.card_number or fallback.card_number,
            "serial_numbered": primary.serial_numbered or fallback.serial_numbered,
            "is_rookie": primary.is_rookie or fallback.is_rookie,
            "is_auto": primary.is_auto or fallback.is_auto,
            "is_relic": primary.is_relic or fallback.is_relic,
        }
    )


async def identify_card(
    front_bytes: bytes | None,
    back_bytes: bytes | None,
    ocr_text: str,
    slab_cert: str | None,
    settings: Settings,
    enable_web_verify: bool = True,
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
            gemini_res = await _identify_with_gemini(front_bytes, back_bytes, combined_hints, settings)
            if gemini_res:
                identified = _merge_missing_fields(gemini_res, ocr_baseline)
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
        if not settings.gemini_api_key.strip() and not settings.local_vlm_base_url.strip():
            warnings.append(
                "Identified via local $0 PP-OCRv6 + Big-4 parser. Add a free Gemini key or Local VLM in Settings for visual parallel detection."
            )

    # 4. Free Wikipedia athlete name/sport canonicalization ($0/mo)
    if enable_web_verify and identified.player_name:
        identified = await verify_athlete_on_web(identified)

    return identified, warnings
