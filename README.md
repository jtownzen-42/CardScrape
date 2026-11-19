# CardScrape

Personal power-collector Android app and local-first FastAPI backend for scanning **MLB, NBA, NFL, and NHL** sports cards, estimating centering & grades, checking current/past Raw & Graded market comps, and calculating **"Worth Grading?" Expected Value (EV)**.

See [PLAN.md](./PLAN.md) for the full architecture and roadmap.

## Cost Model (`$0/mo` Baseline + Drop-in BYOK)
- **Works out of the box at `$0/month`:** CameraX capture, OpenCV perspective warp & blur/glare checks, ML Kit OCR & cert barcode scanning, PP-OCRv6 spatial + rotated vertical-strip OCR, local SQLite Big-4 player/rookie catalog (`backend/.players_catalog.db`), adaptive CIELAB corner whitening + corner-apex sharpness + Top-Hat/Hough surface print-line pre-grading, interactive centering calipers, deterministic PSA/BGS/SGC/CGC/TAG ceilings, SQLite Collection Vault, Grading EV calculator, and 1-tap deep links to **130point.com**, **eBay Sold**, **GemRate**, and **TCDB**.
- **Optional BYOK Token Slots:** Drop in keys anytime via `.env` or **Settings -> API Tokens** inside the app: `GEMINI_API_KEY`, `CARDSIGHT_API_KEY` (750 free scans/mo via `/v1/identify/card`), `XIMILAR_API_KEY`, `SPORTSCARDSPRO_API_TOKEN`, `EBAY_CLIENT_ID` / `EBAY_CLIENT_SECRET`, `PSA_API_TOKEN`, or a `$0` local `LOCAL_VLM_BASE_URL` (Ollama / `llama-server`).

---

## Quick Start

### 1. Backend (`h:\Projects\CardScrape\backend`)
```powershell
cd h:\Projects\CardScrape\backend
uv sync --dev
uv run pytest -v
uv run uvicorn app.main:app --host 0.0.0.0 --port 8088 --reload
```
- On a USB-connected Android phone, run `adb reverse tcp:8088 tcp:8088` and use the default `http://127.0.0.1:8088`.
- On Wi-Fi, set the Backend URL in the app's **Settings** tab to `http://<YOUR_PC_LAN_IP>:8088`.
- On an Android Emulator, set the Backend URL to `http://10.0.2.2:8088`.

### 2. Optional `$0/mo` Local Big-4 Player & Rookie Catalog (`backend/.players_catalog.db`)
Seed the local SQLite Big-4 athlete/rookie database (`<5 ms` offline fuzzy matching, career-span disambiguation, and automatic `is_rookie` verification) from verified free MLB, NHL, NFL (`nflverse`/Sleeper), and NBA (Sleeper) feeds:
```powershell
cd h:\Projects\CardScrape\backend
uv run python scripts/sync_big4_players.py
```
- The database is stored locally at `backend/.players_catalog.db` (keep it untracked in git; if it has not been synced yet, CardScrape degrades gracefully with zero errors).
- Check catalog status anytime via `GET /api/v1/catalog/stats`.

### 3. Optional `$0/mo` Local VLM on Windows AMD RX 5700 XT (8 GB VRAM — Vulkan)
Official AMD ROCm on Windows drops RDNA 1 (`gfx1010` / RX 5700 XT), causing CPU fallback or kernel crashes. Use the **Vulkan** backend over standard AMD Adrenalin drivers instead:
```powershell
# Option A: Ollama Vulkan (recommended — default model is qwen3-vl:4b)
$env:OLLAMA_VULKAN = "1"
$env:GGML_VK_VISIBLE_DEVICES = "0"
ollama run qwen3-vl:4b
# Alternative 8 GB sweet-spot VLM:
# ollama run gemma4:e4b
# Then set LOCAL_VLM_BASE_URL=http://127.0.0.1:11434 and LOCAL_VLM_MODEL=qwen3-vl:4b

# Option B: llama.cpp Vulkan (llama-bin-win-vulkan-x64.zip)
llama-server.exe -m qwen3-vl-4b-instruct-q4_k_m.gguf `
  --mmproj mmproj-qwen3-vl-4b-f16.gguf `
  --device Vulkan0 -ngl 999 -c 8192 --port 8080
# Then set LOCAL_VLM_BASE_URL=http://127.0.0.1:8080
```

### 4. Android App (`h:\Projects\CardScrape\android`)
Ensure `JAVA_HOME` points to Android Studio's JBR (JDK 25) when building from the terminal:
```powershell
cd h:\Projects\CardScrape\android
$env:JAVA_HOME = 'C:\Program Files\Android\Android Studio\jbr'
.\gradlew.bat :app:testDebugUnitTest :app:assembleDebug
```
The debug APK is generated at `android/app/build/outputs/apk/debug/app-debug.apk`.
