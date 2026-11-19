"""Tests for SQLite comps TTL cache, adaptive OpenCV corner/surface grading, and CardSight AI adapter."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

import cv2
import httpx
import numpy as np
from fastapi.testclient import TestClient

from app import config
from app.config import Settings
from app.main import app
from app.models.schemas import Sport
from app.providers.grading_provider import (
    _analyze_corners_opencv_fallback,
    _analyze_surface_defects_opencv,
    _measure_corner_apex_recession,
    _segment_card_foreground,
)
from app.providers.vision_provider import (
    CARDSIGHT_IDENTIFY_URL,
    CARDSIGHT_PARALLELS_URL,
    _identify_with_cardsight,
    fetch_cardsight_set_parallels,
)
from app.services.cache import CompsCache

client = TestClient(app)


def _encode_jpg(img: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 96])
    assert ok
    return buf.tobytes()


def _make_corner_crop(
    border_bgr: tuple[int, int, int],
    bg_bgr: tuple[int, int, int] = (28, 28, 32),
    chipped_white_rim: bool = False,
    round_radius: int = 0,
) -> np.ndarray:
    """Synthesize a 300x300 macro crop of a card's top-left corner on a desk background."""
    img = np.full((300, 300, 3), bg_bgr, dtype=np.uint8)
    card_mask = np.zeros((300, 300), dtype=np.uint8)
    card_mask[60:300, 60:300] = 255
    if round_radius > 0:
        # Carve away the sharp 90° tip to simulate a blunted/rounded corner
        card_mask[60 : 60 + round_radius, 60 : 60 + round_radius] = 0
        cv2.circle(
            card_mask,
            (60 + round_radius, 60 + round_radius),
            round_radius,
            255,
            thickness=-1,
        )

    img[card_mask > 0] = border_bgr
    # Inner artwork block (35 px inside border) so interior Canny edges exist just like a real card
    img[115:300, 115:300] = (70, 110, 165)

    if chipped_white_rim:
        # Expose white paperboard along the physical outer edge & corner tip
        img[60:67, 60:220] = (242, 242, 242)
        img[60:220, 60:67] = (242, 242, 242)
        cv2.circle(img, (66, 66), 8, (245, 245, 245), thickness=-1)
    return img


def test_comps_cache_set_get_and_ttl_expiry(tmp_path: Path) -> None:
    cache = CompsCache(db_path=tmp_path / "test_cache.db")
    cache.set("k1", {"median": 125.0}, ttl_seconds=60)
    assert cache.get("k1") == {"median": 125.0}

    cache.set("k_short", {"median": 50.0}, ttl_seconds=1)
    time.sleep(1.05)
    assert cache.get("k_short") is None


