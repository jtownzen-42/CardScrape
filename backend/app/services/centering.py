"""Deterministic sports card centering and pre-grade probability calculator."""

from __future__ import annotations

from app.models.schemas import (
    CenteringInput,
    CenteringSummary,
    DefectInputs,
    GradeEstimateRequest,
    GradeEstimateResponse,
)

PSA_LABELS = {
    10: "PSA 10 (Gem Mint)",
    9: "PSA 9 (Mint)",
    8: "PSA 8 (NM-MT)",
    7: "PSA 7 (NM)",
    6: "PSA 6 (EX-MT)",
    5: "PSA 5 or Lower",
}


def major_pct(side_pct: float) -> float:
    """Return the larger side of a border split (e.g. 42.0 -> 58.0)."""
    clamped = max(5.0, min(95.0, side_pct))
    return round(max(clamped, 100.0 - clamped), 1)


def format_split(side_pct: float) -> str:
    """Format a border split as 'Major/Minor' (e.g., '55/45' or '56/44')."""
    clamped = max(5.0, min(95.0, side_pct))
    other = 100.0 - clamped
    major = round(max(clamped, other), 1)
    minor = round(100.0 - major, 1)
    if major.is_integer() and minor.is_integer():
        return f"{int(major)}/{int(minor)}"
    return f"{major:.1f}/{minor:.1f}"


def psa_centering_ceiling(front_worst: float, back_worst: float, has_back: bool = True) -> int:
    """Compute maximum PSA grade permitted by 2026 centering tolerances (55/45 F, 75/25 B for 10)."""
    effective_back = back_worst if has_back else 50.0
    if front_worst <= 55.0 and effective_back <= 75.0:
        return 10
    if front_worst <= 60.0 and effective_back <= 90.0:
        return 9
    if front_worst <= 65.0 and effective_back <= 90.0:
        return 8
    if front_worst <= 70.0:
        return 7
    if front_worst <= 75.0:
        return 6
    return 5


def bgs_centering_ceiling(front_worst: float, back_worst: float, has_back: bool = True) -> str:
    """Compute BGS centering subgrade ceiling under 2026 rules (55/45 F & 60/40 B for 9.5)."""
    effective_back = back_worst if has_back else 50.0
    if front_worst <= 50.5 and effective_back <= 55.0:
        return "BGS 10 (Black Label)"
    if front_worst <= 52.0 and effective_back <= 55.0:
        return "BGS 10 (Pristine)"
    if front_worst <= 55.0 and effective_back <= 60.0:
        return "BGS 9.5 (Gem Mint)"
    if front_worst <= 60.0 and effective_back <= 70.0:
        return "BGS 9.0 (Mint)"
    if front_worst <= 65.0 and effective_back <= 75.0:
        return "BGS 8.5 (NM-MT+)"
    if front_worst <= 70.0:
        return "BGS 8.0 (NM-MT)"
    return "BGS <=7.5"


def _snap_half_grade(score: float) -> float:
    clamped = max(1.0, min(10.0, float(score)))
    return round(clamped * 2.0) / 2.0


def bgs_overall_grade(
    centering: float,
    corners: float,
    edges: float,
    surface: float,
) -> float:
    """Apply BGS 4-subgrade formula with the lowest-subgrade +0.5 anchor rule.

    Official BGS rule: the final grade can NEVER exceed the lowest subgrade by more than +0.5
    (e.g., 10/10/10/8.5 -> 9.0; cannot hit 9.5 if any subgrade < 9.0; quad 10s -> 10.0 Black Label;
    three 10s + one 9.5 -> 10.0 Gold Pristine; two 10s + two 9.5s -> 9.5).
    """
    subs = [
        _snap_half_grade(centering),
        _snap_half_grade(corners),
        _snap_half_grade(edges),
        _snap_half_grade(surface),
    ]
    min_sub = min(subs)
    avg = sum(subs) / 4.0
    # +0.5 bump requires average >= min_sub + 0.375 (e.g. 3 subs >= min+0.5 or 2 subs >= min+1.0)
    if (avg - min_sub) >= 0.375:
        return min(10.0, round(min_sub + 0.5, 1))
    return round(min_sub, 1)


