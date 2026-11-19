# CardScrape — Friends & Buddies Beta Tester Improvement Plan

> **Goal:** Turn every card you and your buddies scan into clean, high-signal ground-truth data that directly improves CardScrape's **card identification**, **parallel detection**, **auto-cropping**, **pre-grading accuracy**, and **market EV verdicts** — while staying **`$0/month`**, private, and fast (<5 seconds of extra effort per card).

---

## 1. Infrastructure: Sharing the App & Backend Safely (`$0/mo`)

Because your buddy isn't on your home Wi-Fi (`192.168.0.64`), you need two things: easy APK updates and a private, secure tunnel to your PC backend.

### A. App Distribution
- **Fastest (`$0/mo`, zero store review):** **Firebase App Distribution** (invite your buddy by email; he gets a single "Install / Update CardScrape" button on Android whenever you push a new beta APK) — OR share signed `app-beta.apk` directly via Google Drive.
- **Keep 16 KB check mandatory:** Run `zipalign -c -P 16 4` before every beta APK drop so Android 15/16/17 devices (Pixels, newer Samsungs) install cleanly.

### B. Secure Remote Access to Your PC Backend (`$0/mo`)
- **Recommended: Tailscale (Free Personal Plan)**
  - Install Tailscale on your PC and have your buddy install the Tailscale Android app.
  - Share **only** your PC machine (`100.x.y.z:8088`) to his Tailscale account.
  - Zero router port forwarding, WireGuard encrypted, works over 5G from his house or a card show.
  - He enters `http://<YOUR_TAILSCALE_IP>:8088` once in CardScrape **Settings**.
- **Alternative (zero VPN app for buddy):** **Cloudflare Tunnel (`cloudflared`)** exposing `https://cards.yourdomain.com` behind a shared `X-Beta-Key` header.

### C. Protecting Your BYOK API Tokens
- Add a **`BETA_ADMIN_PIN`** (or `ALLOW_REMOTE_TOKEN_UPDATES=false`) guard on `POST /api/v1/providers/tokens` so buddies can use your backend's `PP-OCRv6` + `CardSight` (750 free/mo) + `Gemini` / local RX 5700 XT Vulkan VLM without accidentally viewing or overwriting your keys.
- Give each tester a simple **`tester_id`** field in Settings (`"jason"`, `"buddy1"`, etc.) so you can compare results across different phone cameras and lighting setups.

---

## 2. The 4 High-Value Data Points to Collect

Raw photos alone aren't enough — what makes an ML/collector app dramatically smarter is **prediction-vs-ground-truth diffs**.

| Dataset | What CardScrape Logs Automatically | What Your Buddy Confirms (<5 sec) | How It Improves CardScrape |
| :--- | :--- | :--- | :--- |
| **1. ID & Parallel Diffs** | Initial `predicted_identity` (player, year, maker, set, card `#`, parallel), `source_provider`, raw PP-OCRv6 + ML Kit text | Any edits he makes before saving + optional pasted **TCDB URL** (`tcdb_sid`/`cid`/`pid`) | Every edit becomes an automated regression test for `sports_knowledge.py`, `ocr_engine.py`, and VLM prompts. |
| **2. Graded Slab Ground Truth** | Predicted centering ratios, subgrades (`C/Co/E/S`), `grade_probabilities`, projected PSA grade | **Actual slab grade** on cards he already owns graded (`PSA 10/9/8/7`, `SGC`, `BGS` with 4 subgrades, `TAG` DIG link) | Measures real **Mean Absolute Error (MAE)** and calibrates `centering.py` & `grading_provider.py` against real graders. |
| **3. Crop & Corner Macro Labels** | 6-shot bundle (Front, Back, 4 Corner Macros, optional Raking Light) + device model, zoom ratio, EV, tilt, sharpness, glare | 1-tap flags: `Crop OK / Cut Off / Desk Mat Bleed` + corner tags (`Clean`, `Whitening`, `Soft/Dinged`, `Edge Chip`, `Scratch/Print Line`) | Builds a labeled multi-phone dataset (`200+` cards, `800+` macro corners) to train Phase 4 **`yolo26n-seg`** (LiteRT) and defect classifiers. |
| **4. Comps & EV Gut-Check** | Generated `query_raw` / `query_graded`, active/sold API medians, EV verdict | Manual sold comps entered from 130point / eBay Sold + `Verdict: Agree / Too High / Too Low` | Spots noisy comp queries, missing negative keywords, and grading-fee/upcharge blind spots in `comp_cleaner.py` & `roi.py`. |

