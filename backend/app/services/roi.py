"""Grading Expected Value (EV) & ROI decision engine (2026 tiers + probabilistic upcharges)."""

from __future__ import annotations

from app.models.schemas import (
    GraderRoiBreakdown,
    GraderTierFee,
    RoiRequest,
    RoiResponse,
)

EBAY_FIXED_ORDER_FEE_USD = 0.40
EBAY_HIGH_VALUE_THRESHOLD_USD = 7500.0
EBAY_ABOVE_THRESHOLD_FEE_PCT = 0.0235

DEFAULT_GRADER_FEES: list[GraderTierFee] = [
    GraderTierFee(grader="PSA", tier_name="Value", fee_usd=39.99, max_declared_value_usd=500.0),
    GraderTierFee(grader="PSA", tier_name="Standard", fee_usd=59.99, max_declared_value_usd=1000.0),
    GraderTierFee(grader="PSA", tier_name="Priority", fee_usd=79.99, max_declared_value_usd=1500.0),
    GraderTierFee(grader="PSA", tier_name="Express", fee_usd=149.00, max_declared_value_usd=2500.0),
    GraderTierFee(grader="PSA", tier_name="Super Express", fee_usd=349.00, max_declared_value_usd=5000.0),
    GraderTierFee(grader="SGC", tier_name="Standard", fee_usd=50.00, max_declared_value_usd=1500.0),
    GraderTierFee(grader="SGC", tier_name="Standard High", fee_usd=85.00, max_declared_value_usd=3500.0),
    GraderTierFee(grader="BGS", tier_name="Base", fee_usd=24.95, max_declared_value_usd=500.0),
    GraderTierFee(grader="BGS", tier_name="Standard", fee_usd=49.95, max_declared_value_usd=1000.0),
    GraderTierFee(grader="CGC", tier_name="Economy", fee_usd=20.00, max_declared_value_usd=1000.0),
    GraderTierFee(grader="TAG", tier_name="Value", fee_usd=29.95, max_declared_value_usd=None),
]

_LIQUIDITY_FACTORS: dict[str, float] = {
    "PSA": 1.00,
    "BGS": 0.94,
    "SGC": 0.90,
    "TAG": 0.88,
    "CGC": 0.85,
}


def compute_ebay_selling_fee(
    gross_usd: float,
    selling_fee_pct: float,
    personal_collection_hold: bool = False,
) -> float:
    """Compute eBay 2026 trading-card selling fee (13.25% up to $7,500, 2.35% above + $0.40/order).

    Returns 0.0 when personal_collection_hold=True, gross_usd <= 0, or selling_fee_pct <= 0.
    """
    if personal_collection_hold or gross_usd <= 0.0 or selling_fee_pct <= 0.0:
        return 0.0
    base_portion = min(gross_usd, EBAY_HIGH_VALUE_THRESHOLD_USD)
    excess_portion = max(0.0, gross_usd - EBAY_HIGH_VALUE_THRESHOLD_USD)
    marginal_pct = min(selling_fee_pct, EBAY_ABOVE_THRESHOLD_FEE_PCT)
    variable_fee = base_portion * selling_fee_pct + excess_portion * marginal_pct
    return round(variable_fee + EBAY_FIXED_ORDER_FEE_USD, 4)


def compute_net_proceeds(
    gross_usd: float,
    selling_fee_pct: float,
    personal_collection_hold: bool = False,
) -> float:
    """Gross sale price minus eBay tiered percentage + $0.40 order fee (0 when PC hold)."""
    fee = compute_ebay_selling_fee(gross_usd, selling_fee_pct, personal_collection_hold)
    return max(0.0, gross_usd - fee)


def tier_fee_for_outcome(
    tier: GraderTierFee,
    outcome_value_usd: float,
    all_fees: list[GraderTierFee],
) -> float:
    """Compute post-grade fee for one grade outcome, accounting for MDV upcharges.

    TAG (and any tier with max_declared_value_usd=None) carries zero declared-value upcharges.
    """
    if tier.grader == "TAG" or tier.max_declared_value_usd is None:
        return tier.fee_usd
    if outcome_value_usd <= tier.max_declared_value_usd:
        return tier.fee_usd

    same_grader = [
        t for t in all_fees if t.grader == tier.grader and t.fee_usd >= tier.fee_usd
    ]
    covering = [
        t
        for t in same_grader
        if t.max_declared_value_usd is None or t.max_declared_value_usd >= outcome_value_usd
    ]
    if covering:
        return min(covering, key=lambda t: t.fee_usd).fee_usd

    # Outcome exceeds even the highest listed tier for this grader -> apply highest available tier fee
    return max(same_grader, key=lambda t: t.fee_usd).fee_usd


def compute_expected_grading_fee(
    tier: GraderTierFee,
    probs: dict[str, float],
    grade_values: dict[str, float],
    liquidity_factor: float,
    all_fees: list[GraderTierFee],
) -> float:
    """Compute outcome-weighted expected grading fee across {PSA_10, PSA_9, PSA_8, PSA_7_OR_LESS}."""
    expected_fee = 0.0
    for bucket, prob in probs.items():
        if prob <= 0.0:
            continue
        outcome_val = grade_values.get(bucket, 0.0) * liquidity_factor
        expected_fee += prob * tier_fee_for_outcome(tier, outcome_val, all_fees)
    return round(expected_fee, 2)


