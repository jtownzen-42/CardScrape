"""Tests for grading Expected Value (EV) and ROI verdict engine."""

from __future__ import annotations

from app.models.schemas import RoiRequest
from app.services.roi import evaluate_roi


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
    assert resp.recommended_grader in {"PSA", "SGC", "CGC", "BGS"}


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


def test_personal_collection_hold_removes_selling_fee() -> None:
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
    assert (res_hold.best_grading_advantage_usd or 0) > (res_sell.best_grading_advantage_usd or 0)


def test_insufficient_comps() -> None:
    resp = evaluate_roi(
        RoiRequest(
            grade_probabilities={"PSA_10": 0.5, "PSA_9": 0.5},
            raw_value_usd=None,
            graded_values_usd={},
        )
    )
    assert resp.verdict == "INSUFFICIENT_COMPS"
