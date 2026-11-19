# CardScrape Research: Sports Card Catalogs, Open Datasets & Free Big-4 APIs

> **Scope:** Non-TCDB open-source checklists, player/roster databases, computer-vision & OCR datasets, free Big-4 (MLB, NBA, NFL, NHL) official/open APIs, and commercial/BYOK trading-card catalog APIs to upgrade CardScrape's card identification (`player_name`, `year`, `maker`, `set_name`, `card_number`, `parallel`, `is_rookie`) and Phase 4 ML training.
>
> **Verification Standard:** All GitHub repositories, Hugging Face datasets, and live REST/Parquet/SPARQL endpoints below were verified directly via documented public APIs and live HTTP requests on **2026-11-19**. No CAPTCHA, anti-bot, or access-control workarounds are recommended.

---

## Executive Summary & Highest-Impact Findings

1. **Critical Bug Found in Existing CardSight AI Adapter (`backend/app/providers/vision_provider.py`):** Verified directly against CardSight AI's official OpenAPI-generated Python SDK (`CardSightAI/cardsightai-sdk-python`, MIT, updated `2026-10-04`), CardScrape currently calls the wrong endpoint (`POST /v1/identify` instead of **`POST /v1/identify/card`**) and parses the wrong response JSON structure (`matches[0]` instead of **`detections[0].card`** + **`detections[0].grading`**). Fixing this unlocks **750 free calls/month ($0, no credit card)** covering visual card ID, slab label reading, `parallelSuggestions` (ranked parallel candidates!), `attributes` (`Rookie`, `Autograph`), `numberedTo`, and full `/v1/catalog/*` checklist lookups.
2. **Build a `$0/mo` Local Big-4 Player & Rookie Knowledge Base (SQLite) for `<5 ms` Offline Validation:** Instead of relying solely on regex heuristics in `sports_knowledge.py` + live Wikipedia text searches in `web_verify_provider.py`, CardScrape can seed a local ~15 MB SQLite database from **100% free, verified open/official sources**:
   - **MLB:** Official MLB Stats API (`statsapi.mlb.com/api/v1`) + `chadwickbureau/register` (historical cross-IDs + `mlb_played_first`/`last`).
   - **NFL:** `nflverse/nflverse-data` (`CC-BY-4.0`, direct GitHub Releases `players.parquet`, `draft_picks.parquet`, `roster_{1920..2026}.parquet`) + Sleeper NFL (`api.sleeper.app/v1/players/nfl`, 12,229 players).
   - **NHL:** Official NHL APIs (`search.d3.nhle.com`, `api-web.nhle.com/v1`, `api.nhle.com/stats/rest/en/skater|goalie/bios`) — verified live including **`Utah Mammoth`** (currently missing from `sports_knowledge.py` `TEAM_CATALOG`!).
   - **NBA:** `swar/nba_api` (6,426 historical + active players bundled offline, MIT) + Sleeper NBA (`api.sleeper.app/v1/players/nba`, 2,177 active/recent players) + `jk2049/cardid` (`dt.basketball.players.2026`, MIT).
3. **Free `$0/mo` Open Baseball Card Set/Parallel Reference API Discovered:** **BaseballCardPedia** exposes a live, unauthenticated MediaWiki API (`https://baseballcardpedia.com/api.php`, verified HTTP 200) containing set checklists, parallel lists, print runs, and pack odds for baseball sets.
4. **ML Dataset Ground-Truth Audit (Avoid Trap Datasets):** Live inspection of Hugging Face & GitHub exposed major caveats that save wasted ML training effort:
   - **`GotThatData/sports-cards`** claims `1K<n<10K` images + rich JSON metadata in its README, **but actually contains only 127 JPGs (~63 front/back pairs, 53.8 MB) and zero metadata files**; sister repo `GotThatData/cardbase` is empty (`.gitkeep` only), and `GotThatData/VaultPulse` is live-auction host chat text (not card scans).
   - **`JunkWaxHero`** (`github.com/JunkWaxHero`) currently has only an organization profile `.github` repo with **no published public dataset files yet**.
   - **`samsilverman/PSA-Baseball-Grades`** (note actual repo slug vs `PSA-Grades-Baseball`) has 11,500 labeled images (1,150/grade), but all are **150×200 px** (too low-res for corner whitening or surface scratches) and have **no license**.
   - **`TravisGibbs/SportsCardToolLib`** (stale since Sep 2023) targets `sportscardchecklist.com`, and its hosted API (`travisapi.pythonanywhere.com`) is **dead (HTTP 404)**.

---

## 1. Open-Source Card Checklists, Databases & ML Datasets

### 1.1 Sports Card Checklist & Identification Repositories (GitHub)