---

## 3. Lightweight In-App Beta Telemetry to Build (Next Dev Sprint)

Keep feedback friction near **zero** — if logging takes 30 seconds, testers stop doing it.

1. **Backend Endpoint (`POST /api/v1/beta/feedback`):**
   - Appends structured JSON records to `backend/beta_data/feedback.jsonl` (gitignored) and saves opt-in 6-shot JPEGs into `backend/beta_data/samples/<scan_id>/`.
   - Captures: `scan_id`, `tester_id`, `device_model` (`Build.MODEL`), `android_version`, `app_version`, `predicted_identity`, `final_identity`, `identity_diff`, `predicted_grade`, `known_slab_grader`, `known_slab_grade`, `known_subgrades`, `crop_status`, `defect_tags[]`, `camera_meta` (zoom, EV, tilt, sharpness, glare), `manual_comps`, `verdict_agreement`, `note`.
2. **Android 5-Second Beta Card** (at the bottom of `CardDetailScreen.kt`, toggled on via **"Beta Tester Mode"** in Settings):
   - **Crop Check Chips:** `Crop Clean` · `Cut Off` · `Extra Mat`
   - **Ground Truth Grade Picker:** `Raw (Ungraded)` · `PSA 10` · `PSA 9` · `PSA 8` · `PSA ≤7` · `SGC` · `BGS` · `TAG`
   - **Defect Quick-Chips:** `Corners Clean` · `Whitening` · `Soft/Dinged` · `Edge Chip` · `Print Line/Scratch` · `Off-Center`
   - **Verdict Check:** `Agree` · `Too High` · `Too Low`
   - **1-Tap `"Save & Send Beta Sample"`** (automatically computes the `predicted → final` ID diff, uploads if online, or queues in SQLite for later Wi-Fi sync!).
3. **Weekly Scorecard Script (`backend/scripts/beta_report.py`):**
   - Reads `backend/beta_data/feedback.jsonl` and outputs a weekly accuracy scorecard:
     - Field-by-field Top-1 ID Accuracy (`Player %`, `Year %`, `Maker %`, `Set %`, `Card # %`, `Parallel %`).
     - Auto-Crop Clean Rate by phone model & background.
     - Pre-Grader MAE & confusion matrix against real PSA/SGC/BGS/TAG slabs.
     - Top 10 worst misses (linked by `scan_id` for immediate debugging).

---

## 4. Buddy Beta Tester Playbook (Copy-Paste Instructions for Your Buddy)

