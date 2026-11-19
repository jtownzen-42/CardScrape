"""Visual defect & subgrade inspection cascade: Ximilar -> Local VLM -> Gemini -> Offline."""

from __future__ import annotations

import base64
import json
from typing import Any

import cv2
import httpx
import numpy as np

from app.config import Settings
from app.models.schemas import DefectInputs
from app.providers.gemini_client import call_gemini_json

_DEFECT_PROMPT = """You are a strict PSA/BGS sports card pre-grader inspecting a card front, card back, and 4 dedicated high-resolution macro corner photos.
Inspect EVERY visible corner tip, edge, and glossy/refractor surface carefully and score conservatively on a 1.0 to 10.0 scale (0.5 increments):
- corners_score: check all 4 macro corner shots for whitening, soft/rounded tips, dings, or fiber fraying (10.0 = razor sharp under macro, 9.5 = tiny speck, 9.0 = minor touch, <=8.5 = visible wear/whitening)
- edges_score: check metallic/colored borders for silvering, chipping, nicks, or rough factory cuts
- surface_score: check for scratches, print lines, dimples, stains, refractor roller lines, or creases
- detected_issues: concrete, concise list of observations per corner/edge/surface (or "All 4 corners appear sharp under macro inspection" if clean)

Return strictly valid JSON:
{
  "corners_score": number,
  "edges_score": number,
  "surface_score": number,
  "detected_issues": string[]
}
"""


def _clamp_score(value: Any, default: float = 9.0) -> float:
    try:
        num = float(value)
        return round(max(1.0, min(10.0, num)) * 2.0) / 2.0
    except (TypeError, ValueError):
        return default


async def _inspect_with_ximilar(
    front_bytes: bytes,
    back_bytes: bytes | None,
    settings: Settings,
) -> DefectInputs | None:
    api_key = settings.ximilar_api_key.strip()
    if not api_key:
        return None

    records: list[dict[str, Any]] = [
        {"_base64": base64.b64encode(front_bytes).decode()}
    ]
    if back_bytes:
        records.append({"_base64": base64.b64encode(back_bytes).decode()})

    headers = {
        "Authorization": f"Token {api_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            "https://api.ximilar.com/card-grader/v2/grade",
            headers=headers,
            json={"records": records},
        )
        if resp.status_code != 200:
            return None
        data = resp.json()

    first = (data.get("records") or [{}])[0]
    grades = first.get("grades") or {}
    if not grades:
        return None
    return DefectInputs(
        corners_score=_clamp_score(grades.get("corners"), 9.0),
        edges_score=_clamp_score(grades.get("edges"), 9.0),
        surface_score=_clamp_score(grades.get("surface"), 9.0),
        detected_issues=[
            f"Ximilar AI Grader subgrades applied (corners {grades.get('corners')}, edges {grades.get('edges')}, surface {grades.get('surface')})."
        ],
    )


async def _inspect_with_local_vlm(
    images: list[bytes],
    has_raking_light: bool,
    settings: Settings,
) -> DefectInputs | None:
    base_url = settings.local_vlm_base_url.strip().rstrip("/")
    if not base_url or not images:
        return None

    content: list[dict[str, Any]] = [{"type": "text", "text": _DEFECT_PROMPT}]
    for img in images[:6]:
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{base64.b64encode(img).decode()}"},
            }
        )

    payload = {
        "model": settings.local_vlm_model,
        "messages": [{"role": "user", "content": content}],
        "response_format": {"type": "json_object"},
        "temperature": 0.1,
    }
    async with httpx.AsyncClient(timeout=45.0) as client:
        resp = await client.post(f"{base_url}/v1/chat/completions", json=payload)
        if resp.status_code != 200:
            return None
        parsed = json.loads(resp.json()["choices"][0]["message"]["content"])

    issues = [str(i) for i in (parsed.get("detected_issues") or []) if str(i).strip()]
    return DefectInputs(
        corners_score=_clamp_score(parsed.get("corners_score"), 9.0),
        edges_score=_clamp_score(parsed.get("edges_score"), 9.0),
        surface_score=_clamp_score(parsed.get("surface_score"), 9.0),
        has_raking_light=has_raking_light,
        detected_issues=issues,
    )


