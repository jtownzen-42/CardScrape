"""State-of-the-art local sports-card OCR using RapidOCR (PaddleOCR PP-OCRv6 ONNX).

Performs multi-pass preprocessing tailored for glossy/foil/chrome sports cards:
1. Clean full-resolution pass with orientation classification (`Global.use_cls=True`).
2. LAB-space CLAHE contrast enhancement + unsharp mask (recovers silver/gold foil text).
3. Front 90° & 270° rotated vertical edge-strip passes (left 22% & right 22%) for vertical player names & brand banners.
4. 2x upscaled crops of card-back top corners (card numbers) & footer (copyright year/maker).
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

import cv2
import numpy as np


@dataclass
class SpatialOcrToken:
    text: str
    confidence: float
    x_norm: float  # 0.0 (left) .. 1.0 (right)
    y_norm: float  # 0.0 (top) .. 1.0 (bottom)
    height_norm: float  # relative font height
    side: Literal["front", "back"]
    zone: Literal["top_corner", "header", "body", "footer"]


@lru_cache(maxsize=1)
def _get_engine():
    from rapidocr import RapidOCR

    return RapidOCR(params={"Global.use_cls": True})


def _decode_image(image_bytes: bytes) -> np.ndarray | None:
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    if arr.size == 0:
        return None
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return None
    # Cap very large camera uploads to 1800px max side for fast CPU ONNX inference
    h, w = img.shape[:2]
    max_dim = max(h, w)
    if max_dim > 1800:
        scale = 1800.0 / max_dim
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    return img


def _enhance_foil_contrast(bgr: np.ndarray) -> np.ndarray:
    """Apply CLAHE on L-channel + gentle unsharp mask to bring out metallic/foil lettering."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.8, tileGridSize=(8, 8))
    l_enh = clahe.apply(l_chan)
    merged = cv2.merge((l_enh, a_chan, b_chan))
    enhanced = cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)
    blurred = cv2.GaussianBlur(enhanced, (0, 0), sigmaX=1.2)
    return cv2.addWeighted(enhanced, 1.45, blurred, -0.45, 0)


def _classify_zone(x_norm: float, y_norm: float) -> Literal["top_corner", "header", "body", "footer"]:
    if y_norm <= 0.18 and (x_norm <= 0.28 or x_norm >= 0.72):
        return "top_corner"
    if y_norm <= 0.22:
        return "header"
    if y_norm >= 0.80:
        return "footer"
    return "body"


def _run_rapidocr_on_array(
    bgr: np.ndarray,
    side: Literal["front", "back"],
    x_offset: float = 0.0,
    y_offset: float = 0.0,
    x_scale: float = 1.0,
    y_scale: float = 1.0,
) -> list[SpatialOcrToken]:
    engine = _get_engine()
    out = engine(bgr)
    if out is None or out.txts is None or out.boxes is None or out.scores is None:
        return []

    h, w = bgr.shape[:2]
    if h <= 0 or w <= 0:
        return []

    tokens: list[SpatialOcrToken] = []
    for box, text, score in zip(out.boxes, out.txts, out.scores):
        cleaned = str(text).strip()
        conf = float(score)
        if not cleaned or conf < 0.45:
            continue
        pts = np.asarray(box, dtype=np.float32)
        if pts.shape[0] < 4:
            continue
        cx = float(np.mean(pts[:, 0])) / w
        cy = float(np.mean(pts[:, 1])) / h
        box_h = float(np.max(pts[:, 1]) - np.min(pts[:, 1])) / h

        global_x = max(0.0, min(1.0, x_offset + cx * x_scale))
        global_y = max(0.0, min(1.0, y_offset + cy * y_scale))
        global_h = max(0.0, min(1.0, box_h * y_scale))

        tokens.append(
            SpatialOcrToken(
                text=cleaned,
                confidence=conf,
                x_norm=global_x,
                y_norm=global_y,
                height_norm=global_h,
                side=side,
                zone=_classify_zone(global_x, global_y),
            )
        )
    return tokens


def _dedupe_tokens(tokens: list[SpatialOcrToken]) -> list[SpatialOcrToken]:
    """Merge duplicate detections across normal/enhanced passes, keeping best confidence."""
    kept: list[SpatialOcrToken] = []
    for tok in sorted(tokens, key=lambda t: t.confidence, reverse=True):
        norm_txt = tok.text.lower().strip()
        is_dup = False
        for existing in kept:
            if existing.side != tok.side:
                continue
            close_pos = abs(existing.x_norm - tok.x_norm) < 0.12 and abs(existing.y_norm - tok.y_norm) < 0.06
            same_text = existing.text.lower().strip() == norm_txt
            if same_text and close_pos:
                is_dup = True
                break
        if not is_dup:
            kept.append(tok)
    kept.sort(key=lambda t: (0 if t.side == "front" else 1, round(t.y_norm, 2), round(t.x_norm, 2)))
    return kept


