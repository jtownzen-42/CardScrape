"""Beta-tester telemetry: identity diff, JSONL store, summary, PIN guard, report CLI."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.models.schemas import BetaFeedbackRequest, CardIdentity, Sport
from app.services import beta_telemetry
from app.services.beta_telemetry import (
    compute_identity_diff,
    parse_slab_grade,
    record_beta_feedback,
    summarize_beta_feedback,
)

client = TestClient(app)
BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture
def beta_dir(tmp_path: Path, monkeypatch) -> Path:
    target = tmp_path / "beta_data"
    monkeypatch.setattr(beta_telemetry, "BETA_DATA_DIR", target)
    return target


def _identity(**overrides) -> CardIdentity:
    base = dict(
        player_name="Shohei Ohtani",
        sport=Sport.BASEBALL,
        year=2018,
        maker="Topps",
        set_name="Topps Chrome",
        card_number="150",
        parallel="Base",
    )
    base.update(overrides)
    return CardIdentity(**base)


def test_compute_identity_diff_detects_only_changed_fields() -> None:
    predicted = _identity()
    final = _identity(parallel="Refractor", year=2019, raw_ocr_text="ignored", confidence=0.9)
    diff = compute_identity_diff(predicted, final)
    assert set(diff) == {"parallel", "year"}
    assert diff["parallel"] == {"predicted": "Base", "final": "Refractor"}
    assert diff["year"] == {"predicted": 2018, "final": 2019}


def test_compute_identity_diff_enum_and_string_normalization() -> None:
    predicted = _identity(sport=Sport.BASEBALL, team=" Angels ")
    final = CardIdentity.model_validate(
        {**_identity().model_dump(mode="json"), "sport": "BASEBALL", "team": "Angels"}
    )
    assert compute_identity_diff(predicted, final) == {}
    sport_diff = compute_identity_diff(predicted, _identity(sport=Sport.FOOTBALL))
    assert sport_diff["sport"] == {"predicted": "BASEBALL", "final": "FOOTBALL"}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("PSA 10", 10.0), ("PSA 9", 9.0), ("BGS 9.5", 9.5), ("PSA <=7", 7.0), ("RAW", None), ("", None), (None, None)],
)
def test_parse_slab_grade(raw, expected) -> None:
    assert parse_slab_grade(raw) == expected


def test_record_sanitizes_scan_id_and_fills_created_at(tmp_path: Path) -> None:
    payload = BetaFeedbackRequest(scan_id="../../etc/passwd", predicted_identity=_identity(), final_identity=_identity())
    resp = record_beta_feedback(payload, images={"front": b"jpegbytes"}, data_dir=tmp_path)
    assert resp.scan_id == "etcpasswd"
    assert resp.total_samples == 1
    assert (tmp_path / "samples" / "etcpasswd" / "front.jpg").read_bytes() == b"jpegbytes"
    rec = json.loads((tmp_path / "feedback.jsonl").read_text(encoding="utf-8").strip())
    assert rec["created_at"]
    assert rec["identity_diff"] == {}

    blank = record_beta_feedback(BetaFeedbackRequest(scan_id="///"), data_dir=tmp_path)
    assert blank.scan_id.startswith("scan-")
    assert blank.total_samples == 2


def test_beta_feedback_endpoint_and_summary(beta_dir: Path) -> None:
    samples = [
        {
            "scan_id": "s1",
            "tester_id": "jason",
            "predicted_identity": _identity().model_dump(mode="json"),
            "final_identity": _identity().model_dump(mode="json"),
            "predicted_grade": 9,
            "known_slab_grade": "PSA 10",
            "crop_status": "CLEAN",
            "camera_meta": {"iso": "100", "exposure": 0.01, "torch": True},
            "verdict_agreement": "AGREE",
        },
        {
            "scan_id": "s2",
            "tester_id": "buddy",
            "predicted_identity": _identity().model_dump(mode="json"),
            "final_identity": _identity(parallel="Refractor").model_dump(mode="json"),
            "predicted_grade": 9,
            "known_slab_grade": "PSA <=7",
            "crop_status": "CUT_OFF",
            "verdict_agreement": "TOO_HIGH",
        },
        {
            "scan_id": "s3",
            "tester_id": "jason",
            "predicted_identity": _identity().model_dump(mode="json"),
            "final_identity": _identity().model_dump(mode="json"),
            "predicted_grade": 8,
            "known_slab_grade": "RAW",
            "crop_status": "CLEAN",
            "verdict_agreement": "AGREE",
        },
    ]
    first = client.post("/api/v1/beta/feedback", json=samples[0])
    assert first.status_code == 200, first.text
    assert first.json() == {"status": "recorded", "scan_id": "s1", "identity_diff_fields": [], "total_samples": 1}
    second = client.post("/api/v1/beta/feedback", json=samples[1])
    assert second.json()["identity_diff_fields"] == ["parallel"]
    client.post("/api/v1/beta/feedback", json=samples[2])

    assert (beta_dir / "feedback.jsonl").exists()
    summary = client.get("/api/v1/beta/summary")
    assert summary.status_code == 200
    data = summary.json()
    assert data["total_samples"] == 3
    assert data["testers"] == {"jason": 2, "buddy": 1}
    assert data["field_accuracy_pct"]["parallel"] == pytest.approx(66.67)
    assert data["field_accuracy_pct"]["player_name"] == 100.0
    assert data["crop_clean_rate_pct"] == pytest.approx(66.67)
    assert data["graded_slab_count"] == 2
    assert data["grade_mae"] == pytest.approx(1.5)
    assert data["grade_within_one_pct"] == 50.0
    assert data["verdict_agreement_pct"] == pytest.approx(66.67)


def test_beta_feedback_rejects_bad_literal(beta_dir: Path) -> None:
    resp = client.post("/api/v1/beta/feedback", json={"scan_id": "x", "crop_status": "BLURRY"})
    assert resp.status_code == 422


def test_beta_summary_empty(beta_dir: Path) -> None:
    data = client.get("/api/v1/beta/summary").json()
    assert data["total_samples"] == 0
    assert data["grade_mae"] is None


def test_beta_feedback_with_photos(beta_dir: Path) -> None:
    payload = {
        "scan_id": "photo-1",
        "predicted_identity": _identity().model_dump(mode="json"),
        "final_identity": _identity(card_number="151").model_dump(mode="json"),
    }
    resp = client.post(
        "/api/v1/beta/feedback-with-photos",
        data={"payload_json": json.dumps(payload)},
        files=[
            ("front_image", ("front.jpg", b"FRONT", "image/jpeg")),
            ("back_image", ("back.jpg", b"BACK", "image/jpeg")),
            ("corner_images", ("c0.jpg", b"C0", "image/jpeg")),
            ("corner_images", ("c1.jpg", b"C1", "image/jpeg")),
        ],
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["identity_diff_fields"] == ["card_number"]
    sample_dir = beta_dir / "samples" / "photo-1"
    assert (sample_dir / "front.jpg").read_bytes() == b"FRONT"
    assert (sample_dir / "back.jpg").read_bytes() == b"BACK"
    assert (sample_dir / "corner_0.jpg").read_bytes() == b"C0"
    assert (sample_dir / "corner_1.jpg").read_bytes() == b"C1"

    bad = client.post("/api/v1/beta/feedback-with-photos", data={"payload_json": "{not json"})
    assert bad.status_code == 422


def test_beta_admin_pin_guards_token_updates(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(config, "BYOK_STORE_PATH", tmp_path / "byok.json")
    monkeypatch.setenv("BETA_ADMIN_PIN", "4321")

    denied = client.post("/api/v1/providers/tokens", json={"gemini_api_key": "AIzaBuddyKey0000"})
    assert denied.status_code == 403
    assert denied.json()["detail"] == "BETA_ADMIN_PIN required to modify host BYOK tokens"
    wrong = client.post(
        "/api/v1/providers/tokens",
        json={"gemini_api_key": "AIzaBuddyKey0000"},
        headers={"X-Beta-Admin-Pin": "0000"},
    )
    assert wrong.status_code == 403
    assert not (tmp_path / "byok.json").exists()

    ok = client.post(
        "/api/v1/providers/tokens",
        json={"gemini_api_key": "AIzaHostKey1234"},
        headers={"X-Beta-Admin-Pin": " 4321 "},
    )
    assert ok.status_code == 200
    assert "beta_admin_pin" not in json.loads((tmp_path / "byok.json").read_text(encoding="utf-8"))


def test_beta_admin_pin_cannot_be_set_via_token_api() -> None:
    assert "beta_admin_pin" not in config.ALLOWED_TOKEN_FIELDS


def test_token_update_open_when_pin_unset(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(config, "BYOK_STORE_PATH", tmp_path / "byok.json")
    monkeypatch.setenv("BETA_ADMIN_PIN", "")
    resp = client.post("/api/v1/providers/tokens", json={"gemini_api_key": "AIzaHostKey1234"})
    assert resp.status_code == 200


def _load_report_module():
    spec = importlib.util.spec_from_file_location("beta_report", BACKEND_DIR / "scripts" / "beta_report.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_beta_report_cli_output(tmp_path: Path) -> None:
    data_dir = tmp_path / "beta_data"
    record_beta_feedback(
        BetaFeedbackRequest(
            scan_id="miss-1",
            tester_id="buddy",
            predicted_identity=_identity(),
            final_identity=_identity(player_name="Mike Trout", parallel="Gold"),
            predicted_grade=10,
            known_slab_grade="PSA 8",
        ),
        data_dir=data_dir,
    )
    record_beta_feedback(
        BetaFeedbackRequest(scan_id="ok-1", predicted_identity=_identity(), final_identity=_identity()),
        data_dir=data_dir,
    )
    assert summarize_beta_feedback(data_dir).total_samples == 2

    report_mod = _load_report_module()
    out = tmp_path / "report.md"
    assert report_mod.main(["--data-dir", str(data_dir), "--output", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "# CardScrape Beta Accuracy Scorecard" in text
    assert "| Total samples | 2 |" in text
    assert "| player_name | 50.00% |" in text
    assert "| Grade MAE | 2.00 |" in text
    assert "miss-1" in text and "Mike Trout" in text
    assert "ok-1" not in text.split("## Top Identity Misses")[1].split("## Top Grade Misses")[0]

    empty_out = tmp_path / "empty.md"
    report_mod.main(["--data-dir", str(tmp_path / "nothing"), "--output", str(empty_out)])
    assert "No beta samples recorded yet" in empty_out.read_text(encoding="utf-8")