async def _inspect_with_gemini(
    images: list[bytes],
    has_raking_light: bool,
    settings: Settings,
) -> tuple[DefectInputs | None, str, str | None]:
    api_key = settings.gemini_api_key.strip()
    if not api_key or not images:
        return None, "", None

    parts: list[dict[str, Any]] = [{"text": _DEFECT_PROMPT}]
    for img in images[:6]:
        parts.append(
            {
                "inline_data": {
                    "mime_type": "image/jpeg",
                    "data": base64.b64encode(img).decode(),
                }
            }
        )

    parsed, model_used, err = await call_gemini_json(parts, settings, timeout=35.0)
    if not parsed:
        return None, "", err

    issues = [str(i) for i in (parsed.get("detected_issues") or []) if str(i).strip()]
    issues.insert(0, f"AI Visual Audit ({model_used}): inspected {len(images[:6])} image(s).")
    return (
        DefectInputs(
            corners_score=_clamp_score(parsed.get("corners_score"), 9.0),
            edges_score=_clamp_score(parsed.get("edges_score"), 9.0),
            surface_score=_clamp_score(parsed.get("surface_score"), 9.0),
            has_raking_light=has_raking_light,
            detected_issues=issues,
        ),
        f"gemini:{model_used}",
        None,
    )


def _bgr_to_cielab_float(bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Convert BGR uint8 image to true CIELAB float32 arrays (L* 0..100, a*, b*, Chroma C*)."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    l_star = lab[:, :, 0] * (100.0 / 255.0)
    a_star = lab[:, :, 1] - 128.0
    b_star = lab[:, :, 2] - 128.0
    c_star = np.hypot(a_star, b_star)
    return l_star, a_star, b_star, c_star


def _segment_card_foreground(bgr: np.ndarray) -> np.ndarray | None:
    """Segment the physical card foreground from desk/mat background in a corner macro crop.

    Tests each extreme crop corner as a candidate background seed in CIELAB space and returns
    the largest clean filled contour covering 15%..92% of the crop area (or None if full-frame).
    """
    h, w = bgr.shape[:2]
    if h < 40 or w < 40:
        return None
    l_star, a_star, b_star, _ = _bgr_to_cielab_float(bgr)
    patch = max(6, min(14, min(h, w) // 18))
    seeds = [
        (slice(0, patch), slice(0, patch)),
        (slice(0, patch), slice(w - patch, w)),
        (slice(h - patch, h), slice(0, patch)),
        (slice(h - patch, h), slice(w - patch, w)),
    ]

    best_mask: np.ndarray | None = None
    best_score = 0.0
    total_px = float(h * w)

    for ys, xs in seeds:
        l_bg = float(np.median(l_star[ys, xs]))
        a_bg = float(np.median(a_star[ys, xs]))
        b_bg = float(np.median(b_star[ys, xs]))
        dist = np.sqrt((l_star - l_bg) ** 2 + (a_star - a_bg) ** 2 + (b_star - b_bg) ** 2)
        dist_u8 = np.clip(dist * 2.5, 0, 255).astype(np.uint8)
        otsu_t, _ = cv2.threshold(dist_u8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        lab_thresh = max(14.0, min(32.0, float(otsu_t) / 2.5))
        raw_fg = (dist > lab_thresh).astype(np.uint8) * 255
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        cleaned = cv2.morphologyEx(raw_fg, cv2.MORPH_CLOSE, kernel)
        cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_OPEN, kernel)

        contours, _ = cv2.findContours(cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            continue
        largest = max(contours, key=cv2.contourArea)
        area_frac = cv2.contourArea(largest) / total_px
        if not (0.15 <= area_frac <= 0.92):
            continue

        filled = np.zeros((h, w), dtype=np.uint8)
        cv2.drawContours(filled, [largest], -1, 255, thickness=cv2.FILLED)
        # Background seed patch must stay predominantly outside the card contour
        if float(np.mean(filled[ys, xs] > 0)) > 0.25:
            continue

        bg_pixels = filled == 0
        fg_pixels = filled > 0
        if np.count_nonzero(bg_pixels) < 50 or np.count_nonzero(fg_pixels) < 50:
            continue
        sep = float(np.median(dist[fg_pixels]) - np.median(dist[bg_pixels]))
        if sep > best_score and sep > 12.0:
            best_score = sep
            best_mask = filled

    return best_mask


def _measure_corner_whitening_lab(
    bgr: np.ndarray,
    fg_mask: np.ndarray | None,
) -> tuple[float, bool]:
    """Adaptive interior-border CIELAB delta-E whitening detector.

    Samples the card's native interior border strip as reference and measures outer-rim
    delta-E / delta-L* whitening outliers. Clean white borders (L* >= 82, C* <= 12) do NOT
    false-positive as whitening and instead rely on corner-apex geometry.
    """
    h, w = bgr.shape[:2]
    min_dim = min(h, w)
    l_star, a_star, b_star, c_star = _bgr_to_cielab_float(bgr)

    r_rim = max(3, min(8, min_dim // 28))
    r_in0 = r_rim + max(3, min(6, min_dim // 36))
    r_in1 = r_in0 + max(10, min(20, min_dim // 12))

    if fg_mask is not None:
        dist_to_bg = cv2.distanceTransform(fg_mask, cv2.DIST_L2, 5)
        rim_mask = (dist_to_bg > 0.5) & (dist_to_bg <= float(r_rim))
        interior_band = (dist_to_bg >= float(r_in0)) & (dist_to_bg <= float(r_in1))
        fallback_mask = fg_mask > 0
    else:
        yy, xx = np.indices((h, w))
        edge_dist = np.minimum(np.minimum(yy, h - 1 - yy), np.minimum(xx, w - 1 - xx))
        rim_mask = edge_dist < r_rim
        interior_band = (edge_dist >= r_in0) & (edge_dist <= r_in1)
        fallback_mask = np.ones((h, w), dtype=bool)

    ref_mask = interior_band if int(np.count_nonzero(interior_band)) >= 20 else fallback_mask
    if int(np.count_nonzero(rim_mask)) < 15 or int(np.count_nonzero(ref_mask)) < 15:
        return 0.0, False

    l_ref = float(np.median(l_star[ref_mask]))
    a_ref = float(np.median(a_star[ref_mask]))
    b_ref = float(np.median(b_star[ref_mask]))
    c_ref = float(np.hypot(a_ref, b_ref))

    # Native white-bordered card (e.g., Topps Flagship, Heritage, vintage): never flag white border as whitening
    if l_ref >= 82.0 and c_ref <= 12.0:
        return 0.0, True

    l_rim = l_star[rim_mask]
    a_rim = a_star[rim_mask]
    b_rim = b_star[rim_mask]
    c_rim = c_star[rim_mask]

    delta_l = l_rim - l_ref
    delta_c = c_rim - c_ref
    delta_e = np.sqrt((l_rim - l_ref) ** 2 + (a_rim - a_ref) ** 2 + (b_rim - b_ref) ** 2)

    # Exposed white paperboard spikes brighter (delta_L > 18), shifts strongly in LAB (delta_E > 22),
    # and loses border saturation (either chroma drops vs colored border or pixel is near-neutral white)
    whitened = (delta_l > 18.0) & (delta_e > 22.0) & ((delta_c < -5.0) | (c_rim < 15.0))
    ratio = float(np.count_nonzero(whitened)) / float(l_rim.size)
    return ratio, False


def _measure_corner_apex_recession(fg_mask: np.ndarray | None) -> tuple[float, float] | None:
    """Measure normalized corner-apex recession & edge straightness via robust Huber line fitting.

    Fits two straight lines to the physical card edges away from the tip, intersects them at
    theoretical razor-sharp apex P*, and measures min distance from the real contour to P*.
    Returns `(recess_norm, straightness_residual_norm)` or `None` if no background corner is visible.
    """
    if fg_mask is None:
        return None
    h, w = fg_mask.shape[:2]
    min_dim = float(min(h, w))
    contours, _ = cv2.findContours(fg_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return None
    contour = max(contours, key=cv2.contourArea).reshape(-1, 2)
    if contour.shape[0] < 40:
        return None

    # Extract the longest contiguous chain of interior physical card-edge points (off crop frame)
    margin = 2
    is_phys = (
        (contour[:, 0] > margin)
        & (contour[:, 0] < w - 1 - margin)
        & (contour[:, 1] > margin)
        & (contour[:, 1] < h - 1 - margin)
    )
    if not np.any(is_phys) or np.all(is_phys):
        return None

    # Roll contour so it starts at a frame-border point; then find the longest contiguous True run
    first_frame_idx = int(np.argmin(is_phys))
    rolled_pts = np.roll(contour, -first_frame_idx, axis=0)
    rolled_mask = np.roll(is_phys, -first_frame_idx)

    best_start, best_len = 0, 0
    cur_start, cur_len = 0, 0
    for idx, flag in enumerate(rolled_mask):
        if flag:
            if cur_len == 0:
                cur_start = idx
            cur_len += 1
            if cur_len > best_len:
                best_start, best_len = cur_start, cur_len
        else:
            cur_len = 0

    if best_len < 36:
        return None
    chain = rolled_pts[best_start : best_start + best_len].astype(np.float32)

    # Corner apex is the point on the L-chain with maximum perpendicular distance from start->end chord
    p_start = chain[0]
    p_end = chain[-1]
    chord = p_end - p_start
    chord_len = float(np.hypot(chord[0], chord[1]))
    if chord_len < 20.0:
        return None
    rel = chain - p_start
    perp_dist = np.abs(rel[:, 0] * chord[1] - rel[:, 1] * chord[0]) / chord_len
    apex_idx = int(np.argmax(perp_dist))
    apex_pt = chain[apex_idx]

    # Collect straight edge legs excluding the immediate tip zone
    tip_skip = max(6.0, 0.06 * min_dim)
    max_leg = max(30.0, 0.55 * min_dim)
    d_from_apex = np.hypot(chain[:, 0] - apex_pt[0], chain[:, 1] - apex_pt[1])

    seg1 = chain[:apex_idx][(d_from_apex[:apex_idx] >= tip_skip) & (d_from_apex[:apex_idx] <= max_leg)]
    seg2 = chain[apex_idx + 1 :][(d_from_apex[apex_idx + 1 :] >= tip_skip) & (d_from_apex[apex_idx + 1 :] <= max_leg)]
    if seg1.shape[0] < 12 or seg2.shape[0] < 12:
        return None

    line1 = cv2.fitLine(seg1, cv2.DIST_HUBER, 0, 0.01, 0.01).flatten()
    line2 = cv2.fitLine(seg2, cv2.DIST_HUBER, 0, 0.01, 0.01).flatten()
    vx1, vy1, x1, y1 = (float(line1[0]), float(line1[1]), float(line1[2]), float(line1[3]))
    vx2, vy2, x2, y2 = (float(line2[0]), float(line2[1]), float(line2[2]), float(line2[3]))

    # Must meet near 90 degrees (~70°..110°)
    if abs(vx1 * vx2 + vy1 * vy2) > 0.35:
        return None

    det = vx1 * (-vy2) - vy1 * (-vx2)
    if abs(det) < 1e-5:
        return None
    t = ((x2 - x1) * (-vy2) - (y2 - y1) * (-vx2)) / det
    px_star = x1 + t * vx1
    py_star = y1 + t * vy1

    # Apex recession distance: shortest distance from real physical contour to theoretical sharp tip P*
    d_to_star = np.hypot(chain[:, 0] - px_star, chain[:, 1] - py_star)
    recess_norm = float(np.min(d_to_star)) / max(1.0, min_dim)

    # Edge straightness residual (perpendicular deviation of fitted leg points)
    res1 = np.abs((seg1[:, 0] - x1) * (-vy1) + (seg1[:, 1] - y1) * vx1)
    res2 = np.abs((seg2[:, 0] - x2) * (-vy2) + (seg2[:, 1] - y2) * vx2)
    residual_norm = float(np.mean(np.concatenate([res1, res2]))) / max(1.0, min_dim)
    return recess_norm, residual_norm


def _dedupe_hough_lines(lines: np.ndarray | None, axis: str, min_sep_px: float = 10.0) -> int:
    """Count distinct linear defects by clustering nearly collinear Hough segments."""
    if lines is None or len(lines) == 0:
        return 0
    buckets: list[float] = []
    for seg in lines.reshape(-1, 4):
        x1, y1, x2, y2 = (float(seg[0]), float(seg[1]), float(seg[2]), float(seg[3]))
        dx, dy = abs(x2 - x1), abs(y2 - y1)
        length = float(np.hypot(dx, dy))
        if length < 1.0:
            continue
        if axis == "horizontal":
            if dy > max(3.0, 0.04 * dx):
                continue
            coord = 0.5 * (y1 + y2)
        elif axis == "vertical":
            if dx > max(3.0, 0.04 * dy):
                continue
            coord = 0.5 * (x1 + x2)
        else:  # diagonal scratch
            angle_deg = float(np.degrees(np.arctan2(dy, dx)))
            if not (12.0 <= angle_deg <= 78.0):
                continue
            # Signed normal distance from origin as cluster coordinate
            nx, ny = -(y2 - y1) / length, (x2 - x1) / length
            coord = x1 * nx + y1 * ny

        if all(abs(coord - existing) >= min_sep_px for existing in buckets):
            buckets.append(coord)
    return len(buckets)


def _analyze_surface_defects_opencv(
    front_bytes: bytes | None,
    has_raking_light: bool,
) -> tuple[float, list[str], bool]:
    """Directional morphological Top-Hat/Black-Hat + HoughLinesP surface print-line & scratch detector."""
    if not front_bytes:
        return 9.0, [], False
    arr = np.frombuffer(front_bytes, dtype=np.uint8)
    bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR) if arr.size > 0 else None
    if bgr is None:
        return 9.0, [], False

    h, w = bgr.shape[:2]
    max_dim = max(h, w)
    if max_dim > 900:
        scale = 900.0 / max_dim
        bgr = cv2.resize(bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        h, w = bgr.shape[:2]

    notes: list[str] = []
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    glare_pct = float(np.count_nonzero(gray >= 246)) / max(1, gray.size)
    if glare_pct > 0.12:
        notes.append(
            f"High foil glare ({glare_pct * 100:.1f}%) on front shot — lower EV slider or capture a 15° raking-light shot for cleaner surface grading."
        )

    # Crop off outer 7% card frame so border transitions aren't mistaken for interior print lines
    my, mx = max(6, int(h * 0.07)), max(6, int(w * 0.07))
    interior_bgr = bgr[my : max(my + 16, h - my), mx : max(mx + 16, w - mx)]
    ih, iw = interior_bgr.shape[:2]
    if ih < 32 or iw < 32:
        return 9.0, notes, False

    lab_l = cv2.cvtColor(interior_bgr, cv2.COLOR_BGR2LAB)[:, :, 0]
    min_dim = min(ih, iw)
    k_len = max(9, min(17, (min_dim // 28) | 1))

    # Vertical kernel isolates thin horizontal print lines; horizontal kernel isolates thin vertical print lines
    k_vert = cv2.getStructuringElement(cv2.MORPH_RECT, (1, k_len))
    k_horiz = cv2.getStructuringElement(cv2.MORPH_RECT, (k_len, 1))
    k_iso = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))

    h_resp = np.maximum(
        cv2.morphologyEx(lab_l, cv2.MORPH_TOPHAT, k_vert),
        cv2.morphologyEx(lab_l, cv2.MORPH_BLACKHAT, k_vert),
    )
    v_resp = np.maximum(
        cv2.morphologyEx(lab_l, cv2.MORPH_TOPHAT, k_horiz),
        cv2.morphologyEx(lab_l, cv2.MORPH_BLACKHAT, k_horiz),
    )
    d_resp = np.maximum(
        cv2.morphologyEx(lab_l, cv2.MORPH_TOPHAT, k_iso),
        cv2.morphologyEx(lab_l, cv2.MORPH_BLACKHAT, k_iso),
    )

    h_thr = min(85.0, max(24.0, float(np.mean(h_resp) + 3.5 * np.std(h_resp))))
    v_thr = min(85.0, max(24.0, float(np.mean(v_resp) + 3.5 * np.std(v_resp))))
    d_thr = min(90.0, max(28.0, float(np.mean(d_resp) + 4.0 * np.std(d_resp))))

    h_mask = (h_resp >= h_thr).astype(np.uint8) * 255
    v_mask = (v_resp >= v_thr).astype(np.uint8) * 255
    d_mask = (d_resp >= d_thr).astype(np.uint8) * 255

    min_line_len = max(36, int(min_dim * 0.24))
    hough_votes = max(32, int(min_dim * 0.16))

    h_lines = cv2.HoughLinesP(h_mask, 1, np.pi / 180, threshold=hough_votes, minLineLength=min_line_len, maxLineGap=6)
    v_lines = cv2.HoughLinesP(v_mask, 1, np.pi / 180, threshold=hough_votes, minLineLength=min_line_len, maxLineGap=6)
    d_lines = cv2.HoughLinesP(d_mask, 1, np.pi / 180, threshold=hough_votes, minLineLength=min_line_len, maxLineGap=5)

    horiz_count = _dedupe_hough_lines(h_lines, axis="horizontal")
    vert_count = _dedupe_hough_lines(v_lines, axis="vertical")
    diag_count = _dedupe_hough_lines(d_lines, axis="diagonal")
    total_lines = horiz_count + vert_count + diag_count

    if total_lines == 0:
        surface_score = 9.5 if glare_pct <= 0.18 else 9.0
    elif total_lines == 1:
        surface_score = 9.0
    elif total_lines <= 3:
        surface_score = 8.5
    elif total_lines <= 6:
        surface_score = 8.0
    else:
        surface_score = 7.5

    raking_tag = " (with 15° raking light)" if has_raking_light else ""
    notes.append(
        f"Local OpenCV surface audit{raking_tag}: {total_lines} print-line/scratch candidate(s) "
        f"(H:{horiz_count}, V:{vert_count}, Diag:{diag_count}) -> surface {surface_score:.1f}."
    )
    return surface_score, notes, True


def _analyze_corners_opencv_fallback(
    front_bytes: bytes | None,
    corner_crops: list[bytes],
    has_raking_light: bool,
    extra_notes: list[str],
) -> DefectInputs:
    """Deterministic $0 OpenCV pre-grader: adaptive CIELAB border whitening + apex recession + Top-Hat/Hough surface."""
    notes = list(extra_notes)
    corner_sharpness: list[float] = []
    corner_whitening_ratios: list[float] = []
    corner_recessions: list[float] = []
    white_border_corners = 0

    for crop_bytes in corner_crops[:4]:
        arr = np.frombuffer(crop_bytes, dtype=np.uint8)
        bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR) if arr.size > 0 else None
        if bgr is None:
            continue
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        corner_sharpness.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))

        fg_mask = _segment_card_foreground(bgr)
        white_ratio, is_white_border = _measure_corner_whitening_lab(bgr, fg_mask)
        corner_whitening_ratios.append(white_ratio)
        if is_white_border:
            white_border_corners += 1

        geom = _measure_corner_apex_recession(fg_mask)
        if geom is not None:
            recess_norm, _residual_norm = geom
            corner_recessions.append(recess_norm)

    if corner_whitening_ratios:
        worst_white = max(corner_whitening_ratios)
        avg_white = sum(corner_whitening_ratios) / len(corner_whitening_ratios)
        white_corner_score = (
            9.5 if worst_white < 0.06
            else 9.0 if worst_white < 0.14
            else 8.5 if worst_white < 0.24
            else 8.0 if worst_white < 0.36
            else 7.5
        )
        edges_score = (
            9.5 if avg_white < 0.07
            else 9.0 if avg_white < 0.15
            else 8.5 if avg_white < 0.26
            else 8.0
        )

        # Combine whitening score with geometric apex recession score (catches soft/blunted white corners!)
        if corner_recessions:
            worst_recess = max(corner_recessions)
            geom_corner_score = (
                9.5 if worst_recess < 0.012
                else 9.0 if worst_recess < 0.022
                else 8.5 if worst_recess < 0.036
                else 8.0 if worst_recess < 0.055
                else 7.5
            )
            corners_score = min(white_corner_score, geom_corner_score)
            recess_note = f", max apex recession {worst_recess * 100:.2f}%"
        else:
            corners_score = white_corner_score
            recess_note = ""

        border_note = (
            " (native white border detected — adaptive CIELAB suppression active)"
            if white_border_corners == len(corner_whitening_ratios)
            else ""
        )
        notes.append(
            f"Local OpenCV macro audit ({len(corner_whitening_ratios)} corner(s)): "
            f"max CIELAB whitening {worst_white * 100:.1f}%{recess_note}, "
            f"avg focus {sum(corner_sharpness) / max(1, len(corner_sharpness)):.0f}{border_note}."
        )
    else:
        corners_score = 9.0
        edges_score = 9.0
        notes.append(
            "Offline $0 mode: inspect the 2x2 zoomed corner loupe & adjust subgrade sliders manually, or add a Gemini / Local VLM / Ximilar token in Settings."
        )

    surface_score, surface_notes, _surface_analyzed = _analyze_surface_defects_opencv(
        front_bytes=front_bytes,
        has_raking_light=has_raking_light,
    )
    notes.extend(surface_notes)

    return DefectInputs(
        corners_score=corners_score,
        edges_score=edges_score,
        surface_score=surface_score,
        has_raking_light=has_raking_light,
        detected_issues=notes,
    )


async def inspect_card_defects(
    front_bytes: bytes | None,
    back_bytes: bytes | None,
    corner_crops: list[bytes],
    has_raking_light: bool,
    settings: Settings,
) -> tuple[DefectInputs, str]:
    """Run BYOK visual defect inspection cascade; returns (DefectInputs, source_name)."""
    images = [b for b in [front_bytes, back_bytes, *corner_crops] if b]
    failure_notes: list[str] = []

    if front_bytes and settings.ximilar_api_key.strip():
        try:
            res = await _inspect_with_ximilar(front_bytes, back_bytes, settings)
            if res:
                res.has_raking_light = has_raking_light
                return res, "ximilar_ai_grader"
        except Exception as exc:
            failure_notes.append(f"Ximilar grader skipped ({type(exc).__name__}).")

    if images and settings.local_vlm_base_url.strip():
        try:
            res = await _inspect_with_local_vlm(images, has_raking_light, settings)
            if res:
                return res, "local_vlm"
        except Exception as exc:
            failure_notes.append(f"Local VLM skipped ({type(exc).__name__}).")

    if images and settings.gemini_api_key.strip():
        try:
            res, source_name, err = await _inspect_with_gemini(images, has_raking_light, settings)
            if res:
                return res, source_name
            if err:
                failure_notes.append(f"Gemini visual grader unavailable ({err}).")
        except Exception as exc:
            failure_notes.append(f"Gemini visual grader error ({type(exc).__name__}).")

    return (
        _analyze_corners_opencv_fallback(
            front_bytes=front_bytes,
            corner_crops=corner_crops,
            has_raking_light=has_raking_light,
            extra_notes=failure_notes,
        ),
        "opencv_local_macro_grader",
    )
