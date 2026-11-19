"""Pydantic v2 domain models shared across API routes and providers."""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class Sport(str, Enum):
    BASEBALL = "BASEBALL"
    BASKETBALL = "BASKETBALL"
    FOOTBALL = "FOOTBALL"
    HOCKEY = "HOCKEY"
    UNKNOWN = "UNKNOWN"


class CardIdentity(BaseModel):
    player_name: str = ""
    sport: Sport = Sport.UNKNOWN
    team: str = ""
    year: int | None = None
    maker: str = ""
    set_name: str = ""
    subset: str = ""
    card_number: str = ""
    parallel: str = "Base"
    parallel_candidates: list[str] = Field(default_factory=lambda: ["Base"])
    serial_numbered: str | None = None
    is_rookie: bool = False
    is_auto: bool = False
    is_relic: bool = False
    slab_grader: str | None = None
    slab_cert: str | None = None
    tcdb_pid: int | None = None
    tcdb_sid: int | None = None
    tcdb_cid: int | None = None
    psa_spec_id: int | None = None
    psa_gem_rate: float | None = None
    psa_total_pop: int | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    source_provider: str = "offline_ocr_heuristic"
    raw_ocr_text: str = ""


class IdentifyResponse(BaseModel):
    identity: CardIdentity
    warnings: list[str] = Field(default_factory=list)


class CenteringInput(BaseModel):
    front_left_pct: float = Field(default=50.0, ge=5.0, le=95.0)
    front_top_pct: float = Field(default=50.0, ge=5.0, le=95.0)
    back_left_pct: float = Field(default=50.0, ge=5.0, le=95.0)
    back_top_pct: float = Field(default=50.0, ge=5.0, le=95.0)
    has_back_measurement: bool = True


class DefectInputs(BaseModel):
    corners_score: float = Field(default=9.0, ge=1.0, le=10.0)
    edges_score: float = Field(default=9.0, ge=1.0, le=10.0)
    surface_score: float = Field(default=9.0, ge=1.0, le=10.0)
    has_raking_light: bool = False
    detected_issues: list[str] = Field(default_factory=list)


class GradeEstimateRequest(BaseModel):
    centering: CenteringInput = Field(default_factory=CenteringInput)
    defects: DefectInputs = Field(default_factory=DefectInputs)


class CenteringSummary(BaseModel):
    front_lr: str
    front_tb: str
    front_worst_major_pct: float
    back_lr: str
    back_tb: str
    back_worst_major_pct: float
    ceilings: dict[str, str]


class GradeEstimateResponse(BaseModel):
    centering_summary: CenteringSummary
    centering_score: float
    corners_score: float
    edges_score: float
    surface_score: float
    projected_psa_grade: int
    projected_label: str
    grade_probabilities: dict[str, float]
    confidence: Literal["HIGH", "MEDIUM", "LOW"]
    notes: list[str] = Field(default_factory=list)


class MarketCompsRequest(BaseModel):
    identity: CardIdentity
    include_active: bool = True
    include_sold: bool = True


class MarketListing(BaseModel):
    title: str
    price_usd: float
    shipping_usd: float = 0.0
    total_usd: float
    condition_bucket: Literal[
        "RAW",
        "PSA_10",
        "PSA_9",
        "PSA_8",
        "PSA_7",
        "SGC_10",
        "BGS_9_5",
        "BGS_10",
        "BGS_10_BL",
        "CGC_10",
        "CGC_10_P",
        "TAG_10",
        "OTHER_GRADED",
    ]
    listing_type: Literal["SOLD", "ACTIVE"]
    source: str
    sold_date: str | None = None
    url: str | None = None


class MarketSummaryStats(BaseModel):
    raw_sold_median: float | None = None
    raw_sold_count: int = 0
    raw_active_floor: float | None = None
    graded_sold_medians: dict[str, float] = Field(default_factory=dict)
    graded_sold_counts: dict[str, int] = Field(default_factory=dict)
    graded_active_floors: dict[str, float] = Field(default_factory=dict)


