"""FastAPI endpoint integration tests (offline $0 mode + BYOK token masking)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app import config
from app.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_providers_and_byok_token_masking(tmp_path: Path, monkeypatch) -> None:
    token_file = tmp_path / "byok_tokens.json"
    monkeypatch.setattr(config, "BYOK_STORE_PATH", token_file)
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("CARDSIGHT_API_KEY", "")

    initial = client.get("/api/v1/providers")
    assert initial.status_code == 200
    providers = {p["id"]: p for p in initial.json()}
    assert providers["ppocr_v6_spatial"]["status"] == "active_free"
    assert providers["wikipedia_athlete_verify"]["status"] == "active_free"
    assert providers["deep_links"]["status"] == "active_free"

    secret_val = "AIzaSyTestSecretKey9876"
    update = client.post(
        "/api/v1/providers/tokens",
        json={"gemini_api_key": secret_val},
    )
    assert update.status_code == 200
    updated_map = {p["id"]: p for p in update.json()}
    assert updated_map["gemini"]["status"] == "active_token"
    assert updated_map["gemini"]["masked_preview"] == "********9876"
    assert secret_val not in update.text


def test_identify_offline_ocr_fallback(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(config, "BYOK_STORE_PATH", tmp_path / "empty.json")
    for var in ("GEMINI_API_KEY", "CARDSIGHT_API_KEY", "LOCAL_VLM_BASE_URL", "PSA_API_TOKEN"):
        monkeypatch.setenv(var, "")

    ocr_sample = """
    Shohei Ohtani
    Topps Chrome
    © 2018 Topps Company Inc
    #150 RC MLB Pitcher Los Angeles Angels
    """
    resp = client.post("/api/v1/identify", data={"ocr_text": ocr_sample})
    assert resp.status_code == 200
    body = resp.json()
    ident = body["identity"]
    assert ident["player_name"] == "Shohei Ohtani"
    assert ident["year"] == 2018
    assert ident["maker"] == "Topps"
    assert ident["set_name"] == "Topps Chrome"
    assert ident["card_number"] == "150"
    assert ident["sport"] == "BASEBALL"
    assert ident["is_rookie"] is True
    assert ident["source_provider"] == "offline_ocr_heuristic"


def test_grade_market_and_roi_endpoints(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(config, "BYOK_STORE_PATH", tmp_path / "empty.json")
    for var in ("EBAY_CLIENT_ID", "EBAY_CLIENT_SECRET", "SPORTSCARDSPRO_API_TOKEN"):
        monkeypatch.setenv(var, "")

    grade_resp = client.post(
        "/api/v1/grade/estimate",
        json={
            "centering": {
                "front_left_pct": 53.0,
                "front_top_pct": 52.0,
                "back_left_pct": 55.0,
                "back_top_pct": 60.0,
                "has_back_measurement": True,
            },
            "defects": {
                "corners_score": 9.5,
                "edges_score": 9.5,
                "surface_score": 9.0,
                "has_raking_light": True,
            },
        },
    )
    assert grade_resp.status_code == 200
    grade_data = grade_resp.json()
    assert grade_data["centering_summary"]["ceilings"]["PSA"] == "PSA 10 (Gem Mint)"

    comps_resp = client.post(
        "/api/v1/market/comps",
        json={
            "identity": {
                "player_name": "Victor Wembanyama",
                "sport": "BASKETBALL",
                "year": 2023,
                "maker": "Panini",
                "set_name": "Prizm",
                "card_number": "136",
                "parallel": "Silver Prizm",
            }
        },
    )
    assert comps_resp.status_code == 200
    comps_data = comps_resp.json()
    assert "free_deep_links" in comps_data["sources_used"]
    assert "130point_all" in comps_data["deep_links"]

    roi_resp = client.post(
        "/api/v1/roi/evaluate",
        json={
            "grade_probabilities": grade_data["grade_probabilities"],
            "raw_value_usd": 120.0,
            "graded_values_usd": {"PSA_10": 650.0, "PSA_9": 210.0, "PSA_8": 95.0},
        },
    )
    assert roi_resp.status_code == 200
    assert roi_resp.json()["verdict"] == "GRADE_IT"


def test_catalog_stats_and_default_rx5700xt_vlm_model(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(config, "BYOK_STORE_PATH", tmp_path / "empty.json")
    monkeypatch.delenv("LOCAL_VLM_MODEL", raising=False)
    monkeypatch.delenv("LOCAL_VLM_BASE_URL", raising=False)

    providers_resp = client.get("/api/v1/providers")
    assert providers_resp.status_code == 200
    providers = {p["id"]: p for p in providers_resp.json()}
    assert "qwen3-vl:4b" in providers["local_vlm"]["notes"]
    assert "OLLAMA_VULKAN=1" in providers["local_vlm"]["notes"]

    stats_resp = client.get("/api/v1/catalog/stats")
    assert stats_resp.status_code == 200
    stats = stats_resp.json()
    assert "available" in stats
    assert "total_players" in stats
    assert set(stats["by_sport"].keys()) == {"BASEBALL", "BASKETBALL", "FOOTBALL", "HOCKEY"}
