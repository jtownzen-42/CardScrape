"""FastAPI application entrypoint for CardScrape."""

from __future__ import annotations

import json

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError

from app.config import get_provider_statuses, load_settings, save_byok_tokens
from app.models.schemas import (
    BetaFeedbackRequest,
    BetaFeedbackResponse,
    BetaSummaryResponse,
    CenteringInput,
    GradeEstimateRequest,
    GradeEstimateResponse,
    IdentifyResponse,
    MarketCompsRequest,
    MarketCompsResponse,
    ProviderStatus,
    RoiRequest,
    RoiResponse,
    TokenUpdateRequest,
)
from app.providers.grading_provider import inspect_card_defects
from app.providers.market_provider import fetch_market_comps
from app.providers.vision_provider import identify_card
from app.services import beta_telemetry
from app.services.cache import CompsCache
from app.services.centering import estimate_grade
from app.services.player_catalog import get_default_player_catalog
from app.services.roi import evaluate_roi

comps_cache = CompsCache()

app = FastAPI(
    title="CardScrape API",
    version="0.1.0",
    description="Local-first BYOK API for Big 4 sports card identification, pre-grading, comps, and ROI.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    """Liveness probe used by the Android app's Test Connection button."""
    return {"status": "ok", "service": "cardscrape-backend", "version": "0.1.0"}


@app.get("/api/v1/catalog/stats")
async def catalog_stats() -> dict[str, object]:
    """Report local Big-4 SQLite player catalog availability and per-sport counts."""
    return get_default_player_catalog().get_stats()


@app.get("/api/v1/providers", response_model=list[ProviderStatus])
async def list_providers() -> list[ProviderStatus]:
    """List provider readiness with masked token previews."""
    settings = load_settings()
    return get_provider_statuses(settings)


@app.post("/api/v1/providers/tokens", response_model=list[ProviderStatus])
async def update_provider_tokens(
    payload: TokenUpdateRequest,
    x_beta_admin_pin: str | None = Header(default=None, alias="X-Beta-Admin-Pin"),
) -> list[ProviderStatus]:
    """Save or clear BYOK provider tokens locally without exposing full secrets.

    When the host sets `BETA_ADMIN_PIN`, a matching `X-Beta-Admin-Pin` header is
    required so remote beta-tester buddies cannot overwrite host tokens.
    """
    settings = load_settings()
    required_pin = settings.beta_admin_pin.strip()
    if required_pin and (x_beta_admin_pin or "").strip() != required_pin:
        raise HTTPException(
            status_code=403,
            detail="BETA_ADMIN_PIN required to modify host BYOK tokens",
        )
    updated = save_byok_tokens(payload)
    return get_provider_statuses(updated)


@app.post("/api/v1/beta/feedback", response_model=BetaFeedbackResponse)
async def beta_feedback_endpoint(payload: BetaFeedbackRequest) -> BetaFeedbackResponse:
    """Record one beta-tester ground-truth sample (JSON only, no photos)."""
    return beta_telemetry.record_beta_feedback(payload)


@app.post("/api/v1/beta/feedback-with-photos", response_model=BetaFeedbackResponse)
async def beta_feedback_with_photos_endpoint(
    payload_json: str = Form(...),
    front_image: UploadFile | None = File(default=None),
    back_image: UploadFile | None = File(default=None),
    corner_images: list[UploadFile] | None = File(default=None),
) -> BetaFeedbackResponse:
    """Record a beta sample plus optional 6-shot photos for future YOLO training."""
    try:
        payload = BetaFeedbackRequest.model_validate_json(payload_json)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=json.loads(exc.json(include_url=False))) from exc

    images: dict[str, bytes] = {}
    if front_image is not None:
        images["front"] = await front_image.read()
    if back_image is not None:
        images["back"] = await back_image.read()
    for idx, corner in enumerate(corner_images or []):
        images[f"corner_{idx}"] = await corner.read()
    return beta_telemetry.record_beta_feedback(payload, images=images or None)


@app.get("/api/v1/beta/summary", response_model=BetaSummaryResponse)
async def beta_summary_endpoint() -> BetaSummaryResponse:
    """Aggregate beta-tester accuracy metrics across all recorded samples."""
    return beta_telemetry.summarize_beta_feedback()


@app.post("/api/v1/identify", response_model=IdentifyResponse)
async def identify_endpoint(
    ocr_text: str = Form(default=""),
    slab_cert: str | None = Form(default=None),
    front_image: UploadFile | None = File(default=None),
    back_image: UploadFile | None = File(default=None),
) -> IdentifyResponse:
    """Identify a Big 4 sports card using the configured BYOK cascade or $0 OCR fallback."""
    settings = load_settings()
    front_bytes = await front_image.read() if front_image else None
    back_bytes = await back_image.read() if back_image else None
    identity, warnings = await identify_card(
        front_bytes=front_bytes,
        back_bytes=back_bytes,
        ocr_text=ocr_text,
        slab_cert=slab_cert,
        settings=settings,
        cache=comps_cache,
    )
    return IdentifyResponse(identity=identity, warnings=warnings)


@app.post("/api/v1/grade/estimate", response_model=GradeEstimateResponse)
async def grade_estimate_endpoint(payload: GradeEstimateRequest) -> GradeEstimateResponse:
    """Estimate centering ceilings, subgrades, and PSA grade probabilities."""
    return estimate_grade(payload)


@app.post("/api/v1/grade/inspect-images", response_model=GradeEstimateResponse)
async def grade_inspect_images_endpoint(
    front_left_pct: float = Form(default=50.0),
    front_top_pct: float = Form(default=50.0),
    back_left_pct: float = Form(default=50.0),
    back_top_pct: float = Form(default=50.0),
    has_back_measurement: bool = Form(default=False),
    has_raking_light: bool = Form(default=False),
    front_image: UploadFile | None = File(default=None),
    back_image: UploadFile | None = File(default=None),
    corner_images: list[UploadFile] | None = File(default=None),
) -> GradeEstimateResponse:
    """Inspect card + 4 zoomed corner crops via BYOK vision grader and estimate full grade."""
    settings = load_settings()
    front_bytes = await front_image.read() if front_image else None
    back_bytes = await back_image.read() if back_image else None
    crops = [await f.read() for f in (corner_images or [])]

    defects, _source = await inspect_card_defects(
        front_bytes=front_bytes,
        back_bytes=back_bytes,
        corner_crops=crops,
        has_raking_light=has_raking_light,
        settings=settings,
    )
    centering = CenteringInput(
        front_left_pct=front_left_pct,
        front_top_pct=front_top_pct,
        back_left_pct=back_left_pct,
        back_top_pct=back_top_pct,
        has_back_measurement=has_back_measurement,
    )
    return estimate_grade(GradeEstimateRequest(centering=centering, defects=defects))


@app.post("/api/v1/market/comps", response_model=MarketCompsResponse)
async def market_comps_endpoint(payload: MarketCompsRequest) -> MarketCompsResponse:
    """Query active + past graded/ungraded comps and always-free 130point/eBay Sold links."""
    settings = load_settings()
    return await fetch_market_comps(payload, settings, cache=comps_cache)


@app.post("/api/v1/roi/evaluate", response_model=RoiResponse)
async def roi_evaluate_endpoint(payload: RoiRequest) -> RoiResponse:
    """Compute expected value across grading tiers and recommend Grade vs Keep Raw."""
    return evaluate_roi(payload)