def _run_vertical_strip_pass(
    enhanced: np.ndarray,
    x0f: float,
    x1f: float,
) -> list[SpatialOcrToken]:
    """Run 90° CW and 270° CW (90° CCW) OCR on a vertical front-edge strip and remap coordinates."""
    h, w = enhanced.shape[:2]
    x0, x1 = int(w * x0f), int(w * x1f)
    strip = enhanced[:, x0:x1]
    if strip.size == 0 or strip.shape[0] < 16 or strip.shape[1] < 16:
        return []

    engine = _get_engine()
    strip_w_frac = max(1e-6, x1f - x0f)
    tokens: list[SpatialOcrToken] = []

    for rot_code in (cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE):
        rotated = cv2.rotate(strip, rot_code)
        out = engine(rotated)
        if out is None or out.txts is None or out.boxes is None or out.scores is None:
            continue
        rh, rw = rotated.shape[:2]
        if rh <= 0 or rw <= 0:
            continue

        for box, text, score in zip(out.boxes, out.txts, out.scores):
            cleaned = str(text).strip()
            conf = float(score)
            # Ignore stray single-char fragments sliced at strip boundary
            if len(cleaned) < 2 or conf < 0.50:
                continue
            pts = np.asarray(box, dtype=np.float32)
            if pts.shape[0] < 4:
                continue
            cx_rot = float(np.mean(pts[:, 0])) / rw
            cy_rot = float(np.mean(pts[:, 1])) / rh
            box_h_rot = float(np.max(pts[:, 1]) - np.min(pts[:, 1])) / rh

            if rot_code == cv2.ROTATE_90_CLOCKWISE:
                sx = cy_rot
                sy = 1.0 - cx_rot
            else:  # cv2.ROTATE_90_COUNTERCLOCKWISE (270° CW)
                sx = 1.0 - cy_rot
                sy = cx_rot

            global_x = max(0.0, min(1.0, x0f + sx * strip_w_frac))
            global_y = max(0.0, min(1.0, sy))
            # Scale vertical font height proportionally into front-card height prominence
            global_h = max(0.0, min(1.0, box_h_rot * strip_w_frac))

            tokens.append(
                SpatialOcrToken(
                    text=cleaned,
                    confidence=conf,
                    x_norm=global_x,
                    y_norm=global_y,
                    height_norm=global_h,
                    side="front",
                    zone=_classify_zone(global_x, global_y),
                )
            )
    return tokens


def extract_spatial_ocr(
    image_bytes: bytes | None,
    side: Literal["front", "back"],
) -> list[SpatialOcrToken]:
    """Run multi-pass PP-OCRv6 spatial extraction on a sports card image."""
    if not image_bytes:
        return []
    bgr = _decode_image(image_bytes)
    if bgr is None:
        return []

    tokens: list[SpatialOcrToken] = []
    # Pass 1: Standard full card
    tokens.extend(_run_rapidocr_on_array(bgr, side=side))

    # Pass 2: CLAHE foil-contrast enhanced pass
    enhanced = _enhance_foil_contrast(bgr)
    tokens.extend(_run_rapidocr_on_array(enhanced, side=side))

    # Pass 3 (Front only): 90° & 270° rotated vertical edge strips (left 22% & right 22%)
    if side == "front":
        for x0f, x1f in ((0.0, 0.22), (0.78, 1.0)):
            tokens.extend(_run_vertical_strip_pass(enhanced, x0f=x0f, x1f=x1f))

    # Pass 4 (Back only): 2x upscaled top-left, top-right, and footer crops for tiny card # & copyright
    if side == "back":
        h, w = enhanced.shape[:2]
        regions = [
            (0.0, 0.0, 0.34, 0.20),    # top-left card number zone
            (0.66, 0.0, 1.0, 0.20),    # top-right card number zone
            (0.0, 0.78, 1.0, 1.0),     # bottom copyright/maker zone
        ]
        for x0f, y0f, x1f, y1f in regions:
            x0, y0 = int(w * x0f), int(h * y0f)
            x1, y1 = int(w * x1f), int(h * y1f)
            crop = enhanced[y0:y1, x0:x1]
            if crop.size == 0 or crop.shape[0] < 16 or crop.shape[1] < 16:
                continue
            upscaled = cv2.resize(crop, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
            tokens.extend(
                _run_rapidocr_on_array(
                    upscaled,
                    side="back",
                    x_offset=x0f,
                    y_offset=y0f,
                    x_scale=x1f - x0f,
                    y_scale=y1f - y0f,
                )
            )

    return _dedupe_tokens(tokens)


def format_spatial_summary(tokens: list[SpatialOcrToken]) -> str:
    """Format tokens into a clean zone-labeled text block for parsers and VLMs."""
    if not tokens:
        return ""
    lines: list[str] = []
    for t in tokens:
        lines.append(f"[{t.side.upper()}:{t.zone}] {t.text}")
    return "\n".join(lines)
