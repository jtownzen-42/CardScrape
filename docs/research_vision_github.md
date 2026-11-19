# CardScrape Vision, OCR & Open-Source GitHub Tech Research (2025–2026)

> **Scope:** Actionable computer vision, multimodal AI, OCR, and open-source GitHub engineering blueprint for **CardScrape** (Big-4 US sports cards: MLB, NBA, NFL, NHL; `$0/mo` local-first baseline + optional BYOK).
>
> **Target Hardware & Current Stack Audited:**
> - **Mobile:** Pixel 11 Pro (Android 17, Tensor NPU + AICore), Kotlin `2.2.10`, AGP `9.1.1`, Jetpack Compose (`compose-bom 2026.02.00`), CameraX `1.5.0`, OpenCV Android SDK `4.14.0`, ML Kit Text v2 (`16.0.1`) & Barcode (`17.3.0`).
> - **Backend PC:** Windows + FastAPI + `uv`, `rapidocr>=3.10.0` (PP-OCRv6 Small ONNX), `onnxruntime>=1.32.0`, `opencv-python-headless`, `rapidfuzz`, Gemini `3.8-flash` fallback, plus optional local GPU (**AMD Radeon RX 5700 XT, 8 GB VRAM, RDNA 1 / `gfx1010`**) or CPU.

---

## Executive Summary: Top 5 Highest-Impact Findings

1. **RX 5700 XT (`gfx1010`) Local VLM Breakthrough — Use Vulkan, Not ROCm:** Official AMD ROCm on Windows dropped RDNA 1 (`gfx1010`), causing silent CPU fallback or hipBLAS/Tensile failures. Running **Ollama with `OLLAMA_VULKAN=1`** or **`ggml-org/llama.cpp` (`llama-server.exe --device Vulkan0 -ngl 999`)** unlocks full RX 5700 XT GPU acceleration (~15–30+ tok/s) over standard AMD Adrenalin Vulkan 1.3+ drivers. The 8 GB VRAM sweet spots for multi-image sports-card ID & parallel/defect critique are **`Qwen3-VL-4B-Instruct`** (`qwen3-vl:4b`, Apache 2.0) and **`Gemma 4 E4B`** (`gemma4:e4b`, Apache 2.0, native SigLIP 2 variable-aspect-ratio vision).
2. **Pixel 11 Pro Zero-Cost On-Device Multimodal AI via AICore & LiteRT-LM:** Android's **ML Kit GenAI Prompt API (`com.google.mlkit:genai-prompt:1.0.0-beta4`)** runs system-managed **Gemini Nano** via AICore with **native `ImagePart(bitmap)` multimodal input** and **`@Generable` typed structured output** — `$0/mo`, offline, and **0 MB APK bloat**. For open-weights offline control, **Google AI Edge `LiteRT-LM`** (`com.google.ai.edge.litertlm:litertlm-android`) runs **Gemma 4 E2B / E4B** directly on Pixel hardware (~1.5–2.5 GB RAM).
3. **Fixing Fragile Segmentation & Borderless Card Centering:** CardScrape's current `CardGeometryProcessor.kt` relies on perimeter LAB/Otsu masking (breaks on textured mats, hands, light cards on light desks) and 1D Sobel margin argmax (breaks completely on borderless cards like Panini Select/Mosaic/Stadium Club). Upgrading to **LiteRT `2.3.2` (`CompiledModel`)** running **`YOLO26n-seg`** (NMS-free, DFL-removed, avoids `-obb` trigonometric `SIN`/`COS` NPU fallback ops) or **`pynicolas/FairScan`**'s DeepLabV3Plus-MobileNetV2 model solves cluttered surfaces, while **`verlab/accelerated_features` (XFeat)** / **`cvg/LightGlue`** template homography measures exact **print-shift centering** even on zero-border cards.
4. **Replacing Naive Whitening & Hardcoded Surface Scores (`grading_provider.py`):** CardScrape's current offline fallback flags `(sat < 35) & (val > 215)` near Canny edges (triggering false positives on white-bordered sets like Topps Flagship/Heritage and on chrome glare) and hardcodes `surface_score = 9.0`. Combining **adaptive border-color CIELAB ΔE whitening**, **sub-pixel corner-apex recession fitting**, **directional print-line Hough/top-hat filtering**, **2–4 angle raking-light photometric difference / `SDM-UniPS` normal maps**, **`AnomalyDINO`** few-shot patch anomaly heatmaps, and optional **`$15` cross-polarization** unlocks genuine `$0` pre-grading.
5. **Upgrading OCR & Self-Hosted Visual Retrieval:** `RapidOCR >= 3.10.0` defaults to PP-OCRv6 Small; enabling **`Global.use_cls=True`**, optional **PP-OCRv6 Medium (34.5M)**, and **`onnxruntime-directml`** (DirectML on RX 5700 XT) immediately improves tiny copyright footers, serial numbers (`/99`), and rotated vertical player names. For complex backs or stylized foil typography, **`PaddleOCR-VL-1.6-GGUF`** (~0.9B, 96.33% OmniDocBench v1.6 SOTA) runs in ~1 GB VRAM via `llama-server` Vulkan. Longer term, **`DINOv3`** + **`SigLIP 2 NaFlex`** + **`sqlite-vec`** enables zero-server visual catalog lookup directly inside CardScrape's SQLite stack.

---

## 1. Card Identification, Visual Retrieval & Parallel/Refractor Classification

### 1.1 Vision Foundation Embedders (2025–2026 SOTA)

For Big-4 sports cards, visual retrieval must separate cards sharing identical templates, layouts, and player poses while distinguishing subtle color borders, foil diffraction textures, and cropped action photos.

