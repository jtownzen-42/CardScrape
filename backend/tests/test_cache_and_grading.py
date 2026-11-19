"""Tests for SQLite comps TTL cache and visual corner/defect inspection endpoint."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.services.cache import CompsCache

client = TestClient(app)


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
