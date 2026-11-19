# CardScrape — Master Architecture & Implementation Plan

> **Scope:** Personal power-collector Android app & local-first companion backend for scanning, identifying, pre-grading, comping, and evaluating grading ROI on **Big 4 US Sports Cards** (**MLB Baseball, NBA Basketball, NFL Football, NHL Hockey**).
>
> **Cost & API Philosophy:** **$0/month baseline** out of the box using on-device vision + free deep links + optional local VLMs (e.g., Ollama), paired with a **BYOK (Bring Your Own Key / Token)** drop-in provider layer so free-tier or paid API tokens can be added anytime via `.env` or the Android Settings screen without code changes.

---

## 1. System Architecture

Real-time camera tracking, capture quality checks, perspective flattening, OCR/barcode reading, interactive centering calipers, and the personal collection vault run **on-device** on Android. Heavy multimodal card identification, defect inference, market aggregation, and EV computation live behind a **thin Python FastAPI orchestrator** so API keys never ship inside the APK and providers can be swapped or upgraded independently.

```text
┌────────────────────────────────────────────────────────────────────────────┐
│                     ANDROID APP (Kotlin + Jetpack Compose)                 │
│                                                                            │
│  CameraX (PreviewView / CameraXViewfinder) + Gallery Picker                │
│        ├──► Quality Gate: Gyroscope tilt, Laplacian blur, glare detection  │
│        ├──► OpenCV Android SDK: 4-corner contour + perspective warp        │
│        │    (2.5" x 3.5" canonical plane) + 4 full-res corner crops        │
│        ├──► Ultralytics YOLO26n-OBB (LiteRT .tflite, Phase 4 drop-in)      │
│        ├──► ML Kit Text v2 & Barcode ──► Quick OCR + PSA/BGS slab cert     │
│        ├──► Interactive Centering Calipers & Offline Grade/Ceiling Engine  │
│        └──► SQLite Collection Vault ──► Local scans, comps & portfolio EV  │
└───────────────────────────────┬────────────────────────────────────────────┘
                                │ HTTPS / LAN HTTP (warped images + crops + OCR)
                                ▼
┌────────────────────────────────────────────────────────────────────────────┐
│                   BACKEND ORCHESTRATOR (Python FastAPI)                    │
│                                                                            │
│  1. Identification Cascade                                                 │
│     ├─ Slab Cert? ──► Official PSA Public API (/cert/GetByCertNumber)      │
│     ├─ Local VLM? ──► OpenAI-compatible local VLM (e.g., Ollama, $0)      │
│     ├─ Cloud VLM? ──► Gemini Multimodal (strict JSON schema) / CardSight   │
│     └─ Fallback?  ──► Big-4 Offline OCR Heuristic Parser ($0, zero keys)   │
│                                                                            │
│  2. Pre-Grading Engine                                                     │
│     ├─ Centering: Deterministic L/R & T/B math vs PSA/BGS/SGC/CGC ceilings │
│     ├─ Corners/Edges: High-res crop analysis (Ximilar AI / Gemini / YOLO)  │
│     └─ Surface: Flat + optional 15° raking-light shot ──► Grade Prob. Dist │
│                                                                            │
│  3. Market & Comps Aggregator (Pluggable Adapters)                         │
│     ├─ Current Active: Official eBay Browse API (Cat 261328, Raw/Graded)   │
│     ├─ Past Sold: SportsCardsPro / PriceCharting API (+ Ximilar optional)  │
│     ├─ Always-Free ($0): Pre-filled 130point.com & eBay Sold deep links    │
│     └─ Comp Hygiene: Strip lots/reprints/breaks + IQR outlier trimming     │
│                                                                            │
│  4. Grading ROI / EV Decision Engine                                       │
│     └─ Grade probability matrix + Raw/Graded comps + editable grader fees  │
│        ──► GRADE_IT / BORDERLINE_GEM_OR_BUST / KEEP_RAW / INSUFFICIENT     │
└────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Technology Stack (Late 2026)

| Layer | Choice | Notes |
| :--- | :--- | :--- |
| **Android Build & Language** | **Kotlin 2.2.10**, **AGP 9.1.1**, **Gradle 9.3.1**, **JDK 25** (Android Studio JBR) | AGP 9.x includes built-in Kotlin support (`org.jetbrains.kotlin.android` is omitted in app modules). |
| **Android UI** | **Jetpack Compose** + Material 3 + Navigation Compose | Declarative camera overlays, draggable centering calipers, EV verdict cards. |
| **Camera** | **CameraX 1.5.0** (`camera-core`, `camera-camera2`, `camera-lifecycle`, `camera-view`) + Photo Picker | Live viewfinder + high-res capture + emulator-friendly gallery import. |
| **On-Device CV** | **OpenCV Android SDK (`org.opencv:opencv` via Maven Central)** | 4-point contour detection, `warpPerspective`, Laplacian sharpness, glare ratio, corner crop slicing. |
| **On-Device OCR / Barcode** | **ML Kit Text Recognition v2 (`16.0.1`) & Barcode Scanning (`17.3.0`)** | Zero-cost offline reading of card numbers, copyright years, and slab barcodes. |
| **On-Device Custom ML** | **Google LiteRT** (`.tflite`) + **Ultralytics YOLO26** (`yolo26n-obb` / `yolo26n-seg`, `w8a32`) | End-to-end NMS-free rotated card & defect detection (~3 MB quantized). |
| **Backend API** | **Python + FastAPI + Pydantic v2 + httpx + Pillow** (managed with `uv`) | Async provider orchestration, deterministic math, unit/API tests via `pytest`. |
| **Optional Cloud/Local AI** | **Gemini API** (JSON schema) / **Local VLM** (Ollama) / **CardSight AI** / **Ximilar** | Strict BYOK: `$0` offline OCR parser always works when no keys are configured. |
| **Future Visual Scale-Out** | **DINOv3** + **SigLIP 2** + **Qdrant** or **PostgreSQL (`pgvector`)** + **PaddleOCR-VL** | Self-hosted catalog retrieval to eliminate per-scan visual API fees at scale. |

---

## 3. Reference GitHub Repositories & Open Datasets

| Subsystem | Repository / Resource | Usage in CardScrape |
| :--- | :--- | :--- |
| **Compose + CameraX + OpenCV Scanner** | [`pynicolas/FairScan`](https://github.com/pynicolas/FairScan) | Modern Jetpack Compose + CameraX + ML segmentation + OpenCV perspective correction architecture. |
| **Kotlin Crop Overlay + ML Kit** | [`ujjawal200/Document-Scanner`](https://github.com/ujjawal200/Document-Scanner), [`tony-xlh/Document-Scanner-Jetpack-Compose`](https://github.com/tony-xlh/Document-Scanner-Jetpack-Compose) | Auto-edge detection, interactive 4-corner Compose canvas handles, perspective flattening, OCR flow. |
| **Rotated Card & Defect Detection** | [`ultralytics/ultralytics`](https://github.com/ultralytics/ultralytics) (**YOLO26**) | Train `yolo26n-obb` / `yolo26n-seg` and export to LiteRT (`format="litert"`, `quantize="w8a32"`). |
| **Visual Card Embeddings** | [`matteot11/open-card-collector`](https://github.com/matteot11/open-card-collector), [`lo-calvin/Trading-Card-Scanner`](https://github.com/lo-calvin/Trading-Card-Scanner) | YOLO OBB/Seg → DINOv3 / ResNet embeddings → vector similarity lookup adapted for Big 4 sports catalogs. |
| **Complex Typography OCR Fallback** | [`PaddlePaddle/PaddleOCR`](https://github.com/PaddlePaddle/PaddleOCR) (**PaddleOCR-VL**) | Secondary OCR for chrome/foil stamps, vertical player names, and dense stat backs. |
| **Pre-Grading CV Blueprints** | [`u-siri-ous/KYC`](https://github.com/u-siri-ous/KYC), [`rthorst/mint_condition`](https://github.com/rthorst/mint_condition), [`crimsonthinker/psa_pokemon_cards`](https://github.com/crimsonthinker/psa_pokemon_cards) | Subgrade decomposition (Centering, Corners, Edges, Surface) via border refinement & transfer learning. |
| **Centering Ceilings & ROI Math** | [`AbigailDavised/cardworthscanner-mcp`](https://github.com/AbigailDavised/cardworthscanner-mcp), [`NickPiscitelli/pokemon-card-analyzer`](https://github.com/NickPiscitelli/pokemon-card-analyzer) | Border ratio to PSA/BGS/CGC ceiling mappings and live centering overlay UX. |
| **Commercial Vision Client Patterns** | [`volosevych/card-grading-app`](https://github.com/volosevych/card-grading-app), [`Ximilar-com/cardloader`](https://github.com/Ximilar-com/cardloader) | Reference clients for async Ximilar AI Card Grader & Collectibles API integration. |
| **Annotated Defect Datasets** | **Roboflow Universe** (`Card Grader`, `Trading Card Detection`, `Corner Detection`) & **Hugging Face** | Labeled datasets for `corner-wear`, `edge-chipping`, `whitening`, `surface-scratch`, and `crease`. |

---

## 4. Core Functional Pipelines

### A. Dual-Side + Raking-Light Scanning Pipeline
1. **Front Capture:** Live 2.5:3.5 alignment box, gyroscope tilt indicator (warn if > 8°), Laplacian sharpness score, glare percentage check.
2. **Back Capture:** Essential for sports cards because card number, copyright year, set branding, and serial numbering (`24/99`) usually live on the back; also supplies back centering.
3. **Optional 15° Raking-Light Surface Pass:** Captures angled light reflections to surface refractor dimples, roller marks, and hairline scratches invisible head-on.
4. **Local Pre-Processing:** OpenCV flattens the card and extracts **4 full-resolution 256×256 corner crops** before downscaling the full card image for optional cloud upload.

### B. Big 4 Sports Card Identification & Parallel Disambiguation
1. **Slab Fast-Path:** If a cert number/barcode is scanned, query the official **PSA Public API** (`GET https://api.psacard.com/publicapi/cert/GetByCertNumber/{certNumber}`).
2. **Cascade ID:** `Local VLM (Ollama)` → `Gemini Multimodal (JSON schema)` → `CardSight AI` → `Offline Big 4 OCR Heuristic Parser` (`$0`, always works offline).
3. **1-Tap Parallel Picker:** Modern sports sets (Prizm, Optic, Topps Chrome, Select) have dozens of parallels with 10×–100× price swings. The detail view presents quick-tap parallel pills (`Base`, `Silver Prizm`, `Holo`, `Refractor`, `Gold /10`, etc.) and editable fields before running comps.

