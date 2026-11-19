"""Grading Expected Value (EV) & ROI decision engine."""

from __future__ import annotations

from app.models.schemas import (
    GraderRoiBreakdown,
    GraderTierFee,
    RoiRequest,
    RoiResponse,
)

DEFAULT_GRADER_FEES: list[GraderTierFee] = [
    GraderTierFee(grader="PSA", tier_name="Value", fee_usd=39.99, max_declared_value_usd=500.0),
    GraderTierFee(grader="PSA", tier_name="Standard", fee_usd=59.99, max_declared_value_usd=1000.0),
    GraderTierFee(grader="PSA", tier_name="Priority", fee_usd=79.99, max_declared_value_usd=1500.0),
    GraderTierFee(grader="SGC", tier_name="Standard", fee_usd=50.00, max_declared_value_usd=1500.0),
    GraderTierFee(grader="CGC", tier_name="Economy", fee_usd=15.00, max_declared_value_usd=500.0),
    GraderTierFee(grader="BGS", tier_name="Standard", fee_usd=35.00, max_declared_value_usd=1000.0),
]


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
    """Compute expected value across grading tiers and classify grading verdict."""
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
    net_raw = round(request.raw_value_usd * (1.0 - effective_sell_fee), 2)
    amortized_shipping = round(request.shipping_total_usd / max(1, request.batch_size), 2)

    expected_gross = round(
        sum(probs[k] * grade_values[k] for k in probs),
        2,
    )

    fees = request.custom_fees if request.custom_fees else DEFAULT_GRADER_FEES
    breakdowns: list[GraderRoiBreakdown] = []

    for tier in fees:
        # Skip tiers whose declared value cap is far below expected PSA 10 value if a higher tier exists
        if (
            tier.max_declared_value_usd is not None
            and expected_gross > tier.max_declared_value_usd * 1.15
            and any(
                other.grader == tier.grader
                and (other.max_declared_value_usd is None or other.max_declared_value_usd >= expected_gross)
                for other in fees
            )
        ):
            continue

        total_grading_cost = tier.fee_usd + amortized_shipping
        # Apply a subtle market-liquidity multiplier for non-PSA slabs when using PSA comp baseline
        liquidity_factor = {
            "PSA": 1.00,
            "BGS": 0.94,
            "SGC": 0.90,
            "CGC": 0.85,
        }.get(tier.grader, 0.90)

        adjusted_gross = round(expected_gross * liquidity_factor, 2)
        net_if_graded = round(adjusted_gross * (1.0 - effective_sell_fee) - total_grading_cost, 2)
        advantage = round(net_if_graded - net_raw, 2)
        roi_pct = round((advantage / total_grading_cost) * 100.0, 1) if total_grading_cost > 0 else 0.0
        denom = max(0.01, 1.0 - effective_sell_fee)
        break_even = round((request.raw_value_usd + (total_grading_cost / denom)), 2)

        breakdowns.append(
            GraderRoiBreakdown(
                grader=tier.grader,
                tier_name=tier.tier_name,
                grading_fee_usd=round(tier.fee_usd, 2),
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
    net_9_best = round(v9 * (1.0 - effective_sell_fee) - (best.grading_fee_usd + amortized_shipping), 2)
    net_10_best = round(v10 * (1.0 - effective_sell_fee) - (best.grading_fee_usd + amortized_shipping), 2)

    rationale = [
        f"Raw net baseline: ${net_raw:.2f} (after {effective_sell_fee * 100:.2f}% selling fee).",
        f"Expected graded gross: ${best.expected_graded_gross_usd:.2f} "
        f"(PSA 10 @ ${v10:.0f} [{probs['PSA_10']*100:.0f}%], PSA 9 @ ${v9:.0f} [{probs['PSA_9']*100:.0f}%]).",
        f"Best option ({best.grader} {best.tier_name} @ ${best.grading_fee_usd:.2f} + ${amortized_shipping:.2f} ship): "
        f"net EV ${best.net_if_graded_usd:.2f} ({best.grading_advantage_usd:+.2f} vs raw).",
    ]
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
