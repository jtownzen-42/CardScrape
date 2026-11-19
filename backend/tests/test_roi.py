"""Tests for 2026 grading EV, probabilistic upcharges, TAG zero-upcharge, and eBay fees."""

from __future__ import annotations

import pytest

from app.models.schemas import GraderTierFee, RoiRequest
from app.services.roi import (
    DEFAULT_GRADER_FEES,
    compute_ebay_selling_fee,
    compute_expected_grading_fee,
    evaluate_roi,
)


def test_default_2026_grader_fees_include_tag_and_updated_tiers() -> None:
    by_key = {(t.grader, t.tier_name): t for t in DEFAULT_GRADER_FEES}
    assert by_key[("PSA", "Value")].fee_usd == 39.99
    assert by_key[("PSA", "Value")].max_declared_value_usd == 500.0
    assert by_key[("PSA", "Standard")].fee_usd == 59.99
    assert by_key[("PSA", "Standard")].max_declared_value_usd == 1000.0
    assert by_key[("PSA", "Priority")].fee_usd == 79.99
    assert by_key[("PSA", "Priority")].max_declared_value_usd == 1500.0
    assert by_key[("PSA", "Express")].fee_usd == 149.00
    assert by_key[("PSA", "Express")].max_declared_value_usd == 2500.0
    assert by_key[("SGC", "Standard")].fee_usd == 50.00
    assert by_key[("SGC", "Standard")].max_declared_value_usd == 1500.0
    assert by_key[("BGS", "Base")].fee_usd == 24.95
    assert by_key[("BGS", "Standard")].fee_usd == 49.95
    assert by_key[("CGC", "Economy")].fee_usd == 20.00
    assert by_key[("CGC", "Economy")].max_declared_value_usd == 1000.0
    assert by_key[("TAG", "Value")].fee_usd == 29.95
    assert by_key[("TAG", "Value")].max_declared_value_usd is None


def test_ebay_2026_fee_formula_fixed_fee_high_value_and_pc_hold() -> None:
    # Standard order: 13.25% + $0.40
    assert compute_ebay_selling_fee(100.0, 0.1325, personal_collection_hold=False) == pytest.approx(13.65, abs=1e-4)
    # High-value order above $7,500: 13.25% on first $7,500 + 2.35% on excess + $0.40
    expected_high = 7500.0 * 0.1325 + 2500.0 * 0.0235 + 0.40
    assert compute_ebay_selling_fee(10000.0, 0.1325, personal_collection_hold=False) == pytest.approx(
        expected_high, abs=1e-4
    )
    # Personal collection hold: zero fee
    assert compute_ebay_selling_fee(1000.0, 0.1325, personal_collection_hold=True) == 0.0


def test_probabilistic_upcharge_ev_psa_vs_tag_zero_upcharge() -> None:
    psa_value = next(t for t in DEFAULT_GRADER_FEES if t.grader == "PSA" and t.tier_name == "Value")
    tag_value = next(t for t in DEFAULT_GRADER_FEES if t.grader == "TAG" and t.tier_name == "Value")

    probs = {"PSA_10": 0.50, "PSA_9": 0.50, "PSA_8": 0.0, "PSA_7_OR_LESS": 0.0}
    grade_vals = {"PSA_10": 850.0, "PSA_9": 200.0, "PSA_8": 100.0, "PSA_7_OR_LESS": 50.0}

    # PSA Value ($39.99, $500 MDV) upcharges to Standard ($59.99) on the 50% PSA 10 outcome
    expected_psa_fee = compute_expected_grading_fee(
        psa_value, probs, grade_vals, liquidity_factor=1.0, all_fees=DEFAULT_GRADER_FEES
    )
    assert expected_psa_fee == pytest.approx(0.50 * 59.99 + 0.50 * 39.99, abs=0.01)

    # TAG Value ($29.95, zero upcharges) remains strictly flat regardless of outcome value
    expected_tag_fee = compute_expected_grading_fee(
        tag_value, probs, {"PSA_10": 5000.0, "PSA_9": 1500.0, "PSA_8": 500.0, "PSA_7_OR_LESS": 200.0},
        liquidity_factor=0.88,
        all_fees=DEFAULT_GRADER_FEES,
    )
    assert expected_tag_fee == 29.95

    resp = evaluate_roi(
        RoiRequest(
            grade_probabilities=probs,
            raw_value_usd=150.0,
            graded_values_usd={"PSA_10": 850.0, "PSA_9": 200.0, "PSA_8": 100.0},
            selling_fee_pct=0.1325,
            shipping_total_usd=20.0,
            batch_size=1,
        )
    )
    psa_val_row = next(b for b in resp.breakdowns if b.grader == "PSA" and b.tier_name == "Value")
    tag_val_row = next(b for b in resp.breakdowns if b.grader == "TAG" and b.tier_name == "Value")
    assert psa_val_row.grading_fee_usd == pytest.approx(49.99, abs=0.01)
    assert tag_val_row.grading_fee_usd == 29.95