### C. Pre-Grading & Centering Standards
Centering compares opposing border widths (worst axis governs):
- **PSA:** `10` requires Front ≤ `55/45` & Back ≤ `75/25`; `9` allows Front ≤ `60/40` & Back ≤ `90/10`.
- **BGS:** `10 Black Label` = `50/50`; `9.5 Gem Mint` ≤ `60/40`.
- **CGC:** `10 Pristine` ≤ `55/45`; `10 Gem Mint` ≤ `60/40`.
- **SGC:** `10 Pristine` ≤ `52/48`; `10 Gem Mint` ≤ `55/45`; `9.5` ≤ `60/40`.

The pre-grader outputs **subgrades** (Centering, Corners, Edges, Surface), **grade ceilings** across all four graders, a **grade probability distribution** (`P(PSA 10)`, `P(PSA 9)`, `P(PSA 8)`, `P(<=7)`), and confidence level (higher when back + raking-light photos are provided).

### D. Market Search (Current Active + Past Sold, Graded & Ungraded)
Because **eBay decommissioned the Finding API (`findCompletedItems`)** and restricts the **Marketplace Insights API** to enterprise partners:
1. **Current Market (Active):** **eBay Browse API** (`EBAY_CLIENT_ID`/`EBAY_CLIENT_SECRET`, Sports Trading Cards category `261328`) for live Raw vs. Graded floors and active listings.
2. **Past Sold Comps (Graded + Ungraded):** **SportsCardsPro / PriceCharting API** (`SPORTSCARDSPRO_API_TOKEN`) for historical sold values across Ungraded/Raw, Grade 8, Grade 9, Grade 9.5, PSA 10, and BGS 10, plus optional **Ximilar Price Search**.
3. **Always-Free `$0` Baseline:** Pre-built **130point.com** (true accepted Best Offers + auction houses) and **eBay Sold** query links for Raw, PSA 10, and PSA 9, plus manual sold-comp entry on-device for offline EV calculation.
4. **Comp Hygiene:** Automatically append negative filters (`-lot -reprint -rp -break -digital -custom -mystery`), separate raw vs. slabbed queries, and compute IQR-trimmed medians.