def test_inspect_images_endpoint_offline_fallback(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(config, "BYOK_STORE_PATH", tmp_path / "empty.json")
    for var in ("XIMILAR_API_KEY", "GEMINI_API_KEY", "LOCAL_VLM_BASE_URL"):
        monkeypatch.setenv(var, "")

    resp = client.post(
        "/api/v1/grade/inspect-images",
        data={
            "front_left_pct": "54.0",
            "front_top_pct": "52.0",
            "has_back_measurement": "true",
            "has_raking_light": "false",
        },
        files={"front_image": ("front.jpg", b"\xff\xd8\xff\xd9", "image/jpeg")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["centering_summary"]["ceilings"]["PSA"] == "PSA 10 (Gem Mint)"
    assert abs(sum(body["grade_probabilities"].values()) - 1.0) < 1e-3
    assert any("Offline $0 mode" in note for note in body["notes"])


def test_white_bordered_card_does_not_false_positive_as_corner_whitening() -> None:
    """Clean white-bordered cards must score cleanly (>=9.0) instead of triggering whitening false positives."""
    clean_white_corner = _encode_jpg(_make_corner_crop(border_bgr=(244, 244, 242)))
    clean_res = _analyze_corners_opencv_fallback(
        front_bytes=None,
        corner_crops=[clean_white_corner] * 4,
        has_raking_light=False,
        extra_notes=[],
    )
    assert clean_res.corners_score >= 9.0
    assert clean_res.edges_score >= 9.0
    assert any("native white border" in note for note in clean_res.detected_issues)

    # Contrast: dark-bordered card with real exposed white cardstock along corner edges MUST be penalized
    chipped_dark_corner = _encode_jpg(
        _make_corner_crop(border_bgr=(35, 30, 28), bg_bgr=(150, 155, 160), chipped_white_rim=True)
    )
    chipped_res = _analyze_corners_opencv_fallback(
        front_bytes=None,
        corner_crops=[chipped_dark_corner] * 4,
        has_raking_light=False,
        extra_notes=[],
    )
    assert chipped_res.corners_score <= 8.5
    assert chipped_res.corners_score < clean_res.corners_score


def test_corner_apex_recession_catches_blunted_white_corner() -> None:
    """Even on a white-bordered card, rounded/dinged corners must show higher apex recession and lower score."""
    sharp_img = _make_corner_crop(border_bgr=(244, 244, 242), round_radius=0)
    blunt_img = _make_corner_crop(border_bgr=(244, 244, 242), round_radius=32)

    sharp_geom = _measure_corner_apex_recession(_segment_card_foreground(sharp_img))
    blunt_geom = _measure_corner_apex_recession(_segment_card_foreground(blunt_img))
    assert sharp_geom is not None and blunt_geom is not None
    assert blunt_geom[0] > sharp_geom[0] + 0.02

    sharp_res = _analyze_corners_opencv_fallback(None, [_encode_jpg(sharp_img)], False, [])
    blunt_res = _analyze_corners_opencv_fallback(None, [_encode_jpg(blunt_img)], False, [])
    assert blunt_res.corners_score < sharp_res.corners_score


def test_surface_tophat_hough_detects_print_lines_and_scratches() -> None:
    """Surface score must be genuinely computed via directional Top-Hat + HoughLinesP (not hardcoded 9.0)."""
    clean_front = np.full((700, 500, 3), (125, 130, 135), dtype=np.uint8)
    clean_score, clean_notes, analyzed = _analyze_surface_defects_opencv(_encode_jpg(clean_front), False)
    assert analyzed is True
    assert clean_score == 9.5
    assert any("0 print-line/scratch" in n for n in clean_notes)

    scratched_front = clean_front.copy()
    # Draw crisp horizontal & vertical factory chrome print lines across interior
    cv2.line(scratched_front, (60, 220), (440, 220), (235, 235, 235), 2)
    cv2.line(scratched_front, (60, 460), (440, 460), (30, 30, 30), 2)
    cv2.line(scratched_front, (250, 80), (250, 620), (235, 235, 235), 2)
    scratched_score, scratched_notes, _ = _analyze_surface_defects_opencv(_encode_jpg(scratched_front), True)
    assert scratched_score <= 8.5
    assert scratched_score < clean_score
    assert any("print-line/scratch" in n for n in scratched_notes)


def test_cardsight_v1_identify_card_and_cached_catalog_parallels(tmp_path: Path, monkeypatch) -> None:
    """Verify CardSight /v1/identify/card schema parsing + 30-day cached /v1/catalog/parallels."""
    calls: list[tuple[str, str, dict[str, Any] | None]] = []

    identify_payload = {
        "success": True,
        "detectedCount": 1,
        "detections": [
            {
                "confidence": "High",
                "sport": "Baseball",
                "card": {
                    "name": "Elly De La Cruz",
                    "year": 2024,
                    "manufacturer": "Topps",
                    "releaseName": "Topps Chrome",
                    "setName": "Future Stars",
                    "number": "44",
                    "numberedTo": 50,
                    "attributes": ["Rookie", "Autograph"],
                    "parallelSuggestions": [
                        {"name": "Gold Refractor", "confidence": "High"},
                        {"name": "Orange Refractor", "confidence": "Medium"},
                        "Prism Refractor",
                    ],
                },
                "grading": {
                    "company": "PSA",
                    "grade": "10",
                    "certNumber": "98765432",
                },
            }
        ],
    }

    parallels_payload = {
        "parallels": [
            {"name": "Refractor"},
            {"name": "Gold Refractor"},
            {"name": "Sepia Refractor"},
            {"name": "X-Fractor"},
        ]
    }

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
            self.status_code = status_code
            self._payload = payload

        def json(self) -> dict[str, Any]:
            return self._payload

    class _FakeAsyncClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> _FakeAsyncClient:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def post(self, url: str, headers: Any = None, files: Any = None) -> _FakeResp:
            calls.append(("POST", url, None))
            assert headers["X-API-Key"] == "cs_test_key"
            assert url == CARDSIGHT_IDENTIFY_URL
            return _FakeResp(200, identify_payload)

        async def get(self, url: str, headers: Any = None, params: Any = None) -> _FakeResp:
            calls.append(("GET", url, params))
            assert headers["X-API-Key"] == "cs_test_key"
            assert url == CARDSIGHT_PARALLELS_URL
            return _FakeResp(200, parallels_payload)

    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)
    settings = Settings(cardsight_api_key="cs_test_key")

    ident = asyncio.run(_identify_with_cardsight(b"fake_jpg", "ocr hints", settings))
    assert ident is not None
    assert ident.player_name == "Elly De La Cruz"
    assert ident.sport == Sport.BASEBALL
    assert ident.year == 2024
    assert ident.maker == "Topps"
    assert ident.set_name == "Topps Chrome"
    assert ident.subset == "Future Stars"
    assert ident.card_number == "44"
    assert ident.serial_numbered == "/50"
    assert ident.is_rookie is True
    assert ident.is_auto is True
    assert ident.parallel == "Gold Refractor"
    assert "Gold Refractor" in ident.parallel_candidates
    assert "Orange Refractor" in ident.parallel_candidates
    assert "Prism Refractor" in ident.parallel_candidates
    assert ident.slab_grader == "PSA"
    assert ident.slab_cert == "98765432"
    assert ident.source_provider == "cardsight_ai"

    # Cached /v1/catalog/parallels: 1st call hits HTTP, 2nd call hits SQLite CompsCache (0 extra HTTP calls)
    cache = CompsCache(db_path=tmp_path / "cs_parallels_cache.db")
    p1 = asyncio.run(fetch_cardsight_set_parallels("Topps Chrome", 2024, settings, cache=cache))
    p2 = asyncio.run(fetch_cardsight_set_parallels("Topps Chrome", 2024, settings, cache=cache))
    assert p1 == ["Refractor", "Gold Refractor", "Sepia Refractor", "X-Fractor"]
    assert p2 == p1
    get_calls = [c for c in calls if c[0] == "GET"]
    assert len(get_calls) == 1
    assert get_calls[0][2] == {"releaseName": "Topps Chrome", "year": 2024}
