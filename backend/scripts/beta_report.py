"""Generate a Markdown beta-tester accuracy scorecard from feedback.jsonl.

Usage (from ``backend/``):
    uv run python scripts/beta_report.py [--data-dir beta_data] [--output report.md] [--top N]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.beta_telemetry import (  # noqa: E402
    BETA_DATA_DIR,
    load_beta_records,
    parse_slab_grade,
    summarize_beta_feedback,
)


def _fmt(value: float | None, suffix: str = "") -> str:
    return "n/a" if value is None else f"{value:.2f}{suffix}"


def _cell(value: Any) -> str:
    text = "—" if value is None or value == "" else str(value)
    return text.replace("|", "\\|").replace("\n", " ")


def build_report(data_dir: Path | None = None, top_n: int = 10) -> str:
    summary = summarize_beta_feedback(data_dir)
    records = load_beta_records(data_dir)

    lines: list[str] = ["# CardScrape Beta Accuracy Scorecard", ""]
    if summary.total_samples == 0:
        lines += ["_No beta samples recorded yet._", ""]
        return "\n".join(lines)

    lines += [
        "## Summary",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Total samples | {summary.total_samples} |",
        f"| Testers | {', '.join(f'{t} ({n})' for t, n in sorted(summary.testers.items()))} |",
        f"| Crop clean rate | {_fmt(summary.crop_clean_rate_pct, '%')} |",
        f"| EV verdict agreement | {_fmt(summary.verdict_agreement_pct, '%')} |",
        "",
        "## Field Top-1 Accuracy",
        "",
        "| Field | Accuracy |",
        "| --- | --- |",
    ]
    for field, pct in summary.field_accuracy_pct.items():
        lines.append(f"| {field} | {_fmt(pct, '%')} |")

    lines += [
        "",
        "## Grader Accuracy (known slabs)",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Graded slab samples | {summary.graded_slab_count} |",
        f"| Grade MAE | {_fmt(summary.grade_mae)} |",
        f"| Within ±1 grade | {_fmt(summary.grade_within_one_pct, '%')} |",
        "",
    ]

    def _miss_score(rec: dict[str, Any]) -> int:
        return len(rec.get("identity_diff") or {})

    misses = [r for r in records if _miss_score(r) > 0]
    misses.sort(key=_miss_score, reverse=True)
    lines += ["## Top Identity Misses", ""]
    if not misses:
        lines += ["_No identity corrections recorded._", ""]
    else:
        lines += [
            "| scan_id | tester | # fields | corrections |",
            "| --- | --- | --- | --- |",
        ]
        for rec in misses[:top_n]:
            diff = rec.get("identity_diff") or {}
            corrections = "; ".join(
                f"{field}: {_cell(v.get('predicted'))} → {_cell(v.get('final'))}"
                for field, v in diff.items()
                if isinstance(v, dict)
            )
            lines.append(
                f"| {_cell(rec.get('scan_id'))} | {_cell(rec.get('tester_id'))} "
                f"| {len(diff)} | {corrections} |"
            )
        lines.append("")

    grade_misses = []
    for rec in records:
        actual = parse_slab_grade(rec.get("known_slab_grade"))
        if actual is None:
            continue
        try:
            err = abs(float(rec.get("predicted_grade", 9)) - actual)
        except (TypeError, ValueError):
            continue
        if err > 1.0:
            grade_misses.append((err, rec))
    if grade_misses:
        grade_misses.sort(key=lambda item: item[0], reverse=True)
        lines += [
            "## Top Grade Misses (> ±1)",
            "",
            "| scan_id | predicted | actual | abs error |",
            "| --- | --- | --- | --- |",
        ]
        for err, rec in grade_misses[:top_n]:
            lines.append(
                f"| {_cell(rec.get('scan_id'))} | {_cell(rec.get('predicted_grade'))} "
                f"| {_cell(rec.get('known_slab_grade'))} | {err:.1f} |"
            )
        lines.append("")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=BETA_DATA_DIR)
    parser.add_argument("--output", type=Path, default=None, help="Write Markdown here (default: stdout)")
    parser.add_argument("--top", type=int, default=10, help="Number of top misses to list")
    args = parser.parse_args(argv)

    report = build_report(args.data_dir, top_n=args.top)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report, encoding="utf-8")
        print(f"Wrote beta scorecard to {args.output}")
    else:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
