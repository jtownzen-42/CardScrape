"""Beta-tester telemetry: append-only JSONL ground-truth store + accuracy summary.

Records live in ``backend/beta_data/feedback.jsonl`` (git-ignored). Optional
sample photos are saved under ``backend/beta_data/samples/<scan_id>/``.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from app.config import BACKEND_DIR
from app.models.schemas import (
    BetaFeedbackRequest,
    BetaFeedbackResponse,
    BetaSummaryResponse,
    CardIdentity,
)

BETA_DATA_DIR = BACKEND_DIR / "beta_data"
FEEDBACK_FILENAME = "feedback.jsonl"

IDENTITY_DIFF_FIELDS: tuple[str, ...] = (
    "player_name",
    "sport",
    "team",
    "year",
    "maker",
    "set_name",
    "subset",
    "card_number",
    "parallel",
    "serial_numbered",
    "is_rookie",
    "is_auto",
    "is_relic",
    "tcdb_pid",
    "tcdb_sid",
    "tcdb_cid",
)

ACCURACY_FIELDS: tuple[str, ...] = (
    "player_name",
    "sport",
    "year",
    "maker",
    "set_name",
    "card_number",
    "parallel",
)

_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9_-]")
_GRADE_NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")
_WRITE_LOCK = threading.Lock()


def _resolve_dir(data_dir: Path | None) -> Path:
    # Read the module global at call time so tests can monkeypatch BETA_DATA_DIR.
    return Path(data_dir) if data_dir is not None else BETA_DATA_DIR


def feedback_path(data_dir: Path | None = None) -> Path:
    return _resolve_dir(data_dir) / FEEDBACK_FILENAME


def sanitize_scan_id(scan_id: str) -> str:
    """Keep only ``[A-Za-z0-9_-]`` (no path traversal); fall back to a random id."""
    cleaned = _SAFE_ID_RE.sub("", scan_id or "")[:128]
    return cleaned or f"scan-{uuid.uuid4().hex[:12]}"


def _normalize(value: Any) -> Any:
    if isinstance(value, Enum):
        value = value.value
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def _identity_value(identity: CardIdentity | dict[str, Any], field: str) -> Any:
    if isinstance(identity, dict):
        return _normalize(identity.get(field))
    return _normalize(getattr(identity, field, None))


def compute_identity_diff(
    predicted: CardIdentity, final: CardIdentity
) -> dict[str, dict[str, Any]]:
    """Return ``{field: {"predicted": p, "final": f}}`` for every corrected field."""
    diff: dict[str, dict[str, Any]] = {}
    for field in IDENTITY_DIFF_FIELDS:
        p_val = _identity_value(predicted, field)
        f_val = _identity_value(final, field)
        if p_val != f_val:
            diff[field] = {"predicted": p_val, "final": f_val}
    return diff


def load_beta_records(data_dir: Path | None = None) -> list[dict[str, Any]]:
    """Read all well-formed JSONL records (malformed lines are skipped)."""
    path = feedback_path(data_dir)
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            records.append(obj)
    return records


def _safe_image_name(key: str) -> str:
    stem = _SAFE_ID_RE.sub("", key or "") or "image"
    return f"{stem}.jpg"


def record_beta_feedback(
    payload: BetaFeedbackRequest,
    images: dict[str, bytes] | None = None,
    data_dir: Path | None = None,
) -> BetaFeedbackResponse:
    """Append one sample (with its identity diff) and save optional photos."""
    root = _resolve_dir(data_dir)
    root.mkdir(parents=True, exist_ok=True)

    scan_id = sanitize_scan_id(payload.scan_id)
    created_at = payload.created_at.strip() or datetime.now(timezone.utc).isoformat()
    diff = compute_identity_diff(payload.predicted_identity, payload.final_identity)

    saved_images: list[str] = []
    if images:
        sample_dir = root / "samples" / scan_id
        sample_dir.mkdir(parents=True, exist_ok=True)
        for key, data in images.items():
            if not data:
                continue
            name = _safe_image_name(key)
            (sample_dir / name).write_bytes(data)
            saved_images.append(f"samples/{scan_id}/{name}")

    record = payload.model_dump(mode="json")
    record["scan_id"] = scan_id
    record["created_at"] = created_at
    record["identity_diff"] = diff
    record["saved_images"] = saved_images

    path = feedback_path(root)
    with _WRITE_LOCK:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        total = len(load_beta_records(root))

    return BetaFeedbackResponse(
        status="recorded",
        scan_id=scan_id,
        identity_diff_fields=list(diff.keys()),
        total_samples=total,
    )


def parse_slab_grade(value: str | None) -> float | None:
    """``"PSA 10"``->10.0, ``"BGS 9.5"``->9.5, ``"PSA <=7"``->7.0; RAW/blank -> None."""
    if not value:
        return None
    text = value.strip()
    if not text or text.upper().startswith("RAW"):
        return None
    match = _GRADE_NUM_RE.search(text)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def _pct(numerator: int | float, denominator: int) -> float:
    return round(100.0 * numerator / denominator, 2) if denominator else 0.0


def summarize_beta_feedback(data_dir: Path | None = None) -> BetaSummaryResponse:
    """Aggregate per-tester counts, field Top-1 accuracy, crop, grade MAE, EV agreement."""
    records = load_beta_records(data_dir)
    total = len(records)
    if total == 0:
        return BetaSummaryResponse()

    testers: dict[str, int] = {}
    field_hits = {field: 0 for field in ACCURACY_FIELDS}
    crop_clean = 0
    verdict_agree = 0
    grade_errors: list[float] = []

    for rec in records:
        tester = str(rec.get("tester_id") or "unknown")
        testers[tester] = testers.get(tester, 0) + 1

        predicted = rec.get("predicted_identity") or {}
        final = rec.get("final_identity") or {}
        if not isinstance(predicted, dict):
            predicted = {}
        if not isinstance(final, dict):
            final = {}
        for field in ACCURACY_FIELDS:
            if _identity_value(predicted, field) == _identity_value(final, field):
                field_hits[field] += 1

        if rec.get("crop_status", "CLEAN") == "CLEAN":
            crop_clean += 1
        if rec.get("verdict_agreement", "AGREE") == "AGREE":
            verdict_agree += 1

        actual = parse_slab_grade(rec.get("known_slab_grade"))
        if actual is not None:
            try:
                predicted_grade = float(rec.get("predicted_grade", 9))
            except (TypeError, ValueError):
                continue
            grade_errors.append(abs(predicted_grade - actual))

    graded = len(grade_errors)
    return BetaSummaryResponse(
        total_samples=total,
        testers=testers,
        field_accuracy_pct={f: _pct(h, total) for f, h in field_hits.items()},
        crop_clean_rate_pct=_pct(crop_clean, total),
        graded_slab_count=graded,
        grade_mae=round(sum(grade_errors) / graded, 3) if graded else None,
        grade_within_one_pct=(
            _pct(sum(1 for e in grade_errors if e <= 1.0), graded) if graded else None
        ),
        verdict_agreement_pct=_pct(verdict_agree, total),
    )