def _normalize_probabilities(raw_probs: dict[str, float]) -> dict[str, float]:
    keys = ("PSA_10", "PSA_9", "PSA_8", "PSA_7_OR_LESS")
    cleaned = {k: max(0.0, float(raw_probs.get(k, 0.0))) for k in keys}
    total = sum(cleaned.values())
    if total <= 0.0:
        return {"PSA_10": 0.15, "PSA_9": 0.55, "PSA_8": 0.25, "PSA_7_OR_LESS": 0.05}
    return {k: v / total for k, v in cleaned.items()}


def _estimate_grade_values(
    raw_value: float | None,
    graded_values: dict[str, float],
) -> tuple[dict[str, float], list[str]]:
    """Fill missing lower-grade values conservatively from available comps."""
    notes: list[str] = []
    values: dict[str, float] = {}

    v10 = graded_values.get("PSA_10")
    v9 = graded_values.get("PSA_9")
    v8 = graded_values.get("PSA_8")
    v7 = graded_values.get("PSA_7_OR_LESS")

    if v9 is None and v10 is not None and raw_value is not None:
        v9 = round(max(raw_value * 1.05, v10 * 0.42), 2)
        notes.append("PSA 9 comp missing; estimated conservatively from PSA 10 & Raw values.")
    elif v9 is None and raw_value is not None:
        v9 = round(raw_value * 1.15, 2)

    if v10 is None and v9 is not None:
        v10 = round(v9 * 2.2, 2)
        notes.append("PSA 10 comp missing; estimated from PSA 9 multiplier.")

    if v8 is None:
        if raw_value is not None:
            v8 = round(raw_value * 0.85, 2)
        elif v9 is not None:
            v8 = round(v9 * 0.60, 2)

    if v7 is None:
        if raw_value is not None:
            v7 = round(raw_value * 0.55, 2)
        elif v8 is not None:
            v7 = round(v8 * 0.65, 2)

    values["PSA_10"] = float(v10 or 0.0)
    values["PSA_9"] = float(v9 or 0.0)
    values["PSA_8"] = float(v8 or 0.0)
    values["PSA_7_OR_LESS"] = float(v7 or 0.0)
    return values, notes