def bgs_overall_label(
    centering: float,
    corners: float,
    edges: float,
    surface: float,
) -> str:
    """Return human-readable BGS overall label enforcing the lowest-subgrade +0.5 anchor rule."""
    subs = [
        _snap_half_grade(centering),
        _snap_half_grade(corners),
        _snap_half_grade(edges),
        _snap_half_grade(surface),
    ]
    overall = bgs_overall_grade(*subs)
    if overall == 10.0 and all(s == 10.0 for s in subs):
        return "BGS 10 (Black Label)"
    if overall == 10.0:
        return "BGS 10 (Pristine)"
    if overall == 9.5:
        return "BGS 9.5 (Gem Mint)"
    if overall == 9.0:
        return "BGS 9.0 (Mint)"
    if overall == 8.5:
        return "BGS 8.5 (NM-MT+)"
    if overall == 8.0:
        return "BGS 8.0 (NM-MT)"
    return f"BGS {overall:.1f}"


def cgc_centering_ceiling(front_worst: float, back_worst: float, has_back: bool = True) -> str:
    """Compute CGC Cards centering ceiling under 2026 rules (50/50 F Pristine, 55/45 F Gem Mint)."""
    effective_back = back_worst if has_back else 50.0
    if front_worst <= 50.5 and effective_back <= 75.0:
        return "CGC 10 (Pristine)"
    if front_worst <= 55.0 and effective_back <= 75.0:
        return "CGC 10 (Gem Mint)"
    if front_worst <= 60.0 and effective_back <= 80.0:
        return "CGC 9.5 (Mint+)"
    if front_worst <= 65.0 and effective_back <= 85.0:
        return "CGC 9.0 (Mint)"
    if front_worst <= 70.0:
        return "CGC 8.5 (NM-MT+)"
    return "CGC <=8.0"


def sgc_centering_ceiling(front_worst: float, back_worst: float, has_back: bool = True) -> str:
    """Compute SGC centering ceiling under 2026 rules (50.5/49.5 F&B 10P, 55/45 F&B 10 GM)."""
    effective_back = back_worst if has_back else 50.0
    if front_worst <= 50.5 and effective_back <= 50.5:
        return "SGC 10 (Pristine)"
    if front_worst <= 55.0 and effective_back <= 55.0:
        return "SGC 10 (Gem Mint)"
    if front_worst <= 55.0 and effective_back <= 65.0:
        return "SGC 9.5 (Mint+)"
    if front_worst <= 60.0 and effective_back <= 75.0:
        return "SGC 9.0 (Mint)"
    if front_worst <= 65.0 and effective_back <= 80.0:
        return "SGC 8.5 (NM-MT+)"
    return "SGC <=8.0"


def tag_centering_ceiling(front_worst: float, back_worst: float, has_back: bool = True) -> str:
    """Compute TAG Grading centering ceiling (51/49 F & 54.5/45.5 B for 10P, 55/45 F & 70/30 B for 10 GM)."""
    effective_back = back_worst if has_back else 50.0
    if front_worst <= 51.0 and effective_back <= 54.5:
        return "TAG 10 (Pristine)"
    if front_worst <= 55.0 and effective_back <= 70.0:
        return "TAG 10 (Gem Mint)"
    if front_worst <= 60.0 and effective_back <= 80.0:
        return "TAG 9 (Mint)"
    if front_worst <= 65.0 and effective_back <= 85.0:
        return "TAG 8.5 (NM-MT+)"
    if front_worst <= 70.0:
        return "TAG 8 (NM-MT)"
    return "TAG <=7.5"


