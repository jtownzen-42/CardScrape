"""Tests for 2026 deterministic centering ceilings, BGS anchor rule, TAG, and grade probabilities."""

from __future__ import annotations

import pytest

from app.models.schemas import CenteringInput, DefectInputs, GradeEstimateRequest
from app.services.centering import (
    bgs_centering_ceiling,
    bgs_overall_grade,
    bgs_overall_label,
    cgc_centering_ceiling,
    estimate_grade,
    psa_centering_ceiling,
    sgc_centering_ceiling,
    tag_centering_ceiling,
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


def test_sgc_2026_tightened_ceilings() -> None:
    # SGC 10 Pristine requires <= 50.5/49.5 F&B
    assert sgc_centering_ceiling(50.0, 50.5, has_back=True) == "SGC 10 (Pristine)"
    assert sgc_centering_ceiling(52.0, 50.0, has_back=True) == "SGC 10 (Gem Mint)"
    # SGC 10 Gem Mint requires <= 55/45 F&B
    assert sgc_centering_ceiling(55.0, 55.0, has_back=True) == "SGC 10 (Gem Mint)"
    # 65/35 back is NO LONGER SGC 10 Gem Mint
    assert sgc_centering_ceiling(55.0, 65.0, has_back=True) == "SGC 9.5 (Mint+)"
    assert sgc_centering_ceiling(58.0, 55.0, has_back=True) == "SGC 9.0 (Mint)"


def test_bgs_2026_tightened_ceilings_and_anchor_rule() -> None:
    # BGS 10 Black Label <= 50.5 F & <= 55 B; BGS 9.5 <= 55/45 F & <= 60/40 B
    assert "Black Label" in bgs_centering_ceiling(50.0, 50.0, has_back=True)
    assert "9.5" in bgs_centering_ceiling(54.0, 60.0, has_back=True)
    assert "9.5" in bgs_centering_ceiling(55.0, 60.0, has_back=True)
    # 58/42 front or 65/35 back is NO LONGER BGS 9.5
    assert "9.0" in bgs_centering_ceiling(58.0, 60.0, has_back=True)
    assert "9.0" in bgs_centering_ceiling(55.0, 65.0, has_back=True)

    # BGS lowest-subgrade +0.5 anchor rule
    assert bgs_overall_grade(10.0, 10.0, 10.0, 10.0) == 10.0
    assert bgs_overall_label(10.0, 10.0, 10.0, 10.0) == "BGS 10 (Black Label)"
    assert bgs_overall_grade(10.0, 10.0, 10.0, 9.5) == 10.0
    assert bgs_overall_label(10.0, 10.0, 10.0, 9.5) == "BGS 10 (Pristine)"
    assert bgs_overall_grade(10.0, 10.0, 9.5, 9.5) == 9.5
    assert bgs_overall_grade(9.5, 9.5, 9.5, 9.0) == 9.5
    assert bgs_overall_grade(9.5, 9.5, 9.0, 9.0) == 9.0
    # Lowest subgrade 8.5 caps overall at 9.0 even with three 10s
    assert bgs_overall_grade(10.0, 10.0, 10.0, 8.5) == 9.0
    assert bgs_overall_grade(10.0, 10.0, 9.5, 8.0) == 8.5


def test_cgc_and_tag_2026_ceilings() -> None:
    # CGC 10 Pristine <= 50.5 F; CGC 10 Gem Mint <= 55/45 F
    assert "Pristine" in cgc_centering_ceiling(50.5, 70.0, has_back=True)
    assert "Gem Mint" in cgc_centering_ceiling(55.0, 70.0, has_back=True)
    # 58/42 front is NO LONGER CGC 10 Gem Mint
    assert "9.5" in cgc_centering_ceiling(58.0, 70.0, has_back=True)

    # TAG: 51/49 10P, 55/45 10 GM
    assert tag_centering_ceiling(51.0, 54.5, has_back=True) == "TAG 10 (Pristine)"
    assert tag_centering_ceiling(55.0, 70.0, has_back=True) == "TAG 10 (Gem Mint)"
    assert tag_centering_ceiling(56.0, 50.0, has_back=True) == "TAG 9 (Mint)"
    assert tag_centering_ceiling(51.0, 60.0, has_back=True) == "TAG 10 (Gem Mint)"


def test_grade_probabilities_sum_to_one_and_include_tag_ceiling() -> None:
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
    assert "TAG" in resp.centering_summary.ceilings
    assert resp.centering_summary.ceilings["TAG"] == "TAG 10 (Gem Mint)"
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
    assert any("BGS lowest-subgrade +0.5 anchor" in note for note in resp.notes)
    assert pytest.approx(sum(resp.grade_probabilities.values()), abs=1e-4) == 1.0
