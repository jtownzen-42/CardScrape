# CardScrape ML Pipeline (Phase 4 Custom Models)

This folder holds training and export utilities for shifting card boundary detection and physical defect detection (corner whitening, edge chipping, surface scratches) on-device using **Ultralytics YOLO26 (`yolo26n-seg`)** + **Google LiteRT (`com.google.ai.edge.litert:litert:2.3.2`)**.

## Why `yolo26n-seg.pt` (Instead of `yolo26n-obb.pt`)
1. **True Trapezoidal Perspective Geometry:** Handheld sports cards photographed at even a 4°–15° tilt are projective trapezoids, not rectangles. An oriented bounding box (`-obb`) clips corners or includes background strips, distorting centering ratios; a segmentation mask (`yolo26n-seg` with ProgLoss contour polishing) yields all 4 exact projective corners for homography warping.
2. **Clean Mobile NPU Execution:** OBB angle decoding introduces trigonometric `SIN`/`COS` ops that trigger CPU fallback on mobile LiteRT NPU delegates. Segmentation avoids angle trig inside the model graph.

## Recommended Verified Open Datasets (CC BY 4.0 / Public Domain)
- **Roboflow Universe — `workeats/card-grader-tvoab`** ([universe.roboflow.com/workeats/card-grader-tvoab](https://universe.roboflow.com/workeats/card-grader-tvoab), CC BY 4.0): 4 classes (`Card`, `Corner Wear`, `Edge Wear`, `Scratch`) — best starter defect dataset to combine with full-res Pixel 11 Pro macro corner crops.
- **Roboflow Universe — `tradingcards/trading-cards`** ([universe.roboflow.com/tradingcards/trading-cards](https://universe.roboflow.com/tradingcards/trading-cards), CC BY 4.0): 2 classes (`Trading Card`, `Autograph`) — bootstraps on-device card localization and visual `is_auto` signature detection.
- **Hugging Face — `davanstrien/loc-baseball-cards-folder`** (Public Domain): 2,123 vintage Library of Congress baseball cards for boundary segmentation & vintage OCR robustness.
- **Datasets to Avoid for Defect Training:** `samsilverman/PSA-Baseball-Grades` (all images resized to 150×200 px, destroying micro-defects, no license) and `GotThatData/sports-cards` (only 127 unlabeled JPGs — useful only as a small OCR smoke test).

## Workflow
1. Train a segmentation card detector (`yolo26n-seg.pt`) on `tradingcards/trading-cards` + cluttered desk/hand backgrounds for tilted/angled card capture.
2. Train a localized corner/edge/surface defect detector starting from `workeats/card-grader-tvoab` + full-res corner crops sliced by Android's `CardGeometryProcessor`.
3. Export to Google LiteRT (`.tflite`) with `w8a32` quantization (~3 MB) and place the output file in `android/app/src/main/assets/models/`.

## Quick Export
```bash
uv pip install "ultralytics[export-litert]"
python export_yolo26_litert.py --weights yolo26n-seg.pt --imgsz 640
```