| Repository | URL & License | Activity & Stats (Verified 2026-11-19) | What It Actually Contains | Verdict for CardScrape |
| :--- | :--- | :--- | :--- | :--- |
| **`jk2049/cardid`** | [github.com/jk2049/cardid](https://github.com/jk2049/cardid) • **MIT** | v1.1.0, pushed `2026-08-29`, 1★ (Tilburg Univ. research pkg in R) | Ships **`dt.baseball.players.2026`** & **`dt.basketball.players.2026`** (updated Aug 2026) with `player`, `from` (debut year), `to`, `active`, `hall_of_famer` (+ NBA `pos`/`ht`/`wt`/`birth_date`/`college`). Implements battle-tested player disambiguation (`player.tie.break`, `remove.duplicate.players`, `fix.names`) to match noisy card titles against career spans. | **High Value (`$0`):** Port its career-span tie-breaking rules and player-name normalization into `sports_knowledge.py`; reference NBA/MLB `from`/`to` years for rookie validation. |
| **`mlxger/sports-card-ai`** *(CardScope AI)* | [github.com/mlxger/sports-card-ai](https://github.com/mlxger/sports-card-ai) • **Apache-2.0** | Pushed `2026-09-08`, 14★, Python/FastAPI | End-to-end FastAPI card ID pipeline: YOLOv8 boundary correction → DINOv2 + OpenCLIP multimodal embeddings → Milvus vector recall → LightGBM reranking → Qwen3-VL-8B via Ollama for front/back OCR & structured parsing. | **High Value (Architecture Ref):** Best modern 2026 FastAPI blueprint for CardScrape's Phase 4 self-hosted embedding catalog (`PLAN.md` §2). |
| **`iammike/sports-card-checklists`** | [github.com/iammike/sports-card-checklists](https://github.com/iammike/sports-card-checklists) • **No License** | Pushed `2026-09-17`, 1★, 107 MB, Vanilla JS + CF Workers | Interactive collection/checklist web app (`cards.iammike.org`) with CSV/PDF export, Auto/Patch/Numbered/Rookie attribute filters, serial scarcity sorting, and Gist sync. | **Reference Only (No License):** Good UX reference for checklist schemas and scarcity-based filtering; do not copy code/data without license. |
| **`jmtrafny/card-scanner`** | [github.com/jmtrafny/card-scanner](https://github.com/jmtrafny/card-scanner) • **MIT** | Pushed `2025-05-19`, 12★, Python | OCR-based batch card scanning utility (Tesseract → auto-rename → CSV export + pricing lookup). | **Low–Medium Value:** CardScrape's PP-OCRv6 spatial engine (`ocr_engine.py`) is already superior; useful only for batch CSV export ideas. |
| **`maccann-24/sports-card-research`** | [github.com/maccann-24/sports-card-research](https://github.com/maccann-24/sports-card-research) • **No License** | Pushed `2026-01-29`, 1★, Markdown docs | Architectural blueprints covering sports card relational schemas (`04-DATABASE-ARCHITECTURE.md`), entity matching (`DATA-MATCHING.md`), eBay/PSA APIs, and CardLadder analysis. | **Reference Only:** Useful relational schema inspiration if CardScrape expands its local SQLite catalog tables. |
| **`tonywang0907/sports-cards-database`** | [github.com/tonywang0907/sports-cards-database](https://github.com/tonywang0907/sports-cards-database) • **No License** | Pushed `2026-03-31`, 3★, Python/Django/SQLite | Personal Django + SQLite card inventory CRUD web app (player, team, year, card type, images). | **Low Value:** Basic CRUD template; no checklist data included. |
| **`TravisGibbs/SportsCardToolLib`** | [github.com/TravisGibbs/SportsCardToolLib](https://github.com/TravisGibbs/SportsCardToolLib) • **Apache-2.0** | Pushed `2023-09-04`, 13★, 4 forks, Python (`pip install SportsCardTool`) | Scrapes baseball card setlists from `sportscardchecklist.com` (`grab_year_links`, `grab_card_list`, `dump_data` to CSV) + `bref_tool.py` / `statcast_tool.py`. **Caveat:** Hosted prescraped API (`travisapi.pythonanywhere.com`) is **dead (HTTP 404)** and scraper is unmaintained since 2023. | **Skip / Low Value:** Do not depend on its dead hosted API or brittle 2023 HTML scraper. |
| **`JunkWaxHero`** | [github.com/JunkWaxHero](https://github.com/JunkWaxHero) • **No License** | Org `.github` README pushed `2025-05-12`, 0★ | Mission statement promising free open-source junk-wax (late 1980s–early 1990s) baseball card datasets + commercial API. **Verified Reality:** Only `JunkWaxHero/.github` exists publicly; **zero public data repos, CSVs, or SQLite dumps published**. | **Monitor Only (Currently Empty):** Nothing downloadable yet. |

---

### 1.2 Open-Source Card Image, OCR & Grading Datasets (Hugging Face, GitHub, Roboflow, Kaggle)

| Platform & Dataset | Direct Link | License | Verified Size & Contents | ML Utility for CardScrape |
| :--- | :--- | :--- | :--- | :--- |
| **Roboflow Universe:** `workeats/card-grader-tvoab` | [universe.roboflow.com/workeats/card-grader-tvoab](https://universe.roboflow.com/workeats/card-grader-tvoab) | **CC BY 4.0** | Object detection, **4 classes:** `Card`, `Corner Wear`, `Edge Wear`, `Scratch` (sports cards + TCG). | **Best Starter Defect Dataset (`ml/`):** Export in YOLO format to bootstrap Phase 4 `yolo26n` defect detector alongside custom Pixel 11 Pro 256×256 corner crops. |
| **Roboflow Universe:** `tradingcards/trading-cards` | [universe.roboflow.com/tradingcards/trading-cards](https://universe.roboflow.com/tradingcards/trading-cards) | **CC BY 4.0** | Object detection, **2 classes:** `Trading Card`, `Autograph`. | **High Value:** Bootstrap on-device card localization + visual `is_auto` signature detector (supplements OCR keyword matching when cards lack `"Certified Autograph"` text). |
| **Roboflow Universe:** `tcg-5rc9r/trading-card-detection` | [universe.roboflow.com/tcg-5rc9r/trading-card-detection](https://universe.roboflow.com/tcg-5rc9r/trading-card-detection) | Public (check project page) | Object detection, **1 class:** `trading-card`. | **Medium Value:** General card bounding-box augmentation for `yolo26n-obb` / `yolo26n-seg` training on cluttered desks/hands. *(Also check Jason Brenan's `card grading` & nerodrumpsycho's `Baseball Card Attributes` via [universe.roboflow.com](https://universe.roboflow.com/).)* |
| **Hugging Face:** `connorhoehn/trading_card_display_classification_1_5k_v3` | [huggingface.co/datasets/connorhoehn/trading_card_display_classification_1_5k_v3](https://huggingface.co/datasets/connorhoehn/trading_card_display_classification_1_5k_v3) | Unspecified | **1,556 images** (1,249 train / 307 test, ~1.28 GB Parquet), 4 classes: `grid`, `solo`, `spread`, `stack`. | **Medium–High Value:** Train a lightweight gallery/listing filter to reject multi-card lots/binders (`grid`/`spread`/`stack`) vs single-card scans (`solo`). |
| **Hugging Face:** `davanstrien/loc-baseball-cards-folder` | [huggingface.co/datasets/davanstrien/loc-baseball-cards-folder](https://huggingface.co/datasets/davanstrien/loc-baseball-cards-folder) | Public Domain (Library of Congress) | **2,123 vintage baseball card JPGs** (pre-war/tobacco/early cards). | **Medium Value:** Clean public-domain corpus for testing card boundary segmentation & vintage typography OCR robustness. |
| **Hugging Face:** `GotThatData/sports-cards` *(Digital Card Magazine)* | [huggingface.co/datasets/GotThatData/sports-cards](https://huggingface.co/datasets/GotThatData/sports-cards) | **MIT** | **Verified Caveat:** CardData tags `1K<n<10K` and README describes rich JSON metadata (`playerName`, `set`, `ocr`, `marketValue`), **but actual repo has only 127 JPGs (~63 front/back pairs, 53.8 MB) and ZERO metadata files.** | **Small Smoke-Test Only:** Useful as a tiny 63-card front+back test fixture for `ocr_engine.py` unit/regression testing, **NOT** for training ML models. *(Skip `GotThatData/cardbase` [empty] and `GotThatData/VaultPulse` [auction chat text].)* |
| **GitHub:** `samsilverman/PSA-Baseball-Grades` | [github.com/samsilverman/PSA-Baseball-Grades](https://github.com/samsilverman/PSA-Baseball-Grades) | **No License** | **11,500 baseball card JPGs** (1,150 per grade, PSA 1–10; 143 MB), scraped from Collectors.com (Columbia COMS 4995, last pushed `2020-12-22`). **All resized to 150×200 px.** *(Note: README title is `PSA-Grades-Baseball`, actual repo slug is `PSA-Baseball-Grades`.)* | **Low Value for Subgrading:** 150×200 px destroys hairline scratches, edge chipping, and corner whitening (PSA 8 vs 9 vs 10). Only useful for coarse vintage wear vs modern condition experiments. |
| **GitHub:** `rthorst/mint_condition` | [github.com/rthorst/mint_condition](https://github.com/rthorst/mint_condition) | **No License** | 68★, 23 forks, pushed `2020-04-14`, Python. Codebase for predicting PSA grades from auction images. | **Reference Only:** Historical grading-model baseline (already noted in `PLAN.md`). |
| **Hugging Face:** `pacoalberola/Poke-Grader-Dataset-Images-PSA` | [huggingface.co/datasets/pacoalberola/Poke-Grader-Dataset-Images-PSA](https://huggingface.co/datasets/pacoalberola/Poke-Grader-Dataset-Images-PSA) | Unspecified | **3,157 images + `grades.csv`** (1,477 downloads) — Pokémon PSA graded cards. | **Transfer-Learning Proxy Only:** Non-sports, but useful for pretraining slab-label localization or grade-regression heads before fine-tuning on Big-4 sports scans. |
| **Kaggle** *(Sports Card Reality Check)* | [kaggle.com/datasets](https://www.kaggle.com/datasets) | Varies | Direct sports-card image/OCR/grading datasets are **scarce on Kaggle** (mostly playing cards, Pokémon/MTG/Yu-Gi-Oh! TCGs, and statistical tables like the Lahman Baseball Database). | **Use GitHub/HF/Roboflow for CV:** Use Kaggle only for tabular player stats if needed; prefer direct upstream GitHub Releases (`nflverse`, `chadwickbureau`, `SABR`) over stale Kaggle mirrors. |

---

### 1.3 Open-Source Big-4 Bulk Player, Roster & Draft Datasets (`$0/mo`, Offline-Cacheable)

These bulk open datasets are the **single highest-ROI `$0/mo` upgrade** for CardScrape's card identification pipeline. They allow instant `<5 ms` local fuzzy matching of player names, canonical spelling correction, team-by-year validation, jersey-number verification, and **automatic `is_rookie` verification** (comparing `card.year` against `rookie_season` / `mlb_played_first` / `draft_year`).

| League | Source & License | Direct Download / Repo | Verified Coverage & Key Fields |
| :--- | :--- | :--- | :--- |
| **MLB** | **`chadwickbureau/register`** *(Open/Public; pushed `2026-11-01`, 134★)* | [github.com/chadwickbureau/register](https://github.com/chadwickbureau/register) (`data/people-0.csv`..`people-f.csv`) | Every MLB + minor-league player in history. Fields verified live: `key_mlbam`, `key_retro`, `key_bbref`, `key_fangraphs`, **`key_sr_nfl`**, **`key_sr_nba`**, **`key_sr_nhl`**, **`key_wikidata`**, `name_first`, `name_last`, `birth_year`, **`mlb_played_first`**, **`mlb_played_last`**. Cross-links multi-sport athletes (Bo Jackson, Deion Sanders, Michael Jordan). |
| **MLB** | **SABR Lahman Baseball Database** *(CC BY-SA 3.0)* | [sabr.org/lahman-database](https://sabr.org/lahman-database/) • R pkg: [github.com/cdalzell/Lahman](https://github.com/cdalzell/Lahman) • Python: `pybaseball` | Complete MLB history 1871–present (CSV/SQL + Negro Leagues via Seamheads). *(Note: legacy `chadwickbureau/baseballdatabank` repo now returns HTTP 404; use SABR directly.)* |
| **NFL** | **`nflverse/nflverse-data`** *(**CC-BY-4.0**, pushed `2026-11-01`, 448★)* | Direct HTTP 200 Parquet/CSV Releases:<br>• [`players.parquet`](https://github.com/nflverse/nflverse-data/releases/download/players/players.parquet) (3.24 MB)<br>• [`draft_picks.parquet`](https://github.com/nflverse/nflverse-data/releases/download/draft_picks/draft_picks.parquet) (0.67 MB)<br>• [`rosters/roster_{1920..2026}.parquet`](https://github.com/nflverse/nflverse-data/releases/tag/rosters) (~570 KB/yr) | **Gold standard for NFL card verification.** `players.csv`/`.parquet` verified live fields: `display_name`, `birth_date`, `position`, `college_name`, **`jersey_number`**, **`rookie_season`**, `last_season`, `latest_team`, **`draft_year`**, `draft_round`, `draft_pick`, `draft_team`, `pfr_id`, `espn_id`, `gsis_id`. `draft_picks` adds `hof` (Hall of Fame) back to 1980; `rosters` covers every team-year back to **1920** (both `roster_2025.parquet` and `roster_2026.parquet` verified HTTP 200). |
| **NBA** | **`swar/nba_api`** *(**MIT**, pushed `2026-11-11`, 3,895★)* | [github.com/swar/nba_api](https://github.com/swar/nba_api) (`src/nba_api/stats/library/data.py`) | Bundles **6,426 historical + active NBA players offline** (`[id, last_name, first_name, full_name, is_active]`) with zero HTTP requests. Pair with `jk2049/cardid` `dt.basketball.players.2026` (`from`/`to`/HOF/college) and Sleeper NBA for active jersey numbers & teams. |
| **NHL** | **Official NHL Bulk Search & Bios Endpoints** *(see §2.2)* | `search.d3.nhle.com` + `api.nhle.com/stats/rest/en/skater|goalie/bios` | One-time bulk dump of all NHL players (`limit=50000&q=*` + paginated bios) provides `sweaterNumber`, `draftYear`, `draftRound`, `draftOverall`, `firstSeasonForGameType` (rookie year), `isInHallOfFameYn`, and `currentTeamName`. |

---

## 2. Free Official & Open Big-4 Sports Player/Roster APIs (`$0/mo`)

All endpoints below were live-tested on **2026-11-19**. Statuses reflect actual unauthenticated Python `httpx` behavior (no browser User-Agent spoofing).

### 2.1 MLB Stats API (Official MLB — **Verified HTTP 200, `$0`, No Auth**)
- **Base URL:** `https://statsapi.mlb.com/api/v1`
- **Auth / Limits:** No API key required; official MLB web/mobile backend. Cache responses locally (e.g., seasonal player dumps refreshed weekly) to stay polite.
- **Verified Endpoints & Returned Card-Validation Fields:**
  1. **Player Name Search:** `GET /people/search?names=Shohei+Ohtani` → HTTP 200. Returns `id` (MLBAM ID), `fullName`, `primaryNumber` (`"17"`), `birthDate`, **`mlbDebutDate`** (`"2018-03-29"` → rookie year = `2018`!), `primaryPosition`.
  2. **All MLB Players for a Season:** `GET /sports/1/players?season=2025` → HTTP 200 (1.54 MB, **1,470 players**). Returns `id`, `fullName`, `primaryNumber`, `birthDate`, **`mlbDebutDate`**, **`draftYear`**, `currentTeam.name`, `primaryPosition`. *(Also swap `sportId=11,12,13,14,16` for Triple-A through Rookie ball to validate **Bowman 1st / MiLB prospect cards**!)*
  3. **Full MLB Draft by Year:** `GET /draft/{year}` (e.g., `/draft/2024` → HTTP 200, 1.27 MB, 26 rounds) — validates **Bowman Draft** picks, schools, teams, and draft years.
  4. **Hydrated Bio + Career Teams:** `GET /people/{mlbId}?hydrate=currentTeam,stats(group=[hitting,pitching],type=[yearByYear])` — validates historical team-on-card for any given card year!

### 2.2 NHL Official APIs (Official NHL — **Verified HTTP 200, `$0`, No Auth**)
> **Deprecation Note:** The legacy `statsapi.web.nhl.com` API was retired in late 2023. Use the three modern NHL endpoints below (documented in [`Zmalski/NHL-API-Reference`](https://github.com/Zmalski/NHL-API-Reference), MIT, 618★).
- **Verified Endpoints & Returned Card-Validation Fields:**
  1. **Fast Player Search (or Full Master Index):**
     `GET https://search.d3.nhle.com/api/v1/search/player?culture=en-us&limit=10&q=Connor+Bedard` → HTTP 200.
     Returns `playerId`, `name`, `positionCode`, `teamAbbrev`, `lastTeamAbbrev`, `lastSeasonId`, **`sweaterNumber`** (`98`), `active`, height/weight, birthplace. *(Use `q=*&limit=50000` once to seed a local SQLite NHL player table.)*
  2. **Player Landing Page (Draft + Career Seasons + Rookie Year):**
     `GET https://api-web.nhle.com/v1/player/{playerId}/landing` (e.g., `8484144` → HTTP 200).
     Returns `firstName`/`lastName`, **`sweaterNumber`**, `currentTeamAbbrev`, **`draftDetails`** (`year: 2023`, `round: 1`, `overallPick: 1`, `teamAbbrev: "CHI"`), `birthDate`, and `seasonTotals` (filtering `leagueAbbrev == "NHL"` gives exact NHL rookie season, e.g., `20232024` → Upper Deck Young Guns year!).
  3. **Team Roster (Current or Historical):**
     `GET https://api-web.nhle.com/v1/roster/{TEAM}/current` or `/v1/roster/{TEAM}/{YYYYYYYY}` (e.g., `/CHI/current` → HTTP 200; returns `forwards`, `defensemen`, `goalies`).
  4. **Bulk Skater & Goalie Bios (Stats REST API):**
     `GET https://api.nhle.com/stats/rest/en/skater/bios?limit=100&cayenneExp=seasonId=20242025` (and `/goalie/bios`) → HTTP 200.
     Returns `draftYear`, `draftRound`, `draftOverall`, **`firstSeasonForGameType`** (exact rookie season!), **`isInHallOfFameYn`**, and `currentTeamName` (live response already reflects **`Utah Mammoth`**!).

### 2.3 NFL Open APIs (`$0`, No Auth)
1. **`nflverse/nflverse-data` (Primary — Recommended):** Pull `players.parquet` (3.24 MB), `draft_picks.parquet` (0.67 MB), and seasonal `rosters/roster_{year}.parquet` directly from GitHub Releases (all verified HTTP 200, CC-BY-4.0) via `httpx` + `pyarrow`/`pandas` or `nflreadpy` into local SQLite. Zero runtime latency, zero rate limits, complete historical coverage back to 1920.
2. **Sleeper Public NFL API (Secondary — Verified HTTP 200):**
   `GET https://api.sleeper.app/v1/players/nfl` → HTTP 200, 14.66 MB JSON, **12,229 NFL players**, no API key required (free for non-commercial use; ~90 req/min limit — **must cache locally**, fetch at most once/day). Returns `full_name`, `team`, `number` (jersey #), `position`, `years_exp` (`0` = rookie!), `college`, `birth_date`.

### 2.4 NBA Open APIs (`$0` & Free-Tier Options)
1. **`swar/nba_api` Offline Static Roster (Primary — Recommended):** `pip install nba_api` (MIT) ships **6,426 historical + active NBA players offline** (`nba_api.stats.static.players.get_players()`) with zero HTTP requests.
   - **Live API Warning:** Live `stats.nba.com` and `cdn.nba.com` endpoints aggressively enforce browser-like headers and Akamai rate limits (**`cdn.nba.com` timed out during our live verification probe**). Do **not** depend on live `stats.nba.com` calls during card scans; use static bundled players + cached Sleeper/BallDontLie lookups instead.
2. **Sleeper Public NBA API (Verified HTTP 200, `$0`, No Auth):**
   `GET https://api.sleeper.app/v1/players/nba` → HTTP 200, 2.55 MB JSON, **2,177 NBA players** (`full_name`, `team`, `number`, `position`, `years_exp`, `birth_date`). Cache locally once/day.
3. **`jk2049/cardid` NBA Roster Snapshot (MIT, Aug 2026):** Bundles historical NBA players with `from`/`to` active years, `hall_of_famer`, `pos`, `college`, and `birth_date` (extract once to CSV/SQLite).
4. **BallDontLie API (`https://api.balldontlie.io` — Free BYOK Tier):** Unified clean JSON REST API across **NBA, NFL, MLB, and NHL**. **Free tier = `$0/mo`** (requires free account API key), rate-limited to **5 req/min** on core player/team endpoints; paid plans start at `$9.99/mo` per league (60 req/min). Good optional BYOK fallback for NBA draft/team lookups when cached locally.

### 2.5 Cross-Sport Free APIs & BaseballCardPedia

| Service | Endpoint | Live Status (2026-11-19) | Auth / Limits | Role in CardScrape |
| :--- | :--- | :--- | :--- | :--- |
| **BaseballCardPedia MediaWiki API** | `https://baseballcardpedia.com/api.php` | **HTTP 200 Live** (`action=query&list=search&srsearch=2024+Topps+Chrome&format=json`) | `$0`, No Auth (MediaWiki polite User-Agent) | **Hidden `$0` Gem for Baseball:** Query set checklists, parallel lists, print runs, and pack odds for MLB sets via standard MediaWiki `query` / `parse` API! |
| **Wikipedia MediaWiki API** | `https://en.wikipedia.org/w/api.php` | **HTTP 200 Live** (already in `web_verify_provider.py`) | `$0`, No Auth | Fallback canonicalizer for retired/obscure athletes and coaches not in current rosters. |
| **Wikidata SPARQL** | `https://query.wikidata.org/sparql` | **HTTP 200 Live** | `$0`, No Auth (strict rate limits; batch/cache) | Structured cross-league entity graph: maps `P3541` (MLBAM), `P3647` (NBA.com), `P3561` (PFR/NFL), `P3522` (NHL.com), `P54` (teams with start/end dates), `P1618` (jersey #), `P413` (position). Great for historical team-year validation! |
| **TheSportsDB v1** | `https://www.thesportsdb.com/api/v1/json/123/searchplayers.php?p=...` | **HTTP 200** with key `123` *(**Warning:** legacy free key `3` is **permanently disabled — HTTP 403**!)* | Free test key `123` (~100 req/min, heavily truncated/capped outputs); v2 API requires `$9/mo` Patreon. | **Low Priority:** Inferior to official MLB/NHL + `nflverse` + `nba_api` due to free-tier result truncation. |
| **ESPN Unofficial API** | `https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{id}/roster` | **HTTP 403** with standard API User-Agent (`CardScrape-Research/1.0`) | Undocumented, unofficial, no SLA, bot-filtered | **Do Not Use as Primary Dependency:** Unofficial endpoints block standard non-browser API clients and can break without notice. Prefer official MLB/NHL + `nflverse` + Sleeper + `nba_api`. |

---

## 3. Dedicated Trading-Card Catalog APIs (Verified Developer Access & Pricing)

### 3.1 Master Comparison Matrix

| Platform | Public Dev API? | Free Tier / Trial | Paid Pricing (2026) | Big-4 Sports Coverage | Key Capabilities & Endpoints | Verdict for CardScrape |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **CardSight AI** ([cardsight.ai](https://cardsight.ai)) | **YES** (OpenAPI 3.0 + official MIT SDKs: Python `cardsightai`, Java/Android, Node, Swift, .NET) | **YES — `$0/mo` Free Tier: 750 calls/month**, no credit card required | Starter `~$14.95/mo` (~5k calls); Ultra `~$199.95/mo` (~100k calls); Enterprise custom | **MLB, NBA, NFL, NHL** (+ Soccer, MMA, Pokémon, MTG, One Piece); **12M–16M+ card catalog** (1933–present)* | `POST /v1/identify/card` (multi-card + slab grade/cert + `parallelSuggestions` + `attributes`), `GET /v1/identify/list/sets` (free pre-flight), `GET /v1/catalog/search`, `/v1/catalog/cards`, `/v1/catalog/parallels`, `/v1/autocomplete/cards`, plus completed sales pricing & pop reports. Auth: `X-API-Key` header. | **#1 BYOK Catalog + Vision API.** Already has a slot in `config.py`, **but `vision_provider.py` has a critical endpoint/schema bug (see §3.2)!** |
| **TradingCardAPI** ([tradingcardapi.com](https://tradingcardapi.com) / [thecardapi.com](https://thecardapi.com)) | **YES** (JSON:API `/v1`) | **14-day free trial** (no CC); **no permanent `$0` tier** | Starter **$19/mo** (1,000 req/day); Pro **$49/mo** (10,000 req/day); Enterprise custom | **16.7M+ cards, 333k+ sets, 16 sports** incl. MLB, NBA, NFL, NHL (291k+ players) | `GET /v1/cards`, `/v1/sets`, `/v1/players`, `/v1/teams`, manufacturers, brands, attributes, permanent UCIDs, parallel-to-parent links, print runs, aggregated sales. | **Best Pure Structured Catalog BYOK** if user needs deep relational checklists/UCIDs beyond CardSight's 750/mo free cap. |
| **Card Hedge / CardHedger** ([cardhedger.com](https://cardhedger.com)) | **YES** (`https://api.cardhedger.com/v1/*` + OpenAPI 3.0 + MCP at `/mcp`) | Consumer app free; dev API uses paid key OR **pay-per-call x402** (no monthly sub) | Tiered dev plans OR **pay-per-call ~$0.01–$0.02 USDC/call** via x402/Stripe rails | Multi-million **Big-4 sports cards** + TCG + pop culture | `POST /v1/cards/card-search`, `/card-match`, `/image-match`, `/comps`, `/card-fmv`, `/prices-by-card`, `/all-prices-by-card` (PSA/BGS/SGC/CGC time series). Auth: `X-API-Key` or x402. | **Strong Optional BYOK** for pay-as-you-go text-to-card resolution (`card-match`) + multi-grader FMV without a `$49.99/mo` fixed sub. |
| **SportsCardsPro / PriceCharting** ([sportscardspro.com](https://www.sportscardspro.com/api-documentation)) | **YES** (`/api/product`, `/api/products` + **bulk CSV price lists per set**) | **None** (API gated behind top tier) | **~$49.99/mo** (~$499.99/yr Legendary/Pro plan) | Extensive Big-4 sports cards + TCG + video games | Text/ID lookup returning penny prices for Ungraded, Grades 7–10, BGS 9.5/10, plus set-level CSV downloads. Auth: `?t=40_CHAR_TOKEN`. **No image recognition.** | **Already wired in `market_provider.py`** (for paid power-users); overkill as a catalog-only tool given CardSight's free tier. |
| **JustTCG** ([justtcg.com](https://justtcg.com)) | **YES** | Free tier available | Tiered | **NO Big-4 Sports** (TCG only: Pokémon, MTG, Lorcana, etc.) | Condition- and printing-specific TCG pricing. | **Do Not Integrate** (out of scope for Big-4 sports cards). |
| **Beckett** ([beckett.com](https://www.beckett.com)) | **NO** public self-serve API (enterprise partnerships only) | N/A | OPG consumer subs; no open dev API | Industry-standard legacy checklists & BGS pop reports | Web checklists & OPG; manual web lookup only. | **Sanctioned Browser Deep Link Only** (no scraping). |
| **CardboardConnection** ([cardboardconnection.com](https://www.cardboardconnection.com)) | **NO** developer API | N/A | Ad-supported web | **Operational Decline (2023–2026):** Key editorial/checklist staff departed in late 2023–2024; updates became sporadic/inconsistent. | Static HTML checklist articles (no CSV/API). Hobby largely migrated to TCDB, Beckett, Breakninja, and Checklist Insider. | **Avoid as Primary Reference** for 2024–2026 releases. |
| **ChasingMajors** ([chasingmajors.com](https://chasingmajors.com)) | **NO** public developer API | N/A | Editorial / WaxAlert | Release calendars, hobby reviews, print-run tracking, checklists | Consumer web articles & WaxAlert box price tracking; no JSON/CSV API. | **Browser Reference / Deep Link Only.** |
| **Breakninja** ([breakninja.com](https://www.breakninja.com)) & **Checklist Insider** ([checklistinsider.com](https://www.checklistinsider.com)) | **NO** public developer API | N/A | Ad-supported web | Up-to-date 2024–2026 Big-4 release checklists & parallel breakdowns | Structured web tables tailored to live breakers & collectors; no bulk API/CSV. | **Better Modern Deep-Link Alternative** to CardboardConnection for 2024–2026 parallel checklists. |
| **Topps** ([topps.com](https://www.topps.com)) & **Panini** ([paniniamerica.net](https://www.paniniamerica.net)) | **NO** developer API | Free public checklists | N/A | First-party checklists (Topps MLB/NBA/NFL; Panini legacy NBA/NFL) | Topps publishes official **PDF checklists** per product release; Panini hosts a searchable web checklist page (sparse official CSV exports). | **Manual/Optional PDF Reference** (or ingest specific personal set PDFs offline if desired). |
| **CollX** ([collx.app](https://www.collx.app)) & **Ludex** ([ludex.com](https://www.ludex.com)) | **NO** public developer API | Consumer mobile apps | CollX Pro / Ludex Pro subs | 20M+ card proprietary visual recognition ecosystems | Closed iOS/Android mobile backends (CollX Pro allows exporting *your own* collection to CSV only). | **Cannot Integrate** (closed consumer apps). |

*\*Note on CardSight AI catalog count: CardSight's website (`cardsight.ai`) advertises 15M–16M+ cards across Baseball, Football, Basketball, Hockey, Soccer, MMA, and TCGs; its Python SDK README header lists 12M+ while an older feature bullet still mentions 6M+ / Hockey coming soon. Use `GET /v1/identify/list/sets` (free pre-flight call) or `GET /v1/catalog/statistics` to verify live set coverage at runtime.*

---

### 3.2 Critical Bug Audit: Fixing CardSight AI in `backend/app/providers/vision_provider.py`

Direct inspection of [`CardSightAI/cardsightai-sdk-python`](https://github.com/CardSightAI/cardsightai-sdk-python) (`identify_card.py`, `identify_card_response.py`, `identification_data.py`, `card_details.py`, `slab_grading_detail.py`) shows that CardScrape's current `_identify_with_cardsight()` (`backend/app/providers/vision_provider.py`, lines 176–212) will fail against the live CardSight API:

| Aspect | Current `vision_provider.py` (Broken) | Verified Official CardSight API Contract |
| :--- | :--- | :--- |
| **Endpoint Path** | `POST https://api.cardsight.ai/v1/identify` | **`POST https://api.cardsight.ai/v1/identify/card`** *(or `/v1/identify/card/segment/{segment}`)* |
| **Top-Level Array Key** | `data.get("matches", [{}])[0]` | **`data.get("detections", [{}])[0]`** (with `success: bool`, `detectedCount: int`) |
| **Card Metadata Path** | Flat keys on `top`: `player`, `set`, `parallel` | Nested **`det["card"]`**: `name` (player), `year`, `manufacturer`, `releaseName` (e.g., `"Topps Chrome"`), `setName` (e.g., `"Base Set"`), `number`, **`numberedTo`** (int print run), **`attributes`** (e.g., `["Rookie", "Autograph"]`), **`parallelSuggestions`** (ranked list with confidence tiers!), **`suggestions`** (alternatives on Medium/Low confidence) |
| **Slab Detection** | Unused | Nested **`det["grading"]`**: `company`, `grade`, `qualifier`, `autoGrade`, **`certNumber`** (reads PSA/BGS/SGC/CGC slabs straight from the photo!) |
| **Catalog & Parallel Enrichment** | Unused | **`GET /v1/catalog/parallels`** (`releaseName`, `year`), **`GET /v1/catalog/cards`** (`name`, `number`, `year`, `manufacturer`), **`GET /v1/catalog/search`** (`q`), **`GET /v1/autocomplete/cards`** |

Using the official MIT SDK (`uv add cardsightai` → `AsyncCardSightAI`) or updating the `httpx` request/parser in `vision_provider.py` immediately turns CardScrape's existing `CARDSIGHT_API_KEY` BYOK slot into a working, **750-scans/month `$0`** Big-4 catalog + parallel + slab identifier.

---

## 4. Concrete Recommendations Ranked by Immediate ROI

Ranked for CardScrape's **`$0/mo` local-first baseline + drop-in BYOK** architecture, referencing exact files in `h:\Projects\CardScrape`:

### Rank 1 (`$0/mo` — Highest Immediate ID Accuracy ROI): Build a Local SQLite Big-4 Player, Team & Rookie Knowledge Base
- **Target Files:** New `backend/app/services/player_catalog.py` + sync script `backend/scripts/sync_big4_players.py`, wired into `backend/app/services/sports_knowledge.py` and `backend/app/providers/web_verify_provider.py`.
- **Sources (100% Free, Verified HTTP 200):**
  - **MLB:** `statsapi.mlb.com/api/v1/sports/1/players?season=YYYY` (+ MiLB `sportId=11..16` for Bowman prospects) + `chadwickbureau/register` (`people-*.csv`).
  - **NFL:** `nflverse/nflverse-data` Releases (`players.parquet` + `draft_picks.parquet` + `roster_2025/2026.parquet`).
  - **NHL:** `search.d3.nhle.com/api/v1/search/player?culture=en-us&limit=50000&q=*` + `api.nhle.com/stats/rest/en/skater|goalie/bios`.
  - **NBA:** `swar/nba_api` static 6,426-player list + Sleeper NBA (`api.sleeper.app/v1/players/nba`) + `jk2049/cardid` `dt.basketball.players.2026`.
- **Concrete Wins:**
  1. **Offline `<5 ms` OCR Player Canonicalization:** Replaces brittle regex-only `_extract_player_name()` and slow per-scan Wikipedia HTTP calls with `RapidFuzz` lookup against ~50,000 verified Big-4 athletes (`player_name`, `sport`, `team`, `jersey_number`, `rookie_year`, `draft_year`, `active_from`, `active_to`, `is_hof`).
  2. **Automatic `is_rookie` Cross-Check:** Even when a rookie logo is obscured by foil glare (or on vintage pre-RC-logo cards), matching `identity.year == player.rookie_year` (or `draft_year` for Bowman Draft / NFL Draft sets) flags `is_rookie = True` with high precision.
  3. **Career-Span Disambiguation (from `jk2049/cardid`):** When two players share a name (e.g., Ken Griffey Sr. vs Jr., Frank Thomas, Mike Williams), tie-break using `card.year` inside `[active_from, active_to]` and `team` match.
  4. **Quick Win Bugfix in `sports_knowledge.py`:** Add missing/rebranded franchises to `TEAM_CATALOG` — notably **`Utah Mammoth` / `Utah Hockey Club` / `Arizona Coyotes`** (NHL), **`Sacramento Athletics`** (MLB), **`Washington Football Team` / `Washington Redskins`** (NFL), and historical NBA/NHL franchises (`Charlotte Bobcats`, `Vancouver Grizzlies`, `Washington Bullets`, `Atlanta Thrashers`, `Minnesota North Stars`).

### Rank 2 (`$0` BYOK Free Tier — 750/mo): Fix CardSight AI Adapter & Add Catalog Parallel Enrichment
- **Target Files:** `backend/app/providers/vision_provider.py`, `backend/app/config.py`.
- **Action:**
  1. Fix `_identify_with_cardsight()` to call `POST https://api.cardsight.ai/v1/identify/card` and parse `detections[0].card` (`name`, `year`, `manufacturer`, `releaseName`, `setName`, `number`, `numberedTo`, `attributes`, `parallelSuggestions`) + `detections[0].grading` (`company`, `grade`, `certNumber`) — or adopt the official MIT `cardsightai` async Python SDK.
  2. Populate `CardIdentity.parallel_candidates` directly from CardSight's `parallelSuggestions` (or cached `GET /v1/catalog/parallels?releaseName=...&year=...` queries stored in `CompsCache` SQLite!) so the Android 1-tap parallel picker shows **set-accurate parallels** instead of generic maker presets (`PARALLEL_PRESETS_BY_MAKER`).
  3. Move CardSight ahead of generic text-only fallbacks when configured, and cache catalog set/parallel responses in `.comps_cache.db` (30-day TTL) so 750 free calls/month lasts a personal collector effortlessly.

### Rank 3 (`$0/mo` — Free Open Checklist Enrichment & Deep Links): Wire BaseballCardPedia API + Wikidata + Modern Checklist Deep Links
- **Target Files:** `backend/app/providers/web_verify_provider.py`, `backend/app/services/comp_cleaner.py`.
- **Action:**
  1. **BaseballCardPedia MediaWiki API (`https://baseballcardpedia.com/api.php`):** For MLB cards where `maker` + `year` + `set_name` are detected, query the free MediaWiki API (cached 30 days in SQLite) to verify set checklists and extract known parallel names for that exact baseball release.
  2. **Live Official API Fallback (MLB & NHL):** If a newly called-up rookie or prospect isn't in the local SQLite dump yet, fall back to `statsapi.mlb.com/api/v1/people/search` (MLB) or `search.d3.nhle.com/api/v1/search/player` + `api-web.nhle.com/v1/player/{id}/landing` (NHL) before hitting Wikipedia/Wikidata.
  3. **Precision Checklist Deep Links in `comp_cleaner.py`:** Alongside TCDB (covered by `research_tcdb.md`), add optional sanctioned deep links to **BaseballCardPedia** (MLB), **Breakninja** / **Checklist Insider** (modern 2024–2026 sets — replacing dead/stale CardboardConnection links).

### Rank 4 (`$0/mo` Phase 4 ML Training — `ml/`): Curated Open CV Dataset Strategy
- **Target Files:** `ml/README.md`, `ml/export_yolo26_litert.py`.
- **Action:**
  1. **Card Boundary & Auto Detection (`yolo26n-obb` / `yolo26n-seg` → LiteRT):** Combine `tradingcards/trading-cards` (`Trading Card`, `Autograph`, CC BY 4.0) + `tcg-5rc9r/trading-card-detection` + `davanstrien/loc-baseball-cards-folder` (2,123 vintage cards) + synthetic background compositing on hands/wood/fabric desks.
  2. **Corner/Edge/Surface Defect Detector (256×256 crops):** Start from **`workeats/card-grader-tvoab`** (`Corner Wear`, `Edge Wear`, `Scratch`, CC BY 4.0) and augment heavily with real Pixel 11 Pro flat + 15° raking-light macro crops from your own cards. **Do not** rely on `samsilverman/PSA-Baseball-Grades` (150×200 px is too blurry for defects) or `GotThatData/sports-cards` (only 127 unlabeled JPGs).
  3. **OCR Regression Test Suite:** Use the 63 front/back pairs in `GotThatData/sports-cards` (MIT) strictly as a lightweight local regression benchmark for `backend/app/services/ocr_engine.py` + `sports_knowledge.py`.
  4. **Lot/Binder Guardrail (Optional):** Fine-tune a tiny MobileNet/YOLO classifier on `connorhoehn/trading_card_display_classification_1_5k_v3` (`solo` vs `grid`/`spread`/`stack`) to warn users importing multi-card gallery screenshots.

### Rank 5 (Optional Paid BYOK Scale-Out): TradingCardAPI or CardHedger
- **Target Files:** `backend/app/config.py`, optional new adapter under `backend/app/providers/`.
- **When to Add:** Only if a power user outgrows CardSight AI's 750/mo free tier and wants either:
  - **TradingCardAPI (`$19/mo` Starter, 1,000 req/day):** Permanent UCIDs, deep parent-to-parallel relational checklists, and print runs across 16.7M+ sports cards (14-day free trial, no CC).
  - **Card Hedge / CardHedger (`~$0.01–$0.02/call` pay-per-call or subscriber key):** Fuzzy text-to-card matching (`/v1/cards/card-match`) + multi-grader FMV/time-series pricing without committing to SportsCardsPro's `$49.99/mo` fixed subscription.
- **Avoid:** Do not spend engineering time building adapters for closed consumer apps (CollX, Ludex), TCG-only APIs (JustTCG), no-API editorial sites (Beckett, CardboardConnection, ChasingMajors), or dead/fragile unofficial endpoints (`travisapi.pythonanywhere.com`, ESPN `site.api.espn.com`, legacy TheSportsDB key `3`).
