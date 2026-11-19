# CardScrape ML Pipeline (Phase 4 Custom Models)

This folder holds training and export utilities for shifting card boundary detection and physical defect detection (corner whitening, edge chipping, surface scratches) on-device using **Ultralytics YOLO26** + **Google LiteRT**.

## Recommended Datasets
- **Roboflow Universe**: Search `Card Grader` (`corner-wear`, `edge-wear`, `surface-scratch`), `Trading Card Detection`, and `Corner Detection`.
- **Hugging Face Hub**: Sports card recognition datasets with front/back pairs.

## Workflow
1. Train an oriented bounding box (OBB) or segmentation card detector (`yolo26n-obb.pt` / `yolo26n-seg.pt`) for tilted/angled card capture on hands, mats, or desks.
2. Train a localized corner/edge defect detector on 256×256 full-res corner crops sliced by the Android `CardGeometryProcessor`.
3. Export to Google LiteRT (`.tflite`) with `w8a32` quantization (~3 MB) and place the output file in `android/app/src/main/assets/models/`.

## Quick Export
```bash
uv pip install "ultralytics[export-litert]"
python export_yolo26_litert.py --weights yolo26n-obb.pt --imgsz 640
```