| Model Family | Primary Modality | Key Architectural Strengths (2025–2026) | Native 2.5:3.5 Aspect Ratio? | License | Local Windows / RX 5700 XT Path |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **DINOv3** ([Meta AI, Aug 2025, arXiv:2508.10104](https://arxiv.org/abs/2508.10104); [`facebookresearch/dinov3`](https://github.com/facebookresearch/dinov3)) | Pure Vision (Self-Supervised) | Distilled from ViT-7B into **ViT-S/16, ViT-B/16, ViT-L/16** and **ConvNeXt (Tiny/Small/Base/Large)**; RoPE + register tokens; SOTA dense local patch features for exact artwork, printing, and foil matching | Supports non-square RoPE inputs | **Custom DINOv3 License** *(personal/research OK; check restrictions before commercial use)* | Hugging Face `transformers` (`facebook/dinov3-*`), `timm`, or ONNX (`onnx-community`, `kornia/dinov3`) + `onnxruntime-directml` |
| **SigLIP 2** ([Google DeepMind, Feb 2025, arXiv:2502.14786](https://arxiv.org/abs/2502.14786)) | Vision + Multilingual Text | Sigmoid contrastive + self-distillation + LocCa localization; well-calibrated cosine thresholds; joint text-to-image + image-to-image retrieval (`google/siglip2-base-patch16-*`, `so400m`) | **Yes via `NaFlex`** (`google/siglip2-*-naflex`) — zero squashing of 2.5:3.5 cards | **Apache 2.0** | `transformers`, `timm`, [`mlfoundations/open_clip`](https://github.com/mlfoundations/open_clip) *(note: fixed-res variants export cleaner to static ONNX than dynamic NaFlex)* |
| **OpenCLIP** ([`mlfoundations/open_clip`](https://github.com/mlfoundations/open_clip)) | Vision + Text | Unified interface for SigLIP 2, MetaCLIP, ViT-SO400M, ConvNeXt-XXLarge; easy zero-shot text prompts for parallels (`"gold refractor border"`, `"silver prizm holographic foil"`) | Model-dependent (NaFlex supported) | **MIT** (code) / per-checkpoint | PyTorch CPU / DirectML ONNX |
| **MobileCLIP2** ([`apple/ml-mobileclip`](https://github.com/apple/ml-mobileclip), TMLR 2025) | Vision + Text (Mobile) | Reinforced multi-modal distillation; ultra-fast mobile latency for on-device Android embedding if moving retrieval to phone | Fixed square (256×256) | **Apple Sample Code License** | Exportable to LiteRT / ONNX for Android |

**Recommendation for CardScrape:**
- Use **DINOv3 (`ViT-B/16` or `ConvNeXt-Small`)** as the primary **image-to-image visual fingerprint** (unmatched dense local fidelity for distinguishing photo variations, SSPs, and printings).
- Pair with **SigLIP 2 (`google/siglip2-base-patch16-naflex` or `so400m`)** when you need **zero-shot cross-modal queries** (combining visual scan + OCR text hints like `"2024 Topps Chrome Elly De La Cruz"`) or clean Apache 2.0 commercial licensing.

### 1.2 Zero-Server Local Vector Indexing (`$0/mo` Fit)

CardScrape already uses SQLite (`.comps_cache.db` on backend, SQLite Vault on Android). Avoid running a heavyweight Docker container just for personal-scale card embeddings:
- **[`asg017/sqlite-vec`](https://github.com/asg017/sqlite-vec) (MIT / Apache 2.0):** Pure-C SQLite extension (`vec0` virtual tables) supporting float32, int8, and binary quantized embeddings directly inside a single `.db` file in Python (and portable across platforms). Effortlessly handles 100k–500k card embeddings with SQL pre-filtering (`WHERE sport = 'BASEBALL' AND year = 2024`).
- **[`unum-cloud/usearch`](https://github.com/unum-cloud/usearch) (Apache 2.0):** Ultra-fast single-file memory-mapped HNSW index (C++/Python bindings, `f16`/`i8`/binary quantization) when scaling past 500k+ reference images.
- **Qdrant Local Mode / FAISS:** Good scale-out options if CardScrape later indexes millions of TCDB/catalog images with filtered payload search.

### 1.3 Verified Open-Source Visual Retrieval Repositories on GitHub

| Repository | Architecture & Tech Stack | What CardScrape Should Borrow |
| :--- | :--- | :--- |
| **[`matteot11/open-card-collector`](https://github.com/matteot11/open-card-collector)** | **YOLO OBB** card detector + fine-tuned **DINOv3** embedder + local vector retrieval (MTG/Pokémon prototype) | Best modern 2025–2026 architectural reference for CardScrape's Phase 4 self-hosted catalog pipeline: rotated crop → DINOv3 embedding → top-$k$ candidate retrieval → OCR/metadata re-ranking. |
| **[`lo-calvin/Trading-Card-Scanner`](https://github.com/lo-calvin/Trading-Card-Scanner)** | Qualcomm AI **YOLOv11-Segmentation** + **ResNet50** embeddings + local vector DB + pricing lookup (Python/Streamlit) | Clean end-to-end segmentation → embedding → sub-second lookup pattern; swap ResNet50 for DINOv3/SigLIP 2 for vastly stronger fine-grained sports-card separation. |
| **[`Ximilar-com/cardloader`](https://github.com/Ximilar-com/cardloader)** | Tauri 2 (Rust) + React desktop bulk scanner; auto-orientation, front/back pairing, Ximilar ID + grading integration | Reference UX and state machine for batch front/back card pairing and async grading API integration (complements CardScrape's existing Ximilar adapter in `grading_provider.py`). |
| **[`jmtrafny/card-scanner`](https://github.com/jmtrafny/card-scanner)** | OpenCV + Tesseract desktop batch cropper and organizer | Lightweight reference for batch-scan file naming and deskew workflows. |

### 1.4 Local VLMs on AMD RX 5700 XT (8 GB VRAM, `gfx1010`, Windows) & CPU

CardScrape's `backend/app/providers/vision_provider.py` and `grading_provider.py` already speak OpenAI-compatible `/v1/chat/completions` (`LOCAL_VLM_BASE_URL`), currently defaulting `local_vlm_model` in `backend/app/config.py` to `"qwen2.5vl"`.

#### Critical Hardware Finding: Bypass ROCm on `gfx1010` — Use Vulkan!
- **Why ROCm Fails Here:** AMD's official Windows ROCm stack targets RDNA 2 (`gfx1030`, RX 6000+) and newer. On an **RX 5700 XT (RDNA 1 / `gfx1010`, 8 GB GDDR6)**, standard ROCm Ollama builds return empty supported GPU arrays (`[]`), crash on missing `gfx1010` Tensile kernels, or silently fall back to CPU. `HSA_OVERRIDE_GFX_VERSION="10.1.0"` workarounds are fragile and primarily Linux-only.
- **Working Zero-Hack Solution #1 — Ollama Vulkan Backend (`OLLAMA_VULKAN=1`):** Modern Ollama includes a `llama.cpp`-derived Vulkan compute backend that runs natively on RX 5700 XT via standard AMD Adrenalin Vulkan 1.3+ drivers:
  ```powershell
  # Set permanently in Windows System Environment Variables, or test in PowerShell:
  $env:OLLAMA_VULKAN = "1"
  $env:GGML_VK_VISIBLE_DEVICES = "0"
  ollama serve

  # In a second terminal — pull one of the 8 GB VRAM sweet-spot VLMs:
  ollama pull qwen3-vl:4b
  # or:
  ollama pull gemma4:e4b
  ```
- **Working Zero-Hack Solution #2 — [`ggml-org/llama.cpp`](https://github.com/ggml-org/llama.cpp) Vulkan (`llama-server.exe`):** Download `llama-bin-win-vulkan-x64.zip` for explicit control over layer offloading (`-ngl 999`), context cap (`-c 8192`), and vision projector (`--mmproj`), exposing a drop-in OpenAI-compatible server for CardScrape's `LOCAL_VLM_BASE_URL=http://127.0.0.1:8080`:
  ```powershell
  llama-cli.exe --list-devices  # confirm Vulkan0 = AMD Radeon RX 5700 XT
  llama-server.exe -m qwen3-vl-4b-instruct-q4_k_m.gguf `
    --mmproj mmproj-qwen3-vl-4b-f16.gguf `
    --device Vulkan0 -ngl 999 -c 8192 --port 8080
  ```

#### Local VLM Sizing Matrix for 8 GB VRAM (RX 5700 XT)

Remember that VLMs allocate VRAM for **(1) LLM weights + (2) Vision Encoder (`mmproj`, ~0.5–1.2 GB) + (3) Multi-image KV cache** (CardScrape sends up to 6 images in `grading_provider.py`: front, back, and 4 corner macros!).

| Model | License | Quantized Size (+ `mmproj`) | Fit on 8 GB RX 5700 XT | Sports-Card Suitability |
| :--- | :--- | :--- | :--- | :--- |
| **[`QwenLM/Qwen3-VL`](https://github.com/QwenLM/Qwen3-VL) — `Qwen3-VL-4B-Instruct`** (`qwen3-vl:4b`) | **Apache 2.0** | ~3.2–4.0 GB (`Q4_K_M`/`Q5_K_M`) | **Ideal sweet spot** (~15–30+ tok/s, ample KV headroom for 6 images at 8K ctx) | **#1 Recommended PC VLM.** Massive jump over Qwen2.5-VL in dynamic-res OCR, structured JSON compliance, spatial reasoning, and corner/parallel inspection. |
| **Gemma 4 E4B** (`gemma4:e4b`, Google DeepMind, 2026) | **Apache 2.0** | ~3.5–4.5 GB (effective 4B edge MoE) | **Ideal sweet spot** (fits cleanly in 8 GB VRAM; 128K context) | **#1 Co-Recommended PC VLM.** Native **SigLIP 2** variable-aspect-ratio vision encoder (no 2.5:3.5 distortion!), optional reasoning mode, Apache 2.0. |
| **Gemma 4 E2B** (`gemma4:e2b`) / **`Qwen3-VL-2B-Instruct`** (`qwen3-vl:2b`) | **Apache 2.0** | ~1.8–2.5 GB | **Effortless** (also fast on CPU-only PCs) | Best ultra-low-latency / CPU-fallback local VLMs. |
| **`Qwen3-VL-8B-Instruct`** (`qwen3-vl:8b`) | **Apache 2.0** | ~5.0–5.8 GB + `mmproj` (~6.5+ GB) | **Tight / Borderline** — must cap context (`-c 4096`) and send max 2 images (front+back) to avoid RAM spill | Higher visual reasoning accuracy for front/back parallel ID; too tight for 6-image macro batches without offloading spillover. |
| **Gemma 3 4B / 12B QAT** (`gemma3:4b`, `gemma3:12b`) | Gemma License | 4B (~3.3 GB); 12B QAT (~8.1 GB — spills!) | 4B fits; 12B spills onto system RAM | Superseded in 2026 by **Gemma 4 E4B** (better vision + Apache 2.0). |
| **Qwen2.5-VL 3B / 7B** (`qwen2.5vl`) | Apache 2.0 (3B/7B) | 3B (~2.5 GB); 7B (~5.5 GB+) | 3B fits; 7B tight | Current default in `backend/app/config.py:49` — upgrade recommended to `qwen3-vl:4b` or `gemma4:e4b`. |

### 1.5 Parallel & Refractor Color/Foil Classification Pipeline (Big-4 Sports Cards)

In Panini Prizm, Optic, Select, Mosaic, and Topps Chrome/Bowman Chrome, a **Base** card vs. **Silver Prizm / Refractor** vs. **Gold /10 / Blue /150 / Mojo / Wave / Cracked Ice** parallel share 100% identical artwork and player text while differing by **10×–100×** in market value. Pure OCR and naive whole-card embeddings miss this.

**Recommended 4-Signal Local Parallel Classifier (`$0/mo`):**
1. **Back Serial-Number & Text Anchor (Already Partially Wired):** Extract `/10`, `/25`, `/49`, `/50`, `/75`, `/99`, `/150`, `/199`, `/299`, `"PRIZM"`, or `"REFRACTOR"` stamps from back PP-OCRv6 crops (`ocr_engine.py`) and cross-check against set parallel tables (e.g., from TCDB checklists) to shrink candidate parallels from 40+ down to 1–3!
2. **White-Balanced Border & Background CIELAB Chromaticity:** Using the aligned front card, mask out the interior player portrait (center 60%) and sample the outer border/frame strip in CIELAB (`L*, a*, b*`). Calibrate white balance using neutral card-back cardstock (or white brand logo pixels) to separate **Gold/Yellow** (`+b*`), **Blue/Aqua/Teal** (`-b*`), **Red/Pink/Ruby** (`+a*`), **Green/Emerald** (`-a*`), **Purple/Violet** (`+a*, -b*`), **Orange** (`+a*, +b*`), **Black** (low `L*`), and **Sepia/Bronze**.
3. **Two-Angle Differential Iridescence Test (Silver Prizm / Refractor vs. Base):** CardScrape's `ScanScreen.kt` already captures both a **Flat Front** and an optional **15° Raking-Light** shot! Register the raking shot onto the flat front via **XFeat / LightGlue homography** and compute pixel-wise hue variance $\Delta H$ and chroma shift $\Delta C^*$ across the border/foil region:
   - **Matte / Non-Refractor Base:** Specular intensity shifts slightly, but border hue stays invariant ($\text{Var}(\Delta H) \approx 0$).
   - **Silver Prizm / Chrome Refractor / Holo:** Diffraction grating creates rainbow spectral bands whose hue shifts sharply with angle ($\text{Var}(\Delta H) \gg \text{threshold}$).
4. **Spatial Texture Descriptors + VLM / Linear-Probe Verification:** Compute **2D FFT radial/angular energy peaks** and **Gabor filter bank responses** on the homography-aligned border strip to distinguish geometric foil etchings (**X-Fractor** orthogonal grid peaks, **Wave/Shimmer/Mojo** periodic sinusoidal peaks, **Cracked Ice / Pulsar** multi-scale isotropic high-frequency facets), then pass the cropped border strip + flat/raking pair + serial hint to `Qwen3-VL-4B` / `Gemma 4 E4B` (or a lightweight DINOv3 linear probe trained on 10–20 examples per finish).

---

## 2. Automated Card Boundary Segmentation & Centering Measurement

### 2.1 Audit of CardScrape's Current Implementation (`CardGeometryProcessor.kt`)

Inspecting `android/app/src/main/java/com/cardscrape/app/vision/CardGeometryProcessor.kt` reveals three concrete precision bottlenecks:
1. **Fragile Heuristic Segmentation (`detectByForegroundColorMask`, lines 378–471):** Computes LAB distance from the mean color of the outer 4% border strip and applies global Otsu thresholding. Fails on **wood-grain desks, patterned playmats, fingers holding a card, penny sleeves/toploaders with glare, and white-bordered cards on light desks**.
2. **1D Sobel Centering Heuristic (`estimateCenteringPct`, lines 265–343):** Searches for the single highest Sobel-X/Y column/row gradient mean in `2.5%–18%` margins. Fails catastrophically on **borderless / full-bleed modern cards** (Panini Select, Mosaic, Flawless, Topps Stadium Club, Gallery) and triggers false border locks on dark player uniforms, team banners, or chrome refractor reflections near the edge.
3. **Downscaled Auto Corner Crops (`processCardBitmap`, lines 182–210):** Perspective warp outputs `750×1050` px, and `sliceCornerCrops` slices `22% × 18%` (`165×189` px) from that downscaled image. When users skip manual corner macro shots, full 12 MP–50 MP Pixel 11 Pro sensor detail is discarded before corner crops are extracted! *(Fix: slice corner crops from the full-res input bitmap via sub-region perspective transforms using the inverse/scaled homography matrix.)*

### 2.2 On-Device Segmentation & Corner Detection Models (Android + LiteRT)

| Model / Repo | Architecture | Output Representation | Android Runtime & Size | Best Use in CardScrape |
| :--- | :--- | :--- | :--- | :--- |
| **[`ultralytics/ultralytics`](https://github.com/ultralytics/ultralytics) — YOLO26 (`yolo26n-seg` / `yolo26n-obb`)** ([arXiv:2509.25164](https://arxiv.org/abs/2509.25164), Sept 2025 / Jan 2026) | Edge-first **NMS-free** end-to-end dual-head CNN; **DFL removed** (cleaner INT8/w8a32 quant), **ProgLoss** contour polishing, **STAL** small-target assignment, **MuSGD** optimizer | Instance mask (`-seg`) or oriented `[cx,cy,w,h,angle]` (`-obb`) | **LiteRT `2.3.2`** (`format="litert"`, `quantize="w8a32"` or `"int8"`); ~3 MB | **Primary Phase 4 detector.** Prefer **`yolo26n-seg`** over `-obb` for card boundaries! *(See NPU & perspective-warp gotcha below.)* |
| **[`pynicolas/FairScan`](https://github.com/pynicolas/FairScan)** + **[`pynicolas/fairscan-segmentation-model`](https://github.com/pynicolas/fairscan-segmentation-model)** | **DeepLabV3Plus + MobileNetV2** encoder trained specifically for offline Android document/card boundary segmentation | Pixel edge/document mask → OpenCV 4-point quad + perspective warp | Quantized **LiteRT (`.tflite`)**, native **Jetpack Compose + CameraX + OpenCV** app | **Fastest drop-in blueprint for `CardGeometryProcessor.kt` & `ScanScreen.kt`!** Already matches CardScrape's exact Compose + CameraX + OpenCV stack. |
| **[`DocsaidLab/DocAligner`](https://github.com/DocsaidLab/DocAligner)** | Lightweight **`LCNet100` / `FastViT-T8` / `FastViT-SA24`** (`256×256` input) purpose-built for rectangular card/document corner heatmap regression | Direct 4-corner `(x, y)` coordinates | PyTorch → **ONNX (`onnxruntime-android`)** or LiteRT conversion | Excels on **cluttered/textured backgrounds** (hands, wood, cloth) where general masks fray at corners. |
| **FastSAM / EdgeSAM / [`ChaoningZhang/MobileSAM`](https://github.com/ChaoningZhang/MobileSAM) / SAM 2** | Promptable foundation segmenters: FastSAM (CNN/YOLO-seg), EdgeSAM (prompt-in-loop CNN, 30+ FPS mobile), MobileSAM (TinyViT), SAM 2 (heavy video/image transformer) | Arbitrary object / inner-art-box masks | ONNX Runtime / LiteRT (SAM 2 split encoder/decoder) | **Use SAM 2 on the PC backend** to auto-label thousands of card & inner-frame training masks for fine-tuning `yolo26n-seg`; use **FastSAM / EdgeSAM** only if interactive tap-to-segment inner frames is needed on Android. |

#### Critical Android Engineering Findings for YOLO26 + LiteRT (`ml/export_yolo26_litert.py` & `libs.versions.toml`)
1. **Verified Export Arguments:** CardScrape's `ml/export_yolo26_litert.py` uses `model.export(format="litert", imgsz=640, quantize="w8a32")` — confirmed valid in Ultralytics 2026 (`w8a32` = dynamic INT8 weights + FP32 activations; `quantize="int8"` / `w8a8` for full INT8 PTQ).
2. **Use the Modern LiteRT `CompiledModel` Maven Coordinates (not legacy `org.tensorflow:tensorflow-lite`):**
   ```kotlin
   // android/gradle/libs.versions.toml / app/build.gradle.kts
   implementation("com.google.ai.edge.litert:litert:2.3.2")
   implementation("com.google.ai.edge.litert:litert-gpu:2.3.2")
   ```
   Initialize with `CompiledModel(modelFile, CompiledModel.Options().apply { accelerators = listOf(Accelerator.GPU, Accelerator.CPU) })` (always include `Accelerator.CPU` fallback).
3. **Why `yolo26n-seg` Beats `yolo26n-obb` for Sports Card Capture:**
   - **Geometry:** Handheld cards photographed at even a 4°–15° tilt are **trapezoids** (perspective foreshortening), not true rectangles. An OBB rectangle clips two corners or includes background strips, poisoning centering math; a segmentation mask (`yolo26n-seg` with YOLO26's ProgLoss contour polishing) extracts all 4 true projective corners for an exact homography warp!
   - **Hardware Acceleration Gotcha:** OBB decoding relies on trigonometric operators (`SIN`, `COS`) that frequently trigger NPU compiler fallbacks on mobile delegates. Segmentation masks avoid angle trig in the model graph.

### 2.3 Verified Open-Source Card Centering & Grading GitHub Repos

| Repository | Focus & Tech Stack | Reusable Techniques for CardScrape |
| :--- | :--- | :--- |
| **[`u-siri-ous/KYC`](https://github.com/u-siri-ous/KYC)** *(Know Your Cards)* | Python, OpenCV, Keras/TensorFlow (`grader/refine.py`, `grader/valutator.py`) | Bitmask + iterative edge-refinement centering measurement and BGS-style subgrade decomposition (centering, corners, edges). |
| **[`rthorst/mint_condition`](https://github.com/rthorst/mint_condition)** | Sports trading card automated grader; **ResNet-18** trained from scratch on **90,000+ graded eBay card images** | Demonstrates training sports-card-specific condition classifiers directly on graded slab datasets (valuable blueprint for CardScrape's backend pre-grader calibration). |
| **[`crimsonthinker/psa_pokemon_cards`](https://github.com/crimsonthinker/psa_pokemon_cards)** | **U-Net** card cropper + 4-branch transfer-learning subgrade architecture (VGG16/ResNet/MobileNet) | Multi-branch subgrade fusion pattern (separating Centering, Corners, Edges, Surface branches before final grade prediction). |
| **[`AbigailDavised/cardworthscanner-mcp`](https://github.com/AbigailDavised/cardworthscanner-mcp)** | MCP server for PSA/BGS/CGC centering rules, grading thresholds, and valuation | Reference for grader ceiling rules and structured tool schemas. |
| **[`NickPiscitelli/pokemon-card-analyzer`](https://github.com/NickPiscitelli/pokemon-card-analyzer)** | Web/Canvas + TF.js/OpenCV border centering tool | Interactive perspective-corrected border caliper UX patterns. |
| **[`SeanWendlandt/DU_Capstone`](https://github.com/SeanWendlandt/DU_Capstone)** | Background removal + automated cropping + ResNet-50 condition classifier | Reference pipeline for automated crop-then-grade training. |
| **[`volosevych/card-grading-app`](https://github.com/volosevych/card-grading-app)** | React client for Ximilar AI Card Grader API | Reference async client handling Ximilar subgrade payloads. |
| **[`ujjawal200/Document-Scanner`](https://github.com/ujjawal200/Document-Scanner)** & **[`tony-xlh/Document-Scanner-Jetpack-Compose`](https://github.com/tony-xlh/Document-Scanner-Jetpack-Compose)** | Kotlin, CameraX, Jetpack Compose, OpenCV, ML Kit | Interactive draggable 4-corner quad adjustment handles in Compose Canvas (critical manual fallback when glossy sleeves confuse auto-quads). |

### 2.4 Solving Borderless Modern Cards: Template-Registration Print-Shift Centering

Modern sports cards (Panini Select, Mosaic, Flawless, Topps Stadium Club, Bowman Chrome full-bleed inserts) have **no rectangular outer border** — making edge-to-border pixel ratios meaningless without a reference layout. Automated optical graders (like TAG) solve this via **template registration (print-shift measurement)**:

1. **Illumination-Invariant Local Keypoint Matching:** Match the scanned, perspective-warped card against a clean reference image of the same card (or same set design template) using deep local features that ignore holographic sheen and color parallels:
   - **[`verlab/accelerated_features`](https://github.com/verlab/accelerated_features) (XFeat, CVPR 2024):** Ultra-lightweight CNN keypoint extractor & matcher — runs in **real time even on CPU / ONNX**, robust to foil reflections.
   - **[`cvg/LightGlue`](https://github.com/cvg/LightGlue) + SuperPoint (ICCV 2023):** Highest geometric matching precision under glare, skew, and color-parallel changes.
2. **RANSAC Homography Print-Shift Extraction:**
   - Compute RANSAC homography $H$ mapping reference artwork landmarks (player silhouette edges, team/brand logos, set typography) onto the scanned card plane (`cv2.findHomography(..., cv2.RANSAC, 3.0)`).
   - Project the ideal reference card outer corners $[(0,0), (W,0), (W,H), (0,H)]$ through $H$ onto the scanned card's physical outer frame.
   - The residual horizontal offset $\Delta x$ and vertical offset $\Delta y$ directly measure **factory cutting/registration shift** (e.g., $\Delta x = +1.5\%$ of card width maps directly to an equivalent `53/47` or `55/45` centering split even with zero borders!).
3. **Improved Single-Card Bordered Fallback (When No Reference Image Exists):** Upgrade `CardGeometryProcessor.kt`'s `estimateCenteringPct` from 1D Sobel argmax to **bilateral-filtered CIELAB gradient projection + symmetric opposing-edge pairing** (scoring candidate `(left_x, right_x)` pairs where `left_x + right_x` matches plausible total border width and left/right edge profiles have high structural correlation — eliminating false locks on jerseys/logos).

---

## 3. Corner, Edge & Surface Defect Detection

### 3.1 Audit of CardScrape's Current Offline Defect Engine (`grading_provider.py`)

Inspecting `backend/app/providers/grading_provider.py` (`_analyze_corners_opencv_fallback`, lines 164–241) exposes three critical flaws:
1. **White-Border & Chrome False Positives:** Flagging `(sat < 35) & (val > 215)` inside dilated Canny edges treats *every* clean white-bordered sports card (Topps Flagship, Heritage, Donruss, Hoops, vintage Topps) and specular chrome highlights as severe corner/edge whitening!
2. **Zero Corner-Shape Geometry Analysis:** A blunted, rounded, or dinged corner on a white-bordered card shows **zero whitening contrast** — it can only be caught geometrically.
3. **Hardcoded `surface_score = 9.0` Offline:** Currently ignores scratches, print lines, refractor dimples, creases, and the raking-light image entirely when cloud/local VLMs are offline.

### 3.2 Corner Micro-Whitening, Edge Chipping & Geometric Sharpness (`$0/mo` CV Upgrades)

1. **Adaptive Border-Color CIELAB $\Delta E$ Whitening Detector (Immediate Drop-In Fix):**
   - For each corner macro (`processCornerMacroBitmap` at 1200 px) and edge strip, first segment card foreground vs. background.
   - Sample the **interior border baseline color** $(L^*_{\text{ref}}, a^*_{\text{ref}}, b^*_{\text{ref}})$ in a band `12–30 px` inward from the physical card perimeter.
   - Only classify outer-rim pixels (`0–8 px` from perimeter) as **cardstock whitening/chipping** when:
     - The card's native border is *not* already bright white ($L^*_{\text{ref}} < 82$ or Chroma $C^*_{\text{ref}} > 12$), **AND**
     - Rim pixels spike sharply brighter and less saturated than the local baseline ($\Delta L^* > +18$, $\Delta C^* < -8$, $\Delta E_{76} > 22$).
   - Result: Eliminates false positives on white Topps/vintage cards while dramatically increasing sensitivity on dark/colored borders (1971 Topps Black, Upper Deck Young Guns, Prizm Black/Blue/Red, Optic colored parallels).
2. **Sub-Pixel Corner-Tip Curvature & Apex Recession (Catches Soft White Corners):**
   - Extract the physical card boundary contour inside each 1200 px macro corner crop.
   - Fit two straight lines $L_1, L_2$ via robust RANSAC (`cv2.fitLine(..., cv2.DIST_HUBER, ...)`) to the straight card edge segments `40–250 px` away from the corner tip.
   - Compute their theoretical razor-sharp intersection $P^* = L_1 \cap L_2$.
   - Measure **apex recession distance** $d_{\text{recess}} = \min_{p \in \text{contour}} \|p - P^*\|_2$ (normalized to card width in mm) and local tip radius of curvature. A PSA 10 factory cut has minimal, symmetric micro-radius; a dinged/soft/frayed corner exhibits measurable apex recession and asymmetric contour jitter even on pure white stock.
3. **YOLO26n-seg / YOLO26n-det Macro Defect Detector (Phase 4 On-Device/Backend):**
   - Fine-tune `yolo26n-seg` on Roboflow Universe datasets (`Card Grader`, `Corner Detection`) labeled with `corner-wear`, `whitening`, `edge-chipping`, `surface-scratch`, and `crease`.
   - YOLO26's **STAL (Small-Target-Aware Label Assignment)** specifically improves recall on tiny corner-tip fiber defects (5–20 px wide) compared to earlier YOLO generations.

### 3.3 Few-Shot Unsupervised Surface & Corner Anomaly Detection (`AnomalyDINO` & `Anomalib`)

Labeled sports-card surface defect datasets are scarce and fail to generalize across hundreds of wildly different Panini/Topps set designs. **Unsupervised / few-shot anomaly detection** solves this by training *only* on clean/mint reference samples:

- **[`dammsi/AnomalyDINO`](https://github.com/dammsi/AnomalyDINO) (WACV 2025, [arXiv:2405.14529](https://arxiv.org/abs/2405.14529)):** Uses frozen self-supervised ViT patch embeddings (DINOv2 `vit_small_patch14`, directly upgradable to **DINOv3**) with nearest-neighbor patch memory banks to generate pixel-level anomaly heatmaps from just **1–4 clean reference samples**!
- **[`open-edge-platform/anomalib`](https://github.com/open-edge-platform/anomalib) (Intel Open Edge Platform, Apache 2.0):** Production library integrating **AnomalyDINO**, **PatchCore**, and **EfficientAD** with built-in **ONNX / OpenVINO export** (runs fast on Windows CPU or RX 5700 XT via `onnxruntime-directml`).
- **Practical CardScrape Workflow:** Feed **photometric normal/gradient maps** (not raw specular RGB!) or aligned corner crops into `AnomalyDINO` / `PatchCore` to produce visual **defect overlay heatmaps** in `CardDetailScreen.kt` (showing the collector *exactly* where micro-scratches, dimples, or edge chips sit).

### 3.4 Chrome Refractor Scratches, Print Lines, Glare Removal & Multi-Angle Photometric Stereo (Pixel 11 Pro)

Chrome/Optic/Prizm surfaces act like optical mirrors: straight-on lighting hides shallow dimples and hairline scratches while creating blinding specular hot spots.

#### A. Print-Line & Micro-Scratch Classical Signal Processing (`$0/mo`, Pure OpenCV)
- **Factory Chrome Print Lines** are almost always strictly horizontal (0°) or vertical (90°) 1–3 px thin reflectance discontinuities spanning long spans of the card.
- Apply **multi-scale directional morphological Top-Hat & Black-Hat** (`cv2.MORPH_TOPHAT` / `cv2.MORPH_BLACKHAT` with elongated `1×25` and `25×1` kernels) on the luminance channel (or photometric slope map), followed by **Probabilistic Hough Line Transform (`cv2.HoughLinesP`)** or **0°/90° Radon projections**. Long straight low-amplitude streaks that cross distinct artwork color boundaries are classic print lines (unlike artwork edges, which stop at object silhouettes).

#### B. Glare Removal: Cross-Polarization + CameraX Bracketing + Deep Specular Removal
1. **Highest-ROI Hardware Upgrade ($10–$20 DIY — Cross-Polarization):**
   - Place a cheap **clip-on linear/circular polarizing filter (CPL)** over the Pixel 11 Pro camera lens and a **$5 linear polarizing film sheet** over an LED desk lamp / ring light rotated 90° perpendicular (crossed).
   - **Physics:** Directly reflected specular glare preserves the lamp's polarization and is blocked ~95% by the crossed lens polarizer, whereas diffuse light scattered by the card ink—and **scratches/scuffs that depolarize light**—pass right through! This is the single cleanest physical upgrade for chrome refractors and PSA/BGS acrylic slabs.
2. **CameraX Computational Exposure Bracketing & Manual Lock (Pixel 11 Pro, `$0` Code Upgrade):**
   - `ScanScreen.kt` already exposes an EV slider (`setExposureCompensationIndex`) and `CameraX 1.5.0`. Add **`Camera2Interop`** support for:
     - **3-Frame Rapid EV Bracket (`-2 EV`, `0 EV`, `+1 EV`)** with locked focus (`CONTROL_AF_MODE_OFF` + `LENS_FOCUS_DISTANCE`) and locked AWB: fuse unsaturated pixels from `-2 EV` into glare hotspots of `0 EV` (instant specular-reduced diffuse composite!).
     - **Explicit Ultrawide Macro Lens Lock** for the 4 dedicated corner slots (`ScanSlot.CORNER_*`) so Pixel 11 Pro uses its shortest minimum-focus-distance macro optics consistently instead of jittering between digital-crop main sensor and ultrawide macro.
3. **Deep Single-Image Specular Highlight Removal (Backend Python):**
   - **[`alberto-rota/UnReflectAnything`](https://github.com/alberto-rota/UnReflectAnything)** *(CVPR Oral, `pip install unreflectanything`)*: RGB-only specular highlight removal supervised in **DINOv3 feature space** — strong candidate for de-glaring glossy cards before OCR or VLM parallel ID.
   - **[`fu123456/TSHRNet`](https://github.com/fu123456/TSHRNet)** & **[`KosRud/SHIQ`](https://github.com/KosRud/SHIQ)**: Three-stage physics-based specular detection + diffuse reconstruction networks (PyTorch/OpenCV).
   - **[`Stable-X/StableDelight`](https://github.com/Stable-X/StableDelight)**: Diffusion-based reflection removal for extreme glare recovery on high-value cards (heavier compute; optional offline pass).
   - *Caution for OCR:* Always run OCR on **both** the raw/CLAHE image and any highlight-removed image (text-aware preservation), because aggressive inpainting can smear thin metallic serif fonts.

#### C. Multi-Angle Raking-Light & Smartphone Photometric Stereo (Inspired by TAG Optical Grading)
CardScrape's `ScanScreen.kt` (line 215) already enforces a `10°–25°` tilt window for its `RAKING` capture slot — you are halfway to industrial photometric surface inspection!
- **Tier A — Lightweight 2–4 Angle Photometric Difference Map (`$0/mo`, OpenCV + XFeat):**
  - Capture a **Flat Front** + **2–3 oblique raking-light shots** (e.g., card flat on desk under angled lamp rotated 0°/90°/180°, or phone tilted at 15° from top and left).
  - Register all raking frames onto the canonical `750×1050` Flat Front via **XFeat / LightGlue homography**.
  - Normalize local exposure and compute the **inter-angle residual / local luminance variance map** $D(x,y) = \max_i |I_i(x,y) - \bar{I}(x,y)|$: flat printed artwork cancels out, while **surface dimples, chrome roller lines, hairline scratches, and indents** flip from bright to dark across light angles and light up vividly!
- **Tier B — Deep Universal Photometric Stereo ([`satoshi-ikehata/SDM-UniPS-CVPR2023`](https://github.com/satoshi-ikehata/SDM-UniPS-CVPR2023)):**
  - *Scalable, Detailed, and Mask-free Universal Photometric Stereo* (CVPR Highlight) estimates dense **3D surface normal maps** $(N_x, N_y, N_z)$ from 3–6 smartphone photos taken under **arbitrary, uncalibrated handheld lighting** (no lab light dome required!).
  - Feed the recovered normal map into `AnomalyDINO` or display it directly in CardScrape's grading tab as an interactive "3D Surface Defect Map" (mirroring TAG's DIG optical surface report).

---

## 4. State-of-the-Art OCR & Card-Text Parsing (Backend + Pixel 11 Pro AICore)

### 4.1 Upgrading CardScrape's Existing `RapidOCR` PP-OCRv6 Pipeline (`backend/app/services/ocr_engine.py`)

Verified from [`RapidAI/RapidOCR`](https://github.com/RapidAI/RapidOCR) (`rapidocr >= 3.10.0`):
- **PP-OCRv6 Architecture:** Unified **PPLCNetV4** / MetaFormer-style backbone supporting **50 languages** in one weights file across three tiers: **Tiny (1.5M)**, **Small (7.7M — default in `RapidOCR()`)**, and **Medium (34.5M — 86.2% det Hmean, 83.2% rec accuracy)**, outperforming billion-parameter general VLMs on small industrial/micro-print text.
- **3 Immediate Zero-Cost Upgrades in `backend/app/services/ocr_engine.py`:**
  1. **Enable Orientation Classification + Vertical Sidebar Pass:** CardScrape's `_get_engine()` calls `RapidOCR()` with defaults. Pass `params={"Global.use_cls": True}` for inverted/180° lines, and add a rotated 90°/270° pass on left/right 20% strips of front cards to read **vertical player names** (very common on Stadium Club, Topps Heritage, Bowman, and Panini Select).
  2. **Offer PP-OCRv6 Medium Tier for Backend Accuracy:** Expose a config toggle (`OCR_TIER=small|medium`) to load PP-OCRv6 Medium (`34.5M`) on the desktop backend — specifically boosts accuracy on tiny 4pt copyright footers (`© 2024 TOPPS COMPANY, INC.`) and faint metallic serial stamps (`042/199`).
  3. **Optional DirectML GPU Acceleration on RX 5700 XT:** Swap `onnxruntime` for `onnxruntime-directml` on Windows and pass `"EngineConfig.onnxruntime.use_dml": True` (with `["DmlExecutionProvider", "CPUExecutionProvider"]` fallback). *Benchmark note:* DirectML excels on full 1800 px passes; on tiny 2× upscaled crops, CPU multi-threading can match or beat DirectML due to PCIe transfer overhead.

### 4.2 2025–2026 Compact OCR & Document Parsing VLMs Comparison

| Engine / Model | Params | License | Strengths on Big-4 Sports Cards | Windows RX 5700 XT / CPU Runtime | Role in CardScrape |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **PP-OCRv6 Small / Medium** ([`RapidAI/RapidOCR`](https://github.com/RapidAI/RapidOCR)) | 7.7M / 34.5M | Apache 2.0 | Fastest ($<300\text{ ms}$); exact bounding-box coordinates (`SpatialOcrToken`); beats giant VLMs on tiny serial/copyright print | ONNX Runtime CPU or `onnxruntime-directml` | **Keep as #1 fast deterministic spatial OCR backbone** (upgrade with `use_cls`, vertical crops, Medium option). |
| **PaddleOCR-VL v1.5 / v1.6** ([`PaddlePaddle/PaddleOCR`](https://github.com/PaddlePaddle/PaddleOCR); [arXiv:2510.14528](https://arxiv.org/abs/2510.14528), [v1.5 2601.21957](https://arxiv.org/abs/2601.21957), [v1.6 2606.03264](https://arxiv.org/abs/2606.03264)) | **~0.9B** | Apache 2.0 | **96.33% OmniDocBench v1.6 SOTA**; reads stylized foil logos, rotated text, seals, and dense back stat tables directly into clean Markdown/JSON | **Official GGUF** (`PaddlePaddle/PaddleOCR-VL-1.6-GGUF`) on **`llama-server` Vulkan (~1 GB VRAM!)** + `onnx-community` ONNX | **#1 Recommended secondary OCR fallback** when PP-OCRv6 confidence is low or stylized foil text fails! |
| **Surya 2 / 2.5** ([`datalab-to/surya`](https://github.com/datalab-to/surya)) | ~689M | Apache 2.0 code; **modified OpenRAIL-M weights** *(free for personal/research/small startups)* | Unified full-page OCR + reading order + layout + table parsing (~4.5 pages/s on H100) | PyTorch / vLLM / `llama.cpp` | Strong for dense vintage/modern stat-table parsing, though PaddleOCR-VL-1.6 has cleaner Apache 2.0 weights and official GGUF. |
| **LightOnOCR-2 / 3** (`onnx-community/LightOnOCR-2-1B-ONNX`, GGUF 1B/4B) | 1B / 4B | Apache 2.0 | OlmOCR-Bench SOTA for 1B class; supports image bounding-box grounding | `llama.cpp` GGUF or ONNX Runtime | Excellent alternative to PaddleOCR-VL for structured card-back extraction. |
| **DeepSeek-OCR / DeepSeek-OCR-2** | ~3B MoE | MIT | Optical 2D dynamic tiling ("Gundam" mode) for dense multi-column documents | GGUF / MLX | Overkill for single trading cards compared to 0.9B PaddleOCR-VL. |
| **Florence-2** (`microsoft/Florence-2-base` / `large-ft` on Hugging Face) | 0.23B / 0.77B | **MIT** | Unified `<OCR_WITH_REGION>`, `<OD>`, and `<CAPTION>` prompts; ONNX-exportable | ONNX Runtime / PyTorch | Useful lightweight region-grounded captioner, but superseded in raw OCR accuracy by PP-OCRv6 Medium and PaddleOCR-VL-1.6. |

### 4.3 Breakthrough On-Device Upgrade: Pixel 11 Pro AICore (ML Kit GenAI / Gemini Nano) & LiteRT-LM (Gemma 4)

CardScrape currently runs only **ML Kit Text Recognition v2** (`CardOcrScanner.kt`) on-device, relying on the backend PC or Cloud Gemini for multimodal reasoning, foil/parallel visual ID, and structured field extraction. On a **Pixel 11 Pro running Android 17**, two native `$0/mo` offline multimodal paths are now production-viable:

#### Path A: ML Kit GenAI Prompt API (`Gemini Nano` via Android AICore) — Zero APK Bloat!
- **Why It Is Game-Changing for CardScrape:** Android's **AICore** system service manages **Gemini Nano** (Nano-v3 on Pixel 10/11 series) with Tensor NPU acceleration — **0 MB added to `app-debug.apk`**, **$0/mo**, **100% offline** (works at card shows with zero Wi-Fi/backend PC!).
- **Capabilities Verified (2026):**
  - **Multimodal Vision Input:** Accepts `ImagePart(bitmap)` combined with `TextPart(prompt)` (including ML Kit OCR text hints!).
  - **Typed Structured Output (`@Generable` / `@Guide`):** Generates strongly-typed Kotlin data classes directly without fragile regex/JSON parsing!
  - **Companion API:** `com.google.mlkit:genai-image-description:1.0.0-beta1` generates zero-prompt visual descriptions if you want quick foil/color tags.
- **Exact Gradle Setup (`android/app/build.gradle.kts`, requires `minSdk >= 26` + KSP):**
  ```kotlin
  plugins {
      id("com.google.devtools.ksp") version "2.3.6" // match project Kotlin/KSP version
  }
  dependencies {
      implementation("com.google.mlkit:genai-prompt:1.0.0-beta4")
      ksp("com.google.mlkit:genai-schema-compiler:1.0.0-beta4")
      // Optional zero-prompt image description fallback:
      implementation("com.google.mlkit:genai-image-description:1.0.0-beta1")
  }
  ```
- **Drop-In Pattern for a New `OnDeviceGeminiNanoIdentifier.kt` in `com.cardscrape.app.vision`:**
  ```kotlin
  @Generable
  data class OnDeviceCardDraft(
      @Guide(description = "Athlete full name") val playerName: String = "",
      @Guide(description = "BASEBALL, BASKETBALL, FOOTBALL, HOCKEY, or UNKNOWN") val sport: String = "UNKNOWN",
      @Guide(description = "4-digit release year from copyright footer") val year: Int = 0,
      @Guide(description = "Card manufacturer e.g. Topps, Panini, Upper Deck") val maker: String = "",
      @Guide(description = "Set name e.g. Prizm, Topps Chrome, Optic") val setName: String = "",
      @Guide(description = "Card number without #") val cardNumber: String = "",
      @Guide(description = "Visual foil or parallel color e.g. Base, Silver Prizm, Gold Refractor") val parallel: String = "Base",
  )

  // Always guard dynamically with FeatureStatus.AVAILABLE + isStructuredOutputFeatureAvailable()
  val model = Generation.getClient()
  if (model.checkStatus() == FeatureStatus.AVAILABLE && model.isStructuredOutputFeatureAvailable()) {
      val req = generateContentRequest(
          ImagePart(frontBitmap),
          TextPart("Identify this Big-4 US sports card using the image and OCR hints:\n$mlKitOcrText")
      ) { temperature = 0.1f }
      val draft = model.generateTypedContentRequest<OnDeviceCardDraft>(req).typedCandidate?.content
  }
  ```
  *(Remember to add `-keep class com.cardscrape.app.vision.OnDeviceCardDraft { *; }` in `android/app/proguard-rules.pro`!)*

#### Path B: Google AI Edge `LiteRT-LM` + Open-Weight `Gemma 4 E2B / E4B` (`.litertlm`)
- **When to Prefer Over AICore:** When you want **full open-weights control** (Apache 2.0, identical model across non-Pixel Android devices, or custom LoRA fine-tuning on Big-4 sports card parallels/defects).
- **Exact Gradle Artifact:**
  ```kotlin
  implementation("com.google.ai.edge.litertlm:litertlm-android:0.18.0") // or latest.release
  ```
- **Model & Footprint:** Package or on-demand download **`Gemma 4 E2B-it`** or **`E4B-it`** (`.litertlm` from Hugging Face; ~1.5–2.5 GB runtime memory footprint on flagship NPU/GPU via ML Drift + XNNPack; native SigLIP 2 vision input). Coroutine-native `Engine` / `Conversation` / `sendMessageAsync` fits cleanly into `CardScrapeViewModel.kt`.

---

## 5. Prioritized Upgrade Roadmap for CardScrape (Mapped to Exact Repo Files)

| Priority | Upgrade | Target CardScrape Files | Cost / Runtime | Expected Impact |
| :---: | :--- | :--- | :--- | :--- |
| **P0 (Immediate)** | **Unlock RX 5700 XT Local VLMs via Vulkan** (`OLLAMA_VULKAN=1` or `llama-server --device Vulkan0`) + switch default `local_vlm_model` from `qwen2.5vl` → **`qwen3-vl:4b`** (or **`gemma4:e4b`**) | `backend/app/config.py`, `README.md`, `vision_provider.py`, `grading_provider.py` | `$0/mo` (Local PC GPU) | Instant 15–30+ tok/s local multimodal card ID, parallel color reading, and 6-image macro grading on RX 5700 XT without ROCm headaches. |
| **P0 (Immediate)** | **Upgrade Offline Defect Analyzer** — replace fixed `(sat<35)&(val>215)` with **adaptive border LAB $\Delta E$ whitening**, **RANSAC corner-apex recession**, and **directional Top-Hat + `HoughLinesP` print-line detector** | `backend/app/providers/grading_provider.py` | `$0/mo` (OpenCV) | Eliminates white-border & chrome false positives; enables real offline corner-sharpness & surface print-line scoring. |
| **P0 (Immediate)** | **PP-OCRv6 Tuning** — enable `Global.use_cls=True`, add 90°/270° vertical sidebar crops for front names, expose **PP-OCRv6 Medium (34.5M)** + optional **`onnxruntime-directml`** toggle | `backend/app/services/ocr_engine.py`, `backend/pyproject.toml` | `$0/mo` (ONNX CPU/DirectML) | Higher recall on vertical player names, tiny 4pt copyright years, and metallic `/99` serial stamps. |
| **P1 (High ROI)** | **Add Pixel 11 Pro On-Device Gemini Nano via ML Kit GenAI Prompt API** (`com.google.mlkit:genai-prompt:1.0.0-beta4`) with `@Generable` structured card ID as offline tier before/without backend PC | `android/gradle/libs.versions.toml`, `android/app/build.gradle.kts`, `android/app/src/main/java/com/cardscrape/app/vision/CardOcrScanner.kt` (or new `OnDeviceGenAiScanner.kt`) | `$0/mo` (On-Device AICore, 0 MB APK) | True offline multimodal card & foil ID at card shows with zero internet or home PC required. |
| **P1 (High ROI)** | **Replace LAB/Otsu Quad Segmentation with LiteRT `2.3.2` (`CompiledModel`) + `FairScan` DeepLabV3Plus / `YOLO26n-seg`** + live Compose quad overlay + full-res inverse-homography corner cropping | `android/gradle/libs.versions.toml`, `CardGeometryProcessor.kt`, `ScanScreen.kt`, `ml/export_yolo26_litert.py` | `$0/mo` (On-Device LiteRT GPU/CPU) | Solves wood desks, textured mats, hands, sleeves, and tilted trapezoidal cards; preserves full 4K macro detail in auto corner crops. |
| **P1 (High ROI)** | **CameraX `Camera2Interop` EV Bracketing (`-2/0/+1 EV`) + Ultrawide Macro Lock + `$15` Cross-Polarization Guide** | `android/app/src/main/java/com/cardscrape/app/ui/scan/ScanScreen.kt` | `$0` code (+ optional `$15` CPL filter) | Eliminates 95%+ chrome/slab glare and locks consistent macro focus across all 4 corner shots. |
| **P2 (Transformative)** | **Borderless Card Centering & Two-Angle Foil Iridescence** using **`XFeat` / `LightGlue`** homography alignment (Flat vs. Reference for print-shift; Flat vs. 15° Raking for $\Delta H$ refractor detection + photometric scratch difference map) | `backend/app/services/centering.py`, `backend/app/providers/grading_provider.py`, `backend/app/providers/vision_provider.py` | `$0/mo` (CPU/DirectML ONNX) | Solves full-bleed/borderless modern sports cards, separates Base vs. Silver Prizm/Refractor deterministically, and exposes hairline scratches. |
| **P2 (Transformative)** | **`PaddleOCR-VL-1.6-GGUF`** (~0.9B, ~1 GB VRAM via `llama-server` Vulkan) as complex-typography / dense-back OCR fallback | `backend/app/services/ocr_engine.py`, `backend/app/providers/vision_provider.py` | `$0/mo` (Local PC GPU) | Handles stylized foil inserts and dense multi-column career stat backs that defeat standard OCR. |
| **P3 (Scale-Out)** | **Self-Hosted Visual Catalog & Few-Shot Defect Heatmaps:** **`DINOv3`** + **`SigLIP 2 NaFlex`** + **`sqlite-vec`** (patterned after `matteot11/open-card-collector`) + **`AnomalyDINO` (`anomalib`)** + **`SDM-UniPS`** 3D surface normals + **`UnReflectAnything`** | New `backend/app/services/visual_index.py`, `backend/app/services/photometric.py`, `ml/` | `$0/mo` (Local PC GPU/CPU) | Eliminates cloud visual ID API fees at scale and delivers TAG-style 3D surface normal & anomaly heatmaps. |

---

## 6. Verified Reference Directory (GitHub Repos, Papers & Artifacts)

### GitHub Repositories
| Category | Repository | Verified Role / Stack |
| :--- | :--- | :--- |
| **Visual Card Retrieval** | [`matteot11/open-card-collector`](https://github.com/matteot11/open-card-collector) | YOLO OBB + fine-tuned DINOv3 local card visual retrieval |
| **Visual Card Retrieval** | [`lo-calvin/Trading-Card-Scanner`](https://github.com/lo-calvin/Trading-Card-Scanner) | Qualcomm AI YOLOv11-Seg + ResNet50 + local vector DB |
| **Visual Card Retrieval** | [`Ximilar-com/cardloader`](https://github.com/Ximilar-com/cardloader) | Tauri 2 + React front/back scanner & Ximilar grading/ID client |
| **Visual Card Retrieval** | [`jmtrafny/card-scanner`](https://github.com/jmtrafny/card-scanner) | OpenCV + Tesseract batch card crop/rename utility |
| **Vision Embedders** | [`facebookresearch/dinov3`](https://github.com/facebookresearch/dinov3) | Meta DINOv3 ViT & ConvNeXt dense SSL vision foundation models |
| **Vision Embedders** | [`mlfoundations/open_clip`](https://github.com/mlfoundations/open_clip) | OpenCLIP framework (supports Google SigLIP 2 & NaFlex) |
| **Vision Embedders** | [`apple/ml-mobileclip`](https://github.com/apple/ml-mobileclip) | Apple MobileCLIP & MobileCLIP2 lightweight mobile encoders |
| **Vector Search** | [`asg017/sqlite-vec`](https://github.com/asg017/sqlite-vec) | Pure-C SQLite `vec0` embedded vector search extension |
| **Vector Search** | [`unum-cloud/usearch`](https://github.com/unum-cloud/usearch) | Memory-mapped single-file HNSW vector search engine |
| **Local VLMs / Runtimes** | [`QwenLM/Qwen3-VL`](https://github.com/QwenLM/Qwen3-VL) | Qwen3-VL 2B/4B/8B Apache 2.0 multimodal VLMs |
| **Local VLMs / Runtimes** | [`ggml-org/llama.cpp`](https://github.com/ggml-org/llama.cpp) | C/C++ LLM/VLM engine with Windows AMD **Vulkan** backend (`llama-server`) |
| **Local VLMs / Runtimes** | [`google-ai-edge/LiteRT`](https://github.com/google-ai-edge/LiteRT) & [`google-ai-edge/LiteRT-LM`](https://github.com/google-ai-edge/LiteRT-LM) | Google LiteRT `2.3.2` (`CompiledModel`) & LiteRT-LM (on-device Gemma 4) |
| **Segmentation & Scanner** | [`ultralytics/ultralytics`](https://github.com/ultralytics/ultralytics) | YOLO26 (`yolo26n-seg`, `yolo26n-obb`), NMS-free, DFL-free, native LiteRT export |
| **Segmentation & Scanner** | [`pynicolas/FairScan`](https://github.com/pynicolas/FairScan) & [`pynicolas/fairscan-segmentation-model`](https://github.com/pynicolas/fairscan-segmentation-model) | Compose + CameraX + DeepLabV3Plus-MobileNetV2 `.tflite` + OpenCV scanner |
| **Segmentation & Scanner** | [`DocsaidLab/DocAligner`](https://github.com/DocsaidLab/DocAligner) | `LCNet100` / `FastViT` 4-corner document/card heatmap detector (ONNX) |
| **Segmentation & Scanner** | [`ChaoningZhang/MobileSAM`](https://github.com/ChaoningZhang/MobileSAM) | TinyViT distilled lightweight Segment Anything |
| **Segmentation & Scanner** | [`ujjawal200/Document-Scanner`](https://github.com/ujjawal200/Document-Scanner) & [`tony-xlh/Document-Scanner-Jetpack-Compose`](https://github.com/tony-xlh/Document-Scanner-Jetpack-Compose) | Android Kotlin/Compose + CameraX + OpenCV interactive 4-corner handles |
| **Centering & Pre-Grading** | [`u-siri-ous/KYC`](https://github.com/u-siri-ous/KYC) | Python/OpenCV centering bitmask (`refine.py`, `valutator.py`) & subgrade grader |
| **Centering & Pre-Grading** | [`rthorst/mint_condition`](https://github.com/rthorst/mint_condition) | ResNet-18 sports card grader trained on ~90k graded eBay cards |
| **Centering & Pre-Grading** | [`crimsonthinker/psa_pokemon_cards`](https://github.com/crimsonthinker/psa_pokemon_cards) | U-Net crop + 4-pillar subgrade neural architecture |
| **Centering & Pre-Grading** | [`AbigailDavised/cardworthscanner-mcp`](https://github.com/AbigailDavised/cardworthscanner-mcp) | PSA/BGS/CGC centering rules & grading valuation MCP server |
| **Centering & Pre-Grading** | [`NickPiscitelli/pokemon-card-analyzer`](https://github.com/NickPiscitelli/pokemon-card-analyzer) | Perspective-corrected interactive centering border analyzer |
| **Centering & Pre-Grading** | [`SeanWendlandt/DU_Capstone`](https://github.com/SeanWendlandt/DU_Capstone) & [`volosevych/card-grading-app`](https://github.com/volosevych/card-grading-app) | Automated crop + ResNet-50 grading / Ximilar AI Grader web client |
| **Borderless Registration** | [`verlab/accelerated_features`](https://github.com/verlab/accelerated_features) & [`cvg/LightGlue`](https://github.com/cvg/LightGlue) | XFeat (CPU real-time) & LightGlue+SuperPoint illumination-invariant homography |
| **Defects & Anomaly** | [`open-edge-platform/anomalib`](https://github.com/open-edge-platform/anomalib) & [`dammsi/AnomalyDINO`](https://github.com/dammsi/AnomalyDINO) | PatchCore, EfficientAD & DINO-based few-shot pixel anomaly detection |
| **Glare & Photometric Stereo** | [`alberto-rota/UnReflectAnything`](https://github.com/alberto-rota/UnReflectAnything) | CVPR Oral RGB specular highlight removal (DINOv3 feature-supervised) |
| **Glare & Photometric Stereo** | [`fu123456/TSHRNet`](https://github.com/fu123456/TSHRNet), [`KosRud/SHIQ`](https://github.com/KosRud/SHIQ), [`Stable-X/StableDelight`](https://github.com/Stable-X/StableDelight) | Single-image physics-based & diffusion specular highlight removal |
| **Glare & Photometric Stereo** | [`satoshi-ikehata/SDM-UniPS-CVPR2023`](https://github.com/satoshi-ikehata/SDM-UniPS-CVPR2023) | Mask-free Universal Photometric Stereo (3D surface normals under arbitrary light) |
| **OCR & Document VLMs** | [`RapidAI/RapidOCR`](https://github.com/RapidAI/RapidOCR) | Cross-platform ONNX/DirectML PP-OCRv6 (`>=3.10.0` defaults to PP-OCRv6 Small) |
| **OCR & Document VLMs** | [`PaddlePaddle/PaddleOCR`](https://github.com/PaddlePaddle/PaddleOCR) | PP-OCRv6 (Tiny/Small/Medium) & PaddleOCR-VL v1.5/v1.6 (0.9B, GGUF/ONNX) |
| **OCR & Document VLMs** | [`datalab-to/surya`](https://github.com/datalab-to/surya) | Surya 2 / 2.5 (~689M unified OCR, layout, reading order, tables) |

### Key 2024–2026 Research Papers & Model Checkpoints
- **DINOv3:** Siméoni et al., Meta AI (Aug 2025) — [arXiv:2508.10104](https://arxiv.org/abs/2508.10104)
- **SigLIP 2:** Tschannen et al., Google DeepMind (Feb 2025) — [arXiv:2502.14786](https://arxiv.org/abs/2502.14786) (`google/siglip2-*-naflex`)
- **YOLO26:** Ultralytics (Sept 2025 / Jan 2026) — [arXiv:2509.25164](https://arxiv.org/abs/2509.25164)
- **AnomalyDINO:** Damm et al. (WACV 2025) — [arXiv:2405.14529](https://arxiv.org/abs/2405.14529)
- **PaddleOCR-VL:** Baidu PaddlePaddle — [v1.0 arXiv:2510.14528](https://arxiv.org/abs/2510.14528), [v1.5 arXiv:2601.21957](https://arxiv.org/abs/2601.21957), [v1.6 arXiv:2606.03264](https://arxiv.org/abs/2606.03264) (`PaddlePaddle/PaddleOCR-VL-1.6-GGUF`)
- **Florence-2:** Microsoft (MIT) — [`microsoft/Florence-2-large-ft`](https://huggingface.co/microsoft/Florence-2-large-ft)
- **Android Maven Artifacts:**
  - LiteRT: `com.google.ai.edge.litert:litert:2.3.2` & `com.google.ai.edge.litert:litert-gpu:2.3.2`
  - ML Kit GenAI (Gemini Nano AICore): `com.google.mlkit:genai-prompt:1.0.0-beta4`, `com.google.mlkit:genai-schema-compiler:1.0.0-beta4`, `com.google.mlkit:genai-image-description:1.0.0-beta1`
  - LiteRT-LM (On-Device Gemma 4): `com.google.ai.edge.litertlm:litertlm-android:0.18.0`
