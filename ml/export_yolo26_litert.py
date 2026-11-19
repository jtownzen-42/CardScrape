"""Export a fine-tuned Ultralytics YOLO26 segmentation model to Google LiteRT (.tflite) for Android.

Defaults to `yolo26n-seg.pt` instead of `yolo26n-obb.pt` because segmentation masks:
1. Preserve true 4-corner trapezoidal perspective distortion when cards are photographed at a tilt.
2. Avoid mobile NPU delegate fallbacks caused by OBB trigonometric (`SIN`/`COS`) decoding ops.
"""

from __future__ import annotations

import argparse
from pathlib import Path


def export_model(weights: str, imgsz: int, quantize: str, output_dir: Path) -> None:
    from ultralytics import YOLO

    model = YOLO(weights)
    exported_path = model.export(
        format="litert",
        imgsz=imgsz,
        quantize=quantize,
    )
    print(f"Exported LiteRT model to: {exported_path}")
    print(f"Copy the .tflite file to: {output_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export YOLO26 segmentation weights to LiteRT .tflite (avoids OBB SIN/COS NPU fallback)"
    )
    parser.add_argument(
        "--weights",
        default="yolo26n-seg.pt",
        help="Path to YOLO26 .pt weights (default: yolo26n-seg.pt for trapezoid cards & clean LiteRT NPU execution)",
    )
    parser.add_argument("--imgsz", type=int, default=640, help="Input image size (640 for seg/detect)")
    parser.add_argument("--quantize", default="w8a32", help="Quantization mode (e.g. w8a32, int8)")
    parser.add_argument(
        "--android-assets",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "android" / "app" / "src" / "main" / "assets" / "models",
    )
    args = parser.parse_args()
    export_model(args.weights, args.imgsz, args.quantize, args.android_assets)


if __name__ == "__main__":
    main()