def centering_subgrade_score(front_worst: float, back_worst: float, has_back: bool = True) -> float:
    """Map centering split to a continuous 1.0–10.0 subgrade score."""
    psa_cap = psa_centering_ceiling(front_worst, back_worst, has_back)
    if psa_cap == 10:
        if front_worst <= 51.5:
            return 10.0
        if front_worst <= 53.5:
            return 9.5
        return 9.5
    if psa_cap == 9:
        return 9.0
    if psa_cap == 8:
        return 8.0
    if psa_cap == 7:
        return 7.0
    if psa_cap == 6:
        return 6.0
    return 5.0


def evaluate_centering(centering: CenteringInput) -> tuple[CenteringSummary, int, float]:
    """Compute formatted splits, grader ceilings, PSA ceiling int, and centering score."""
    front_lr_major = major_pct(centering.front_left_pct)
    front_tb_major = major_pct(centering.front_top_pct)
    front_worst = max(front_lr_major, front_tb_major)

    back_lr_major = major_pct(centering.back_left_pct)
    back_tb_major = major_pct(centering.back_top_pct)
    back_worst = max(back_lr_major, back_tb_major)

    psa_cap = psa_centering_ceiling(front_worst, back_worst, centering.has_back_measurement)
    ceilings = {
        "PSA": PSA_LABELS[psa_cap],
        "BGS": bgs_centering_ceiling(front_worst, back_worst, centering.has_back_measurement),
        "CGC": cgc_centering_ceiling(front_worst, back_worst, centering.has_back_measurement),
        "SGC": sgc_centering_ceiling(front_worst, back_worst, centering.has_back_measurement),
        "TAG": tag_centering_ceiling(front_worst, back_worst, centering.has_back_measurement),
    }

    summary = CenteringSummary(
        front_lr=format_split(centering.front_left_pct),
        front_tb=format_split(centering.front_top_pct),
        front_worst_major_pct=front_worst,
        back_lr=format_split(centering.back_left_pct) if centering.has_back_measurement else "Unmeasured",
        back_tb=format_split(centering.back_top_pct) if centering.has_back_measurement else "Unmeasured",
        back_worst_major_pct=back_worst if centering.has_back_measurement else 50.0,
        ceilings=ceilings,
    )
    score = centering_subgrade_score(front_worst, back_worst, centering.has_back_measurement)
    return summary, psa_cap, score


def _compute_grade_probabilities(
    psa_cap: int,
    centering_score: float,
    defects: DefectInputs,
) -> dict[str, float]:
    """Produce a normalized probability mass over PSA 10 / 9 / 8 / <=7."""
    min_physical = min(defects.corners_score, defects.edges_score, defects.surface_score)
    weighted = (
        0.20 * centering_score
        + 0.30 * defects.corners_score
        + 0.25 * defects.edges_score
        + 0.25 * defects.surface_score
    )
    # Physical flaws drag the ceiling much harder than the average
    effective = min(weighted, min_physical + 0.5)

    # Center probability mass around effective score, then clamp by PSA centering cap
    p10 = 0.0
    p9 = 0.0
    p8 = 0.0
    p7_low = 0.0

    if effective >= 9.6:
        p10, p9, p8, p7_low = 0.72, 0.23, 0.04, 0.01
    elif effective >= 9.25:
        p10, p9, p8, p7_low = 0.48, 0.40, 0.10, 0.02
    elif effective >= 8.75:
        p10, p9, p8, p7_low = 0.18, 0.57, 0.20, 0.05
    elif effective >= 8.2:
        p10, p9, p8, p7_low = 0.04, 0.40, 0.44, 0.12
    elif effective >= 7.5:
        p10, p9, p8, p7_low = 0.0, 0.14, 0.56, 0.30
    else:
        p10, p9, p8, p7_low = 0.0, 0.03, 0.22, 0.75

    # Respect PSA centering ceiling (graders allow tiny eye-appeal discretion up to ~56/44)
    if psa_cap <= 9:
        discretionary_10 = p10 * 0.15 if centering_score >= 9.0 else 0.0
        p9 += p10 - discretionary_10
        p10 = discretionary_10
    if psa_cap <= 8:
        p8 += p9 * 0.75
        p9 *= 0.25
        p10 = 0.0
    if psa_cap <= 7:
        p7_low += p8 * 0.75 + p9
        p8 *= 0.25
        p9 = 0.0
        p10 = 0.0

    # Without raking light, shift small certainty from 10 to 9 due to unseen surface dimples
    if not defects.has_raking_light and p10 > 0.0:
        shift = round(p10 * 0.15, 4)
        p10 -= shift
        p9 += shift

    raw_probs = {
        "PSA_10": max(0.0, p10),
        "PSA_9": max(0.0, p9),
        "PSA_8": max(0.0, p8),
        "PSA_7_OR_LESS": max(0.0, p7_low),
    }
    total = sum(raw_probs.values()) or 1.0
    normalized = {k: round(v / total, 4) for k, v in raw_probs.items()}
    # Guarantee exact sum == 1.0
    drift = round(1.0 - sum(normalized.values()), 4)
    if drift != 0.0:
        top_key = max(normalized, key=lambda k: normalized[k])
        normalized[top_key] = round(normalized[top_key] + drift, 4)
    return normalized