> **Hey! Here's how to help me make CardScrape awesome using your collection:**
>
> **Setup (2 minutes, one time):**
> 1. Install the CardScrape Beta APK (and Tailscale if we're connecting over 5G/Wi-Fi).
> 2. Open **Settings** in CardScrape:
>    - Set **Backend Base URL** to the address I text you and tap **Save URL & Test Connection** (make sure it says Connected).
>    - Enter your name in **Tester ID** and make sure **Beta Tester Mode** is ON.
>
> **How to Shoot Cards for Best Data:**
> - **Surface:** Place the card on a **plain matte contrasting surface** (dark mouse pad or black paper for light cards; white paper for dark cards). Do ~10% of your scans on a regular cluttered table too so we can test worst-case cropping!
> - **Lighting:** Use even room lighting — avoid a bright bulb directly overhead. If a Chrome/Prizm card glares, slide **EV** down (`-1` or `-2`).
> - **Zoom & Level:** Lock **`2×`** for Front/Back and **`3×`** (or Macro) for the 4 corners. Wait until **`LEVEL ✓`** and **`SHARP ✓`** turn green before tapping **Snap**.
> - **Always Fix Wrong Fields:** If the app misses the player, year, set, card `#`, or parallel (e.g., says `Refractor` instead of `Gold Refractor`), **correct it before tapping Save & Send Beta Sample** — your corrections are the #1 thing that teaches the app!
>
> **Your 4-Batch Collection Test Mission (~60 cards total, at your own pace):**
> 1. **Batch 1 — 15–20 Already-Graded Slabs (Most Valuable!):** Scan a mix of PSA 10s, 9s, 8s, and 7s (plus any BGS with subgrades, SGC, or TAG slabs). Select the card's **actual grade** in the Beta box at the bottom so we can calibrate the AI grader against real graders.
> 2. **Batch 2 — 15–20 Shiny Modern Parallels:** Prizm, Optic, Select, Mosaic, Topps/Bowman Chrome (Base vs. Silver vs. Color/Numbered). Fix the parallel chip if wrong, and if you look it up on **TCDB**, paste the TCDB link into **Link TCDB URL**!
> 3. **Batch 3 — 10–15 Vintage & White-Bordered Cards (1950s–1990s):** Topps, Fleer, Donruss, Upper Deck, O-Pee-Chee. Tests off-center cuts, soft corners, older fonts, and white borders.
> 4. **Batch 4 — 10 "Hard Mode" Cards:** Autographs, jersey patches/relics, horizontal cards, borderless inserts (Stadium Club, Downtown, Kaboom), and dark/black-bordered cards.
>
> **Bonus:** On 10 cards you know the rough value of, tap **130point (Copy+Open)**, type the real Raw / PSA 9 / PSA 10 sold prices into CardScrape, and tap whether you agree with the **Grade vs. Keep Raw** verdict!

---

## 5. Four-Week Beta-to-Upgrade Iteration Loop

| Week | Collection Target | Engineering Focus | Exit Metric |
| :--- | :--- | :--- | :--- |
| **Week 1: Instrumentation & Baseline** | Ship Beta Feedback Bar + Tailscale + `BETA_ADMIN_PIN`; both testers scan **25 cards each** (heavy on Batch 1 graded slabs + Batch 2 parallels). | Run `beta_report.py`; fix top OCR/parser misses, parallel prompt blind spots, and bad query filters. | ≥85% Player/Year/Maker/Card # Top-1 accuracy; zero crashes across both phones. |
| **Week 2: Hard-Mode & Grader Calibration** | Complete Batch 3 (vintage/white-border) & Batch 4 (autos, relics, borderless, horizontal). | Calibrate `centering.py` & `grading_provider.py` CIELAB/Hough thresholds against your 30–40 scanned graded slabs; tune `comp_cleaner.py`. | Pre-grader within **±1.0 PSA grade on ≥80%** of real slab scans; white-border false positives <5%. |
| **Week 3: Train Custom On-Device Models (Phase 4)** | Export combined `backend/beta_data/samples/` (`120+` cards, `480+` real macro corners across 2+ phone sensors). | Fine-tune **`yolo26n-seg`** (card boundary segmentation) + corner defect model (`ml/export_yolo26_litert.py`), bundle LiteRT `.tflite` in Android. | Auto-crop clean rate **≥95%** even on textured mats & messy desks. |
| **Week 4: Card-Show Field Test** | Take both phones to a local card shop (LCS) or show; test fast scanning, offline Vault, 130point/TCDB Custom Tabs, and EV decisions live. | Polish scan speed (<10 sec/card end-to-end), offline queue sync, and Pixel 11 Pro AICore Gemini Nano offline fallback. | Smooth live buying/grading decisions on the show floor at `$0/mo`. |
