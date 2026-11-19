"""Configuration and BYOK token persistence for CardScrape."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.models.schemas import ProviderStatus, TokenUpdateRequest

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
BYOK_STORE_PATH = BACKEND_DIR / ".byok_tokens.json"

ALLOWED_TOKEN_FIELDS = {
    "gemini_api_key",
    "gemini_model",
    "cardsight_api_key",
    "ximilar_api_key",
    "sportscardspro_api_token",
    "ebay_client_id",
    "ebay_client_secret",
    "psa_api_token",
    "local_vlm_base_url",
    "local_vlm_model",
}


class Settings(BaseSettings):
    """Application settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    cardsight_api_key: str = ""
    ximilar_api_key: str = ""
    sportscardspro_api_token: str = ""
    ebay_client_id: str = ""
    ebay_client_secret: str = ""
    psa_api_token: str = ""
    local_vlm_base_url: str = ""
    local_vlm_model: str = "qwen3-vl:4b"
    # Host-only guard for POST /api/v1/providers/tokens (never in ALLOWED_TOKEN_FIELDS).
    beta_admin_pin: str = ""


def _read_byok_overrides(store_path: Path | None = None) -> dict[str, str]:
    target = store_path or BYOK_STORE_PATH
    if not target.exists():
        return {}
    try:
        raw: Any = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return {}
        return {
            str(k): str(v)
            for k, v in raw.items()
            if k in ALLOWED_TOKEN_FIELDS and isinstance(v, str)
        }
    except (OSError, json.JSONDecodeError):
        return {}


def load_settings(store_path: Path | None = None) -> Settings:
    """Load settings from env/.env and apply saved local BYOK overrides."""
    base = Settings()
    overrides = _read_byok_overrides(store_path)
    if not overrides:
        return base
    return base.model_copy(update=overrides)


def save_byok_tokens(
    payload: TokenUpdateRequest,
    store_path: Path | None = None,
) -> Settings:
    """Persist non-null token updates into `.byok_tokens.json`.

    Passing an empty string explicitly clears a previously saved token override.
    """
    target = store_path or BYOK_STORE_PATH
    current = _read_byok_overrides(target)
    updates = payload.model_dump(exclude_none=True)
    for key, value in updates.items():
        if key not in ALLOWED_TOKEN_FIELDS:
            continue
        cleaned = value.strip()
        if cleaned:
            current[key] = cleaned
        else:
            current.pop(key, None)
    target.write_text(json.dumps(current, indent=2), encoding="utf-8")
    return load_settings(target)


def mask_secret(value: str) -> str | None:
    """Mask a secret so only the last 4 characters are visible."""
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) <= 4:
        return "*" * len(cleaned)
    return f"{'*' * min(8, len(cleaned) - 4)}{cleaned[-4:]}"


def get_provider_statuses(settings: Settings) -> list[ProviderStatus]:
    """Return safe, masked status metadata for every provider slot."""
    statuses = [
        ProviderStatus(
            id="ppocr_v6_spatial",
            label="RapidOCR PP-OCRv6 Spatial Engine (ONNX)",
            category="identification",
            status="active_free",
            cost_tier="$0/mo (local)",
            notes="Multi-pass PaddleOCR v6 (use_cls) + CLAHE foil contrast + 90/270° vertical front strips + back corner/footer upscaling + Big-4 player catalog.",
        ),
        ProviderStatus(
            id="wikipedia_athlete_verify",
            label="Wikipedia Athlete & Sport Verifier",
            category="identification",
            status="active_free",
            cost_tier="$0/mo",
            notes="Canonicalizes OCR player spellings and confirms MLB/NBA/NFL/NHL sport via free MediaWiki API.",
        ),
        ProviderStatus(
            id="local_vlm",
            label="Local Vision LLM (Ollama / llama-server Vulkan)",
            category="identification",
            status="active_free" if settings.local_vlm_base_url.strip() else "not_configured",
            cost_tier="$0/mo (local)",
            masked_preview=settings.local_vlm_base_url.strip() or None,
            notes=f"Model: {settings.local_vlm_model}. Runs locally at $0/mo (Windows AMD RX 5700 XT: use OLLAMA_VULKAN=1 or llama-server --device Vulkan0).",
        ),
        ProviderStatus(
            id="gemini",
            label="Google Gemini Vision API",
            category="identification_and_grading",
            status="active_token" if settings.gemini_api_key.strip() else "not_configured",
            cost_tier="BYOK (Free tier / Pay-as-you-go)",
            masked_preview=mask_secret(settings.gemini_api_key),
            notes=f"Model: {settings.gemini_model}. Structured JSON sports card ID & defect critique.",
        ),
        ProviderStatus(
            id="cardsight",
            label="CardSight AI",
            category="identification",
            status="active_token" if settings.cardsight_api_key.strip() else "not_configured",
            cost_tier="BYOK (Free tier: 750/mo, no CC)",
            masked_preview=mask_secret(settings.cardsight_api_key),
            notes="Official /v1/identify/card visual ID, slab cert reading, parallelSuggestions & cached /v1/catalog/parallels.",
        ),
        ProviderStatus(
            id="psa",
            label="PSA Public Cert API",
            category="identification",
            status="active_token" if settings.psa_api_token.strip() else "not_configured",
            cost_tier="BYOK (Free with PSA account)",
            masked_preview=mask_secret(settings.psa_api_token),
            notes="Instant verified metadata for already-slabbed PSA cards.",
        ),
        ProviderStatus(
            id="ximilar",
            label="Ximilar Collectibles & AI Grader",
            category="grading_and_market",
            status="active_token" if settings.ximilar_api_key.strip() else "not_configured",
            cost_tier="BYOK (Pay-per-scan)",
            masked_preview=mask_secret(settings.ximilar_api_key),
            notes="Computer-vision corner/edge/surface subgrades and multi-market price lookup.",
        ),
        ProviderStatus(
            id="ebay_browse",
            label="eBay Browse API (Active Listings)",
            category="market",
            status=(
                "active_token"
                if settings.ebay_client_id.strip() and settings.ebay_client_secret.strip()
                else "not_configured"
            ),
            cost_tier="BYOK (Free developer keys)",
            masked_preview=mask_secret(settings.ebay_client_id),
            notes="Live active Raw & Graded listings in Sports Trading Cards (261328).",
        ),
        ProviderStatus(
            id="sportscardspro",
            label="SportsCardsPro / PriceCharting API",
            category="market",
            status="active_token" if settings.sportscardspro_api_token.strip() else "not_configured",
            cost_tier="BYOK (Paid API subscription)",
            masked_preview=mask_secret(settings.sportscardspro_api_token),
            notes="Historical sold valuations across Raw, Grade 8, 9, 9.5, and PSA 10.",
        ),
        ProviderStatus(
            id="deep_links",
            label="130point + eBay Sold Deep Links",
            category="market",
            status="active_free",
            cost_tier="$0/mo",
            notes="Pre-filled browser links for Best Offer accepted sales & recent eBay comps.",
        ),
    ]
    return statuses