def estimate_grade(request: GradeEstimateRequest) -> GradeEstimateResponse:
    """Estimate subgrades, centering ceilings, and PSA grade probabilities."""
    summary, psa_cap, centering_score = evaluate_centering(request.centering)
    probs = _compute_grade_probabilities(psa_cap, centering_score, request.defects)

    key_to_grade = {
        "PSA_10": 10,
        "PSA_9": 9,
        "PSA_8": 8,
        "PSA_7_OR_LESS": 7,
    }
    top_bucket = max(probs, key=lambda k: probs[k])
    projected_grade = key_to_grade[top_bucket]
    if projected_grade == 7 and psa_cap < 7:
        projected_grade = psa_cap

    notes: list[str] = []
    if summary.front_worst_major_pct > 55.0:
        notes.append(
            f"Front worst centering ({summary.front_lr} L/R, {summary.front_tb} T/B) exceeds PSA 10 55/45 rule."
        )
    if not request.centering.has_back_measurement:
        notes.append("Back card image was not measured; back centering assumed within tolerance.")
    if not request.defects.has_raking_light:
        notes.append(
            "Flat lighting only: add a 15° raking-light surface shot to detect hairline scratches or print dimples."
        )

    bgs_capped = bgs_overall_grade(
        centering_score,
        request.defects.corners_score,
        request.defects.edges_score,
        request.defects.surface_score,
    )
    min_sub = min(
        centering_score,
        request.defects.corners_score,
        request.defects.edges_score,
        request.defects.surface_score,
    )
    if min_sub < 9.0:
        notes.append(
            f"BGS lowest-subgrade +0.5 anchor caps BGS overall at {bgs_capped:.1f} (min subgrade {min_sub:.1f})."
        )

    notes.extend(request.defects.detected_issues)

    if request.centering.has_back_measurement and request.defects.has_raking_light:
        confidence = "HIGH"
    elif request.centering.has_back_measurement or request.defects.has_raking_light:
        confidence = "MEDIUM"
    else:
        confidence = "LOW"

    return GradeEstimateResponse(
        centering_summary=summary,
        centering_score=centering_score,
        corners_score=request.defects.corners_score,
        edges_score=request.defects.edges_score,
        surface_score=request.defects.surface_score,
        projected_psa_grade=projected_grade,
        projected_label=PSA_LABELS.get(projected_grade, f"PSA {projected_grade}"),
        grade_probabilities=probs,
        confidence=confidence,
        notes=notes,
    )