### E. "Worth Grading?" Expected Value (EV) Math
```text
EV_graded     = sum( P(grade_g) * MedianSold(grade_g) )
Net_EV_grade  = EV_graded * (1 - selling_fee) - (grading_fee + amortized_shipping + upcharge)
Net_Raw       = MedianSold(Raw) * (1 - selling_fee)
Advantage     = Net_EV_grade - Net_Raw
```
- **Defaults (User-Editable in App & Backend):** PSA Value `$39.99` (cap `$500`), PSA Standard `$59.99` (cap `$1,000`), PSA Priority `$79.99` (cap `$1,500`), SGC `$50.00`, CGC `$15.00`, BGS `$35.00`, round-trip insured shipping amortized by batch size, selling fee `13.25%` (or `0%` in *Personal Collection / Hold* mode).
- **Verdicts:** `GRADE_IT`, `BORDERLINE_GEM_OR_BUST`, `KEEP_RAW`, `INSUFFICIENT_COMPS`.

---

## 5. Phased Build Roadmap

| Phase | Deliverables | Status |
| :--- | :--- | :--- |
| **Phase 0: Bootstrap** | Git repo, `PLAN.md`, `.gitignore`, `.env.example`, `uv` FastAPI scaffold, AGP 9.1.1 / Gradle 9.3.1 Compose app shell | **Implemented in this scaffold** |
| **Phase 1: Scanner + Card ID** | CameraX + Gallery import, gyro tilt + blur/glare gate, OpenCV 4-point warp + 4 corner crops, ML Kit OCR/Barcode, BYOK cascade (`/identify`), Parallel picker UI | **Implemented in this scaffold** |
| **Phase 2: Market Comps** | Pluggable eBay Browse + SportsCardsPro + Ximilar adapters, comp cleaner/IQR median, Raw vs Graded display, free 130point/eBay Sold deep links | **Core adapter & UI wired; plug tokens to go live** |
| **Phase 3: Pre-Grader & ROI** | Deterministic PSA/BGS/SGC/CGC centering calipers, subgrade probability matrix, EV calculator with editable fees, SQLite Collection Vault | **Implemented in this scaffold** |
| **Phase 4: Custom ML & Scale-Out** | Fine-tune `yolo26n-obb` & defect detector on Roboflow/custom sports-card crops -> LiteRT `.tflite` in `assets/models/`; optional DINOv3 + `pgvector`/Qdrant catalog | **Starter scripts in `ml/`; ready for training** |
