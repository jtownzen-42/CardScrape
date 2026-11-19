# CardScrape

Personal power-collector Android app and local-first FastAPI backend for scanning **MLB, NBA, NFL, and NHL** sports cards, estimating centering & grades, checking current/past Raw & Graded market comps, and calculating **"Worth Grading?" Expected Value (EV)**.

See [PLAN.md](./PLAN.md) for the full architecture and roadmap.

## Cost Model (`$0/mo` Baseline + Drop-in BYOK)
- **Works out of the box at `$0/month`:** CameraX capture, OpenCV perspective warp & blur/glare checks, ML Kit OCR & cert barcode scanning, interactive centering calipers, deterministic PSA/BGS/SGC/CGC ceilings, offline Big-4 heuristic card parser, SQLite Collection Vault, Grading EV calculator, and 1-tap deep links to **130point.com** and **eBay Sold**.
- **Optional BYOK Token Slots:** Drop in keys anytime via `.env` or **Settings -> API Tokens** inside the app: `GEMINI_API_KEY`, `CARDSIGHT_API_KEY`, `XIMILAR_API_KEY`, `SPORTSCARDSPRO_API_TOKEN`, `EBAY_CLIENT_ID` / `EBAY_CLIENT_SECRET`, `PSA_API_TOKEN`, or a `$0` local `LOCAL_VLM_BASE_URL` (Ollama).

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

### 2. Android App (`h:\Projects\CardScrape\android`)
Ensure `JAVA_HOME` points to Android Studio's JBR (JDK 25) when building from the terminal:
```powershell
cd h:\Projects\CardScrape\android
$env:JAVA_HOME = 'C:\Program Files\Android\Android Studio\jbr'
.\gradlew.bat :app:testDebugUnitTest :app:assembleDebug
```
The debug APK is generated at `android/app/build/outputs/apk/debug/app-debug.apk`.