def evaluate_roi(request: RoiRequest) -> RoiResponse:
    """Compute expected value across 2026 grading tiers with probabilistic upcharges & eBay fees."""
    has_any_graded = any(v > 0 for v in request.graded_values_usd.values())
    if request.raw_value_usd is None or not has_any_graded:
        return RoiResponse(
            verdict="INSUFFICIENT_COMPS",
            headline="Add Raw + at least one Graded sold comp to evaluate grading ROI.",
            rationale=[
                "Missing Raw sold median or Graded sold comps.",
                "Use 130point / eBay Sold links or enter recent sold comps manually in the Comps section.",
            ],
        )

    probs = _normalize_probabilities(request.grade_probabilities)
    grade_values, notes = _estimate_grade_values(request.raw_value_usd, request.graded_values_usd)

    effective_sell_fee = 0.0 if request.personal_collection_hold else request.selling_fee_pct
    net_raw = round(
        compute_net_proceeds(request.raw_value_usd, request.selling_fee_pct, request.personal_collection_hold),
        2,
    )
    amortized_shipping = round(request.shipping_total_usd / max(1, request.batch_size), 2)

    expected_gross = round(
        sum(probs[k] * grade_values[k] for k in probs),
        2,
    )

    fees = request.custom_fees if request.custom_fees else DEFAULT_GRADER_FEES
    breakdowns: list[GraderRoiBreakdown] = []
    upcharge_by_key: dict[tuple[str, str], float] = {}

    for tier in fees:
        liquidity_factor = _LIQUIDITY_FACTORS.get(tier.grader, 0.90)
        adjusted_gross = round(expected_gross * liquidity_factor, 2)

        # Skip lower tiers only when BOTH expected gross AND PSA 9 value already exceed MDV
        # (so cards that only upcharge on a 10 still get exact probabilistic upcharge EV!).
        if (
            tier.grader != "TAG"
            and tier.max_declared_value_usd is not None
            and adjusted_gross > tier.max_declared_value_usd * 1.15
            and (grade_values["PSA_9"] * liquidity_factor) > tier.max_declared_value_usd
            and any(
                other.grader == tier.grader
                and (other.max_declared_value_usd is None or other.max_declared_value_usd >= adjusted_gross)
                for other in fees
            )
        ):
            continue

        expected_grading_fee = compute_expected_grading_fee(
            tier=tier,
            probs=probs,
            grade_values=grade_values,
            liquidity_factor=liquidity_factor,
            all_fees=fees,
        )
        expected_upcharge = round(max(0.0, expected_grading_fee - tier.fee_usd), 2)
        upcharge_by_key[(tier.grader, tier.tier_name)] = expected_upcharge

        total_grading_cost = expected_grading_fee + amortized_shipping

        # Compute outcome-weighted net proceeds after tiered eBay percentage + $0.40 fixed fee
        expected_net_before_grading = sum(
            probs[k]
            * compute_net_proceeds(
                grade_values[k] * liquidity_factor,
                request.selling_fee_pct,
                request.personal_collection_hold,
            )
            for k in probs
        )
        net_if_graded = round(expected_net_before_grading - total_grading_cost, 2)
        advantage = round(net_if_graded - net_raw, 2)
        roi_pct = round((advantage / total_grading_cost) * 100.0, 1) if total_grading_cost > 0 else 0.0

        fixed_fee = 0.0 if (request.personal_collection_hold or effective_sell_fee <= 0.0) else EBAY_FIXED_ORDER_FEE_USD
        denom = max(0.01, 1.0 - effective_sell_fee)
        break_even = round((net_raw + total_grading_cost + fixed_fee) / denom, 2)

        breakdowns.append(
            GraderRoiBreakdown(
                grader=tier.grader,
                tier_name=tier.tier_name,
                grading_fee_usd=expected_grading_fee,
                amortized_shipping_usd=amortized_shipping,
                expected_graded_gross_usd=adjusted_gross,
                net_if_graded_usd=net_if_graded,
                net_if_raw_usd=net_raw,
                grading_advantage_usd=advantage,
                roi_on_cost_pct=roi_pct,
                break_even_graded_value_usd=break_even,
            )
        )

    breakdowns.sort(key=lambda b: b.grading_advantage_usd, reverse=True)
    best = breakdowns[0]

    # Check if grading is purely a Gem-or-Bust gamble (only PSA 10 clears break-even)
    v10 = grade_values["PSA_10"]
    v9 = grade_values["PSA_9"]
    best_liq = _LIQUIDITY_FACTORS.get(best.grader, 0.90)
    net_9_best = round(
        compute_net_proceeds(v9 * best_liq, request.selling_fee_pct, request.personal_collection_hold)
        - (best.grading_fee_usd + amortized_shipping),
        2,
    )
    net_10_best = round(
        compute_net_proceeds(v10 * best_liq, request.selling_fee_pct, request.personal_collection_hold)
        - (best.grading_fee_usd + amortized_shipping),
        2,
    )

    fee_desc = (
        "0.00% selling fee (PC hold)"
        if request.personal_collection_hold
        else f"{effective_sell_fee * 100:.2f}% + ${EBAY_FIXED_ORDER_FEE_USD:.2f} eBay fee"
    )
    rationale = [
        f"Raw net baseline: ${net_raw:.2f} (after {fee_desc}).",
        f"Expected graded gross: ${best.expected_graded_gross_usd:.2f} "
        f"(PSA 10 @ ${v10:.0f} [{probs['PSA_10']*100:.0f}%], PSA 9 @ ${v9:.0f} [{probs['PSA_9']*100:.0f}%]).",
        f"Best option ({best.grader} {best.tier_name} @ ${best.grading_fee_usd:.2f} + ${amortized_shipping:.2f} ship): "
        f"net EV ${best.net_if_graded_usd:.2f} ({best.grading_advantage_usd:+.2f} vs raw).",
    ]
    best_upcharge = upcharge_by_key.get((best.grader, best.tier_name), 0.0)
    if best_upcharge > 0.0:
        rationale.append(
            f"Includes ${best_upcharge:.2f} outcome-weighted expected post-grade MDV upcharge."
        )
    rationale.extend(notes)

    if best.grading_advantage_usd >= 15.0 and net_9_best >= net_raw - 5.0:
        verdict = "GRADE_IT"
        headline = f"Worth Grading ({best.grader} {best.tier_name}): {best.grading_advantage_usd:+.2f} EV vs Raw"
    elif best.grading_advantage_usd > -5.0 and net_10_best > net_raw + 20.0 and net_9_best < net_raw:
        verdict = "BORDERLINE_GEM_OR_BUST"
        headline = f"Gem-or-Bust Borderline: +EV at 10, loses ${abs(net_raw - net_9_best):.2f} at PSA 9"
        rationale.append("Only submit if corners, edges, and surface pass strict 10x loupe inspection.")
    elif best.grading_advantage_usd >= 5.0:
        verdict = "GRADE_IT"
        headline = f"Modest +EV to Grade ({best.grader} {best.tier_name}): {best.grading_advantage_usd:+.2f} EV"
    else:
        verdict = "KEEP_RAW"
        headline = f"Keep Raw: Grading costs reduce EV by ${abs(best.grading_advantage_usd):.2f}"
        if request.batch_size == 1 and amortized_shipping > 5.0:
            rationale.append("Tip: Batching 10+ cards lowers per-card insured shipping and can flip borderline cards.")

    return RoiResponse(
        verdict=verdict,
        headline=headline,
        recommended_grader=best.grader,
        recommended_tier=best.tier_name,
        best_grading_advantage_usd=best.grading_advantage_usd,
        net_raw_usd=net_raw,
        breakdowns=breakdowns,
        rationale=rationale,
    )
