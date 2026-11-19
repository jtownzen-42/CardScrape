"""Resilient Gemini REST JSON client with automatic multi-model fallback."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.config import Settings

GEMINI_FALLBACK_MODELS: tuple[str, ...] = (
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
    "gemini-flash-latest",
    "gemini-flash-lite-latest",
)


def _strip_json_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


async def call_gemini_json(
    parts: list[dict[str, Any]],
    settings: Settings,
    timeout: float = 15.0,
) -> tuple[dict[str, Any] | None, str, str | None]:
    """Call Gemini generateContent with strict JSON mode and automatic model fallback.

    Returns:
        (parsed_json_or_none, model_used, error_message_if_all_failed)
    """
    api_key = settings.gemini_api_key.strip()
    if not api_key:
        return None, "", "GEMINI_API_KEY not configured"

    preferred = settings.gemini_model.strip() or "gemini-3.8-flash"
    # Avoid deprecated gemini-2.5-flash if left over from an older .env
    models_to_try: list[str] = []
    if preferred and preferred != "gemini-2.5-flash":
        models_to_try.append(preferred)
    for fallback in GEMINI_FALLBACK_MODELS:
        if fallback not in models_to_try:
            models_to_try.append(fallback)

    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.1,
        },
    }

    last_error = "No Gemini models succeeded"
    async with httpx.AsyncClient(timeout=timeout) as client:
        for model_name in models_to_try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
            try:
                resp = await client.post(url, params={"key": api_key}, json=payload)
            except Exception as exc:
                last_error = f"{model_name}: {type(exc).__name__}"
                continue

            if resp.status_code == 200:
                try:
                    body = resp.json()
                    text = body["candidates"][0]["content"]["parts"][0]["text"]
                    parsed = json.loads(_strip_json_fences(text))
                    if isinstance(parsed, dict):
                        return parsed, model_name, None
                    last_error = f"{model_name}: JSON root was not an object"
                except Exception as exc:
                    last_error = f"{model_name}: parse error ({type(exc).__name__})"
                    continue
            else:
                # Retry next model on 404 (deprecated), 429 (quota), 500/503 (overload)
                try:
                    err_msg = resp.json().get("error", {}).get("message", "")[:120]
                except Exception:
                    err_msg = resp.text[:120]
                last_error = f"{model_name} HTTP {resp.status_code}: {err_msg}"
                if resp.status_code in (400, 401, 403):
                    # Auth or malformed request won't succeed on another model
                    break

    return None, "", last_error
