"""Tests for deterministic centering ceilings and grade probability calculations."""

from __future__ import annotations

import pytest

from app.models.schemas import CenteringInput, DefectInputs, GradeEstimateRequest
from app.services.centering import (
    bgs_centering_ceiling,
    cgc_centering_ceiling,
    estimate_grade,
    psa_centering_ceiling,
    sgc_centering_ceiling,
)


def test_psa_centering_boundaries() -> None:
    # Exact 55/45 front + 75/25 back passes PSA 10
    assert psa_centering_ceiling(55.0, 75.0, has_back=True) == 10
    # 56/44 front drops ceiling to PSA 9
    assert psa_centering_ceiling(56.0, 50.0, has_back=True) == 9
    # 60/40 front still qualifies for PSA 9
    assert psa_centering_ceiling(60.0, 85.0, has_back=True) == 9
    # Back worse than 75/25 caps at PSA 9 even with 50/50 front
    assert psa_centering_ceiling(50.0, 80.0, has_back=True) == 9
    # 65/35 drops to PSA 8
    assert psa_centering_ceiling(65.0, 70.0, has_back=True) == 8


def test_bgs_cgc_sgc_ceilings() -> None:
    assert "Black Label" in bgs_centering_ceiling(50.0, 50.0, has_back=True)
    assert "9.5" in bgs_centering_ceiling(54.0, 60.0, has_back=True)
    assert "Pristine" in cgc_centering_ceiling(55.0, 70.0, has_back=True)
    assert "Gem Mint" in cgc_centering_ceiling(58.0, 70.0, has_back=True)
    assert "Pristine" in sgc_centering_ceiling(52.0, 65.0, has_back=True)
    assert "Gem Mint" in sgc_centering_ceiling(55.0, 65.0, has_back=True)


def test_grade_probabilities_sum_to_one_and_confidence() -> None:
    req = GradeEstimateRequest(
        centering=CenteringInput(
            front_left_pct=52.0,
            front_top_pct=53.0,
            back_left_pct=60.0,
            back_top_pct=55.0,
            has_back_measurement=True,
        ),
        defects=DefectInputs(
            corners_score=9.5,
            edges_score=9.5,
            surface_score=9.5,
            has_raking_light=True,
        ),
    )
    resp = estimate_grade(req)
    assert resp.confidence == "HIGH"
    assert resp.projected_psa_grade == 10
    assert pytest.approx(sum(resp.grade_probabilities.values()), abs=1e-4) == 1.0


def test_poor_corners_cap_grade_even_with_50_50_centering() -> None:
    req = GradeEstimateRequest(
        centering=CenteringInput(
            front_left_pct=50.0,
            front_top_pct=50.0,
            back_left_pct=50.0,
            back_top_pct=50.0,
            has_back_measurement=True,
        ),
        defects=DefectInputs(
            corners_score=7.5,
            edges_score=9.0,
            surface_score=9.0,
            has_raking_light=False,
        ),
    )
    resp = estimate_grade(req)
    assert resp.projected_psa_grade <= 8
    assert resp.confidence == "MEDIUM"
    assert pytest.approx(sum(resp.grade_probabilities.values()), abs=1e-4) == 1.0