def test_strong_positive_ev_grade_it() -> None:
    resp = evaluate_roi(
        RoiRequest(
            grade_probabilities={"PSA_10": 0.60, "PSA_9": 0.35, "PSA_8": 0.05, "PSA_7_OR_LESS": 0.0},
            raw_value_usd=80.0,
            graded_values_usd={"PSA_10": 420.0, "PSA_9": 150.0, "PSA_8": 75.0},
            selling_fee_pct=0.1325,
            shipping_total_usd=20.0,
            batch_size=1,
        )
    )
    assert resp.verdict == "GRADE_IT"
    assert resp.best_grading_advantage_usd is not None and resp.best_grading_advantage_usd > 100.0
    assert resp.recommended_grader in {"PSA", "SGC", "CGC", "BGS", "TAG"}


def test_gem_or_bust_borderline() -> None:
    resp = evaluate_roi(
        RoiRequest(
            grade_probabilities={"PSA_10": 0.40, "PSA_9": 0.50, "PSA_8": 0.10, "PSA_7_OR_LESS": 0.0},
            raw_value_usd=50.0,
            graded_values_usd={"PSA_10": 220.0, "PSA_9": 48.0, "PSA_8": 25.0},
            selling_fee_pct=0.1325,
            shipping_total_usd=20.0,
            batch_size=1,
        )
    )
    assert resp.verdict == "BORDERLINE_GEM_OR_BUST"


def test_keep_raw_when_grading_costs_exceed_upside() -> None:
    resp = evaluate_roi(
        RoiRequest(
            grade_probabilities={"PSA_10": 0.20, "PSA_9": 0.60, "PSA_8": 0.20, "PSA_7_OR_LESS": 0.0},
            raw_value_usd=8.0,
            graded_values_usd={"PSA_10": 35.0, "PSA_9": 12.0, "PSA_8": 6.0},
            selling_fee_pct=0.1325,
            shipping_total_usd=22.0,
            batch_size=1,
        )
    )
    assert resp.verdict == "KEEP_RAW"
    assert resp.best_grading_advantage_usd is not None and resp.best_grading_advantage_usd < 0


def test_personal_collection_hold_removes_selling_fee_and_fixed_fee() -> None:
    base_req = RoiRequest(
        grade_probabilities={"PSA_10": 0.50, "PSA_9": 0.45, "PSA_8": 0.05, "PSA_7_OR_LESS": 0.0},
        raw_value_usd=60.0,
        graded_values_usd={"PSA_10": 220.0, "PSA_9": 95.0, "PSA_8": 50.0},
        selling_fee_pct=0.1325,
        personal_collection_hold=False,
    )
    hold_req = base_req.model_copy(update={"personal_collection_hold": True})
    res_sell = evaluate_roi(base_req)
    res_hold = evaluate_roi(hold_req)
    assert res_hold.net_raw_usd == 60.0
    # Non-PC raw net subtracts 13.25% + $0.40 = $8.35 -> $51.65
    assert res_sell.net_raw_usd == pytest.approx(51.65, abs=0.01)
    assert (res_hold.best_grading_advantage_usd or 0) > (res_sell.best_grading_advantage_usd or 0)


def test_custom_tag_tier_supported_in_schema() -> None:
    tag_fee = GraderTierFee(grader="TAG", tier_name="Standard", fee_usd=59.95, max_declared_value_usd=None)
    resp = evaluate_roi(
        RoiRequest(
            grade_probabilities={"PSA_10": 0.70, "PSA_9": 0.30},
            raw_value_usd=100.0,
            graded_values_usd={"PSA_10": 600.0, "PSA_9": 180.0},
            custom_fees=[tag_fee],
        )
    )
    assert resp.recommended_grader == "TAG"
    assert resp.breakdowns[0].grading_fee_usd == 59.95


def test_insufficient_comps() -> None:
    resp = evaluate_roi(
        RoiRequest(
            grade_probabilities={"PSA_10": 0.5, "PSA_9": 0.5},
            raw_value_usd=None,
            graded_values_usd={},
        )
    )
    assert resp.verdict == "INSUFFICIENT_COMPS"