class MarketCompsResponse(BaseModel):
    query_raw: str
    query_graded: str
    stats: MarketSummaryStats
    recent_sales: list[MarketListing] = Field(default_factory=list)
    active_listings: list[MarketListing] = Field(default_factory=list)
    deep_links: dict[str, str] = Field(default_factory=dict)
    sources_used: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class GraderTierFee(BaseModel):
    grader: Literal["PSA", "SGC", "CGC", "BGS", "TAG"]
    tier_name: str
    fee_usd: float = Field(ge=0.0)
    max_declared_value_usd: float | None = None


class RoiRequest(BaseModel):
    grade_probabilities: dict[str, float]
    raw_value_usd: float | None = Field(default=None, ge=0.0)
    graded_values_usd: dict[str, float] = Field(default_factory=dict)
    selling_fee_pct: float = Field(default=0.1325, ge=0.0, le=0.5)
    personal_collection_hold: bool = False
    shipping_total_usd: float = Field(default=22.0, ge=0.0)
    batch_size: int = Field(default=1, ge=1, le=500)
    custom_fees: list[GraderTierFee] | None = None


class GraderRoiBreakdown(BaseModel):
    grader: str
    tier_name: str
    grading_fee_usd: float
    amortized_shipping_usd: float
    expected_graded_gross_usd: float
    net_if_graded_usd: float
    net_if_raw_usd: float
    grading_advantage_usd: float
    roi_on_cost_pct: float
    break_even_graded_value_usd: float


class RoiResponse(BaseModel):
    verdict: Literal["GRADE_IT", "BORDERLINE_GEM_OR_BUST", "KEEP_RAW", "INSUFFICIENT_COMPS"]
    headline: str
    recommended_grader: str | None = None
    recommended_tier: str | None = None
    best_grading_advantage_usd: float | None = None
    net_raw_usd: float | None = None
    breakdowns: list[GraderRoiBreakdown] = Field(default_factory=list)
    rationale: list[str] = Field(default_factory=list)


class TokenUpdateRequest(BaseModel):
    gemini_api_key: str | None = None
    gemini_model: str | None = None
    cardsight_api_key: str | None = None
    ximilar_api_key: str | None = None
    sportscardspro_api_token: str | None = None
    ebay_client_id: str | None = None
    ebay_client_secret: str | None = None
    psa_api_token: str | None = None
    local_vlm_base_url: str | None = None
    local_vlm_model: str | None = None


class ProviderStatus(BaseModel):
    id: str
    label: str
    category: str
    status: Literal["active_token", "active_free", "not_configured"]
    cost_tier: str
    masked_preview: str | None = None
    notes: str = ""


class BetaFeedbackRequest(BaseModel):
    """One beta-tester ground-truth sample (mirrors Android `BetaFeedbackRequest`)."""

    scan_id: str
    created_at: str = ""
    tester_id: str = "jason"
    device_model: str = ""
    android_version: str = ""
    app_version: str = "0.1.0"
    predicted_identity: CardIdentity = Field(default_factory=CardIdentity)
    final_identity: CardIdentity = Field(default_factory=CardIdentity)
    predicted_grade: int = 9
    predicted_subgrades: dict[str, float] = Field(default_factory=dict)
    known_slab_grader: str | None = None
    known_slab_grade: str | None = None
    known_subgrades: dict[str, float] = Field(default_factory=dict)
    crop_status: Literal["CLEAN", "CUT_OFF", "EXTRA_MAT"] = "CLEAN"
    defect_tags: list[str] = Field(default_factory=list)
    camera_meta: dict[str, Any] = Field(default_factory=dict)
    manual_comps: dict[str, float] = Field(default_factory=dict)
    predicted_verdict: str = "INSUFFICIENT_COMPS"
    verdict_agreement: Literal["AGREE", "TOO_HIGH", "TOO_LOW"] = "AGREE"
    notes: str = ""


class BetaFeedbackResponse(BaseModel):
    status: str = "recorded"
    scan_id: str
    identity_diff_fields: list[str] = Field(default_factory=list)
    total_samples: int = 0


class BetaSummaryResponse(BaseModel):
    total_samples: int = 0
    testers: dict[str, int] = Field(default_factory=dict)
    field_accuracy_pct: dict[str, float] = Field(default_factory=dict)
    crop_clean_rate_pct: float = 0.0
    graded_slab_count: int = 0
    grade_mae: float | None = None
    grade_within_one_pct: float | None = None
    verdict_agreement_pct: float = 0.0
