"""Visual defect & subgrade inspection cascade: Ximilar -> Local VLM -> Gemini -> Offline."""

from __future__ import annotations

import base64
import json
from typing import Any

import cv2
import httpx
import numpy as np

from app.config import Settings
from app.models.schemas import DefectInputs
from app.providers.gemini_client import call_gemini_json

_DEFECT_PROMPT = """You are a strict PSA/BGS sports card pre-grader inspecting a card front, card back, and 4 dedicated high-resolution macro corner photos.
Inspect EVERY visible corner tip, edge, and glossy/refractor surface carefully and score conservatively on a 1.0 to 10.0 scale (0.5 increments):
- corners_score: check all 4 macro corner shots for whitening, soft/rounded tips, dings, or fiber fraying (10.0 = razor sharp under macro, 9.5 = tiny speck, 9.0 = minor touch, <=8.5 = visible wear/whitening)
- edges_score: check metallic/colored borders for silvering, chipping, nicks, or rough factory cuts
- surface_score: check for scratches, print lines, dimples, stains, refractor roller lines, or creases
- detected_issues: concrete, concise list of observations per corner/edge/surface (or "All 4 corners appear sharp under macro inspection" if clean)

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
) -> tuple[DefectInputs | None, str, str | None]:
    api_key = settings.gemini_api_key.strip()
    if not api_key or not images:
        return None, "", None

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

    parsed, model_used, err = await call_gemini_json(parts, settings, timeout=35.0)
    if not parsed:
        return None, "", err

    issues = [str(i) for i in (parsed.get("detected_issues") or []) if str(i).strip()]
    issues.insert(0, f"AI Visual Audit ({model_used}): inspected {len(images[:6])} image(s).")
    return (
        DefectInputs(
            corners_score=_clamp_score(parsed.get("corners_score"), 9.0),
            edges_score=_clamp_score(parsed.get("edges_score"), 9.0),
            surface_score=_clamp_score(parsed.get("surface_score"), 9.0),
            has_raking_light=has_raking_light,
            detected_issues=issues,
        ),
        f"gemini:{model_used}",
        None,
    )


def _analyze_corners_opencv_fallback(
    front_bytes: bytes | None,
    corner_crops: list[bytes],
    has_raking_light: bool,
    extra_notes: list[str],
) -> DefectInputs:
    """Deterministic $0 OpenCV inspection of the 4 corner macros & front surface when cloud AI is offline."""
    notes = list(extra_notes)
    corner_sharpness: list[float] = []
    corner_whitening_ratios: list[float] = []

    for crop_bytes in corner_crops[:4]:
        arr = np.frombuffer(crop_bytes, dtype=np.uint8)
        bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR) if arr.size > 0 else None
        if bgr is None:
            continue
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        corner_sharpness.append(lap_var)

        # Estimate white/frayed edge pixels along strong edges (low saturation + high value)
        edges = cv2.Canny(gray, 60, 160)
        dilated = cv2.dilate(edges, np.ones((5, 5), np.uint8))
        edge_pixels = dilated > 0
        edge_count = int(np.count_nonzero(edge_pixels))
        if edge_count > 50:
            sat = hsv[:, :, 1]
            val = hsv[:, :, 2]
            white_edge = edge_pixels & (sat < 35) & (val > 215)
            corner_whitening_ratios.append(float(np.count_nonzero(white_edge)) / edge_count)

    # Map measured edge-whitening & sharpness conservatively to 7.5 - 9.5 (never blind 10 without loupe/VLM)
    if corner_whitening_ratios:
        worst_white = max(corner_whitening_ratios)
        avg_white = sum(corner_whitening_ratios) / len(corner_whitening_ratios)
        corners_score = (
            9.5 if worst_white < 0.08
            else 9.0 if worst_white < 0.16
            else 8.5 if worst_white < 0.28
            else 8.0
        )
        edges_score = (
            9.5 if avg_white < 0.09
            else 9.0 if avg_white < 0.18
            else 8.5 if avg_white < 0.30
            else 8.0
        )
        notes.append(
            f"Local OpenCV macro audit ({len(corner_whitening_ratios)} corner(s)): "
            f"max edge-whitening index {worst_white * 100:.1f}%, avg sharpness {sum(corner_sharpness)/max(1,len(corner_sharpness)):.0f}."
        )
    else:
        corners_score = 9.0
        edges_score = 9.0
        notes.append(
            "Offline $0 mode: inspect the 2x2 zoomed corner loupe & adjust subgrade sliders manually, or add a Gemini / Local VLM / Ximilar token in Settings."
        )

    surface_score = 9.0
    if front_bytes:
        arr = np.frombuffer(front_bytes, dtype=np.uint8)
        bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR) if arr.size > 0 else None
        if bgr is not None:
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            glare_pct = float(np.count_nonzero(gray >= 246)) / max(1, gray.size)
            if glare_pct > 0.12:
                notes.append(
                    f"High foil glare ({glare_pct * 100:.1f}%) on front shot — lower EV slider or capture a 15° raking-light shot for cleaner surface grading."
                )

    return DefectInputs(
        corners_score=corners_score,
        edges_score=edges_score,
        surface_score=surface_score,
        has_raking_light=has_raking_light,
        detected_issues=notes,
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
    failure_notes: list[str] = []

    if front_bytes and settings.ximilar_api_key.strip():
        try:
            res = await _inspect_with_ximilar(front_bytes, back_bytes, settings)
            if res:
                res.has_raking_light = has_raking_light
                return res, "ximilar_ai_grader"
        except Exception as exc:
            failure_notes.append(f"Ximilar grader skipped ({type(exc).__name__}).")

    if images and settings.local_vlm_base_url.strip():
        try:
            res = await _inspect_with_local_vlm(images, has_raking_light, settings)
            if res:
                return res, "local_vlm"
        except Exception as exc:
            failure_notes.append(f"Local VLM skipped ({type(exc).__name__}).")

    if images and settings.gemini_api_key.strip():
        try:
            res, source_name, err = await _inspect_with_gemini(images, has_raking_light, settings)
            if res:
                return res, source_name
            if err:
                failure_notes.append(f"Gemini visual grader unavailable ({err}).")
        except Exception as exc:
            failure_notes.append(f"Gemini visual grader error ({type(exc).__name__}).")

    return (
        _analyze_corners_opencv_fallback(
            front_bytes=front_bytes,
            corner_crops=corner_crops,
            has_raking_light=has_raking_light,
            extra_notes=failure_notes,
        ),
        "opencv_local_macro_grader",
    )
