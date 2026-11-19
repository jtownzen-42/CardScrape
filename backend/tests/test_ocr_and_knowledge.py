"""End-to-end tests for PP-OCRv6 multi-pass spatial OCR and Big-4 card knowledge parser."""

from __future__ import annotations

import cv2
import numpy as np

from app.models.schemas import Sport
from app.services.ocr_engine import extract_spatial_ocr
from app.services.sports_knowledge import parse_sports_card_from_ocr


def _make_jpeg(img: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    assert ok
    return buf.tobytes()


def test_ppocr_v6_end_to_end_front_and_back_card_extraction() -> None:
    # Build a synthetic front + back NBA sports card with stat-table trap years + corner card #
    front = np.full((700, 500, 3), 240, dtype=np.uint8)
    cv2.putText(front, "PANINI PRIZM", (120, 75), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 3)
    cv2.putText(front, "VICTOR WEMBANYAMA", (35, 560), cv2.FONT_HERSHEY_SIMPLEX, 1.05, (15, 15, 15), 3)
    cv2.putText(front, "SAN ANTONIO SPURS", (95, 620), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (50, 50, 50), 2)
    cv2.putText(front, "RC", (420, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (180, 20, 20), 3)

    back = np.full((700, 500, 3), 245, dtype=np.uint8)
    # Standalone card number in top-right corner (no '#' prefix!)
    cv2.putText(back, "136", (415, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (10, 10, 10), 2)
    cv2.putText(back, "VICTOR WEMBANYAMA", (70, 95), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (10, 10, 10), 2)
    cv2.putText(back, "Born: 2004", (40, 220), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2)
    cv2.putText(back, "2021 2022 CAREER TOTALS", (40, 300), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2)
    cv2.putText(back, "2023 PANINI AMERICA INC", (60, 660), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (20, 20, 20), 2)

    front_tokens = extract_spatial_ocr(_make_jpeg(front), side="front")
    back_tokens = extract_spatial_ocr(_make_jpeg(back), side="back")
    assert front_tokens
    assert back_tokens

    identity = parse_sports_card_from_ocr(front_tokens + back_tokens)
    assert identity.player_name == "Victor Wembanyama"
    assert identity.sport == Sport.BASKETBALL
    assert identity.team == "San Antonio Spurs"
    assert identity.year == 2023
    assert identity.maker == "Panini"
    assert identity.set_name == "Prizm"
    assert identity.card_number == "136"
    assert identity.is_rookie is True
    assert identity.source_provider == "ppocr_v6_spatial"


def test_fuzzy_ocr_typo_recovery_and_team_exclusion() -> None:
    messy_ocr = """
    T0PPS CHR0ME
    AARON JUDGE
    NEW YORK YANKEES
    US110
    24/99
    Copyright 2024 The Topps Company Inc
    """
    identity = parse_sports_card_from_ocr([], mlkit_ocr_text=messy_ocr)
    assert identity.player_name == "Aaron Judge"
    assert identity.sport == Sport.BASEBALL
    assert identity.team == "New York Yankees"
    assert identity.year == 2024
    assert identity.maker == "Topps"
    assert identity.set_name == "Topps Chrome"
    assert identity.card_number == "US110"
    assert identity.serial_numbered == "24/99"
