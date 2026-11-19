"""Visual defect & subgrade inspection cascade: Ximilar -> Local VLM -> Gemini -> Offline."""

from __future__ import annotations

import base64
import json
from typing import Any

import httpx

from app.config import Settings
from app.models.schemas import DefectInputs

_DEFECT_PROMPT = """You are a strict sports card pre-grader inspecting a card front/back and zoomed corner crops.
Evaluate physical condition conservatively on a 1.0 to 10.0 scale (0.5 increments):
- corners_score: check for whitening, fuzzy tips, dings, bending
- edges_score: check for chipping, silvering, roughness, miscuts
- surface_score: check for scratches, print lines, creases, stains, dimples
- detected_issues: short list of specific visible defects (empty list if clean)

Return strictly valid JSON:
{
  "corners_score": number,
  "edges_score": number,
  "surface_score": number,
  "detected_issues": string[]
}
"""


def _clamp_score(value: Any, default: float = 9.0) -> float:
    try:
        num = float(value)
        return round(max(1.0, min(10.0, num)) * 2.0) / 2.0
    except (TypeError, ValueError):
        return default


async def _inspect_with_ximilar(
    front_bytes: bytes,
    back_bytes: bytes | None,
    settings: Settings,
) -> DefectInputs | None:
    api_key = settings.ximilar_api_key.strip()
    if not api_key:
        return None

    records: list[dict[str, Any]] = [
        {"_base64": base64.b64encode(front_bytes).decode()}
    ]
    if back_bytes:
        records.append({"_base64": base64.b64encode(back_bytes).decode()})

    headers = {
        "Authorization": f"Token {api_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            "https://api.ximilar.com/card-grader/v2/grade",
            headers=headers,
            json={"records": records},
        )
        if resp.status_code != 200:
            return None
        data = resp.json()

    first = (data.get("records") or [{}])[0]
    grades = first.get("grades") or {}
    if not grades:
        return None
    return DefectInputs(
        corners_score=_clamp_score(grades.get("corners"), 9.0),
        edges_score=_clamp_score(grades.get("edges"), 9.0),
        surface_score=_clamp_score(grades.get("surface"), 9.0),
        detected_issues=[
            f"Ximilar AI Grader subgrades applied (corners {grades.get('corners')}, edges {grades.get('edges')}, surface {grades.get('surface')})."
        ],
    )


async def _inspect_with_local_vlm(
    images: list[bytes],
    has_raking_light: bool,
    settings: Settings,
) -> DefectInputs | None:
    base_url = settings.local_vlm_base_url.strip().rstrip("/")
    if not base_url or not images:
        return None

    content: list[dict[str, Any]] = [{"type": "text", "text": _DEFECT_PROMPT}]
    for img in images[:6]:
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{base64.b64encode(img).decode()}"},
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
        parsed = json.loads(resp.json()["choices"][0]["message"]["content"])

    issues = [str(i) for i in (parsed.get("detected_issues") or []) if str(i).strip()]
    return DefectInputs(
        corners_score=_clamp_score(parsed.get("corners_score"), 9.0),
        edges_score=_clamp_score(parsed.get("edges_score"), 9.0),
        surface_score=_clamp_score(parsed.get("surface_score"), 9.0),
        has_raking_light=has_raking_light,
        detected_issues=issues,
    )


async def _inspect_with_gemini(
    images: list[bytes],
    has_raking_light: bool,
    settings: Settings,
) -> DefectInputs | None:
    api_key = settings.gemini_api_key.strip()
    if not api_key or not images:
        return None

    parts: list[dict[str, Any]] = [{"text": _DEFECT_PROMPT}]
    for img in images[:6]:
        parts.append(
            {
                "inline_data": {
                    "mime_type": "image/jpeg",
                    "data": base64.b64encode(img).decode(),
                }
            }
        )

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent"
    )
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, params={"key": api_key}, json=payload)
        if resp.status_code != 200:
            return None
        parsed = json.loads(resp.json()["candidates"][0]["content"]["parts"][0]["text"])

    issues = [str(i) for i in (parsed.get("detected_issues") or []) if str(i).strip()]
    return DefectInputs(
        corners_score=_clamp_score(parsed.get("corners_score"), 9.0),
        edges_score=_clamp_score(parsed.get("edges_score"), 9.0),
        surface_score=_clamp_score(parsed.get("surface_score"), 9.0),
        has_raking_light=has_raking_light,
        detected_issues=issues,
    )


async def inspect_card_defects(
    front_bytes: bytes | None,
    back_bytes: bytes | None,
    corner_crops: list[bytes],
    has_raking_light: bool,
    settings: Settings,
) -> tuple[DefectInputs, str]:
    """Run BYOK visual defect inspection cascade; returns (DefectInputs, source_name)."""
    images = [b for b in [front_bytes, back_bytes, *corner_crops] if b]

    if front_bytes and settings.ximilar_api_key.strip():
        try:
            res = await _inspect_with_ximilar(front_bytes, back_bytes, settings)
            if res:
                res.has_raking_light = has_raking_light
                return res, "ximilar_ai_grader"
        except Exception:
            pass

    if images and settings.local_vlm_base_url.strip():
        try:
            res = await _inspect_with_local_vlm(images, has_raking_light, settings)
            if res:
                return res, "local_vlm"
        except Exception:
            pass

    if images and settings.gemini_api_key.strip():
        try:
            res = await _inspect_with_gemini(images, has_raking_light, settings)
            if res:
                return res, f"gemini:{settings.gemini_model}"
        except Exception:
            pass

    return (
        DefectInputs(
            corners_score=9.0,
            edges_score=9.0,
            surface_score=9.0,
            has_raking_light=has_raking_light,
            detected_issues=[
                "Offline $0 mode: inspect the 2x2 zoomed corner loupe & adjust subgrade sliders manually, or add a Gemini / Local VLM / Ximilar token in Settings."
            ],
        ),
        "offline_manual_default",
    )
