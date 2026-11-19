# CardScrape Research Report: Market Comps, Population Reports & 2026 Grading Standards

**Scope:** Big-4 US Sports Cards (MLB, NBA, NFL, NHL) — `$0/mo` baseline + drop-in BYOK API token architecture (`h:\Projects\CardScrape`).  
**Compliance Policy:** Every resource below is classified strictly by sanctioned access mode (**Official API — Free BYOK**, **Official API — Paid/Partner BYOK**, **Sanctioned Web Deep Link — $0 Free**, or **No Public API / Do Not Scrape**). No CAPTCHA-bypass, anti-bot evasion, or unauthorized scraping pipelines are recommended.

---

## Executive Summary & Immediate Codebase Audit Findings

Auditing CardScrape's existing backend (`market_provider.py`, `comp_cleaner.py`, `psa_provider.py`, `roi.py`, `centering.py`) against verified 2026 API documentation and grader fee schedules revealed **six high-impact bugs and immediate upgrade opportunities**:

1. **CRITICAL BUG in `backend/app/providers/market_provider.py` (SportsCardsPro/PriceCharting JSON field mapping):** Lines 138–144 currently map `cib-price` → `PSA_8` (actually **Grade 7/7.5**), `new-price` → `PSA_9` (actually **Grade 8/8.5**), `graded-price` → `PSA_10` (actually **Grade 9**!), and `bgs-10-price` → `BGS_9_5` (actually **BGS 10**, while `box-only-price` is **Grade 9.5**). Fixing this prevents severe valuation inversion in the EV engine.
2. **eBay Browse API precision upgrade (`market_provider.py`):** Currently sends bare keyword queries without `X-EBAY-C-MARKETPLACE-ID: EBAY_US`, without `filter=conditionIds:{4000}` (Raw) vs `filter=conditionIds:{2750}` (Graded), and without `aspect_filter` (`Sport`, `Graded`, `Professional Grader`, `Grade`) or OAuth token caching (tokens last 2 hours; default quota is 5,000 calls/day).
3. **130point.com & eBay Sold deep-link fixes (`comp_cleaner.py`):** `https://130point.com/sales/` is a JS single-page app that processes searches via internal AJAX rather than `?search=`. Add category `261328` (`https://www.ebay.com/sch/261328/i.html?...`) to eBay Sold links, pair 130point with a **"Copy Clean Query + Open 130point"** button (and optional `/cards/?q=` deep-link test), and add free deep-links to **GemRate**, **COMC**, **Fanatics Collect**, **Goldin**, **Heritage**, and **SportsCardsPro**.
4. **PSA Public API underutilized (`psa_provider.py`):** Currently calls only `/cert/GetByCertNumber/{certNumber}` and ignores `SpecID`, `TotalPopulation`, `PopulationHigher`, `/cert/GetImagesByCertNumber/{certNumber}`, and `/pop/GetPSASpecPopulation/{specID}` — all available on the same **free 100 calls/day** Bearer token to unlock live **Gem Rate priors** (`Grade10 / TotalPopulation`).
5. **2026 Grader Fee & Upcharge EV upgrades (`roi.py`):** Update CGC Economy from `$15/$500` to **`$20/$1,000`**, add **TAG** (Value `$29.95` / Base `$39.95` / Standard `$59.95`, **zero value upcharges**), add higher PSA/SGC tiers, and model **probabilistic post-grade upcharges** (`P(10) × tier_diff`) when `V_10` exceeds a tier's Max Declared Value cap.
6. **Centering ceiling calibration fixes (`centering.py`):** SGC 10 Pristine/Gem Mint, BGS 9.5, and CGC 10 Pristine/Gem Mint rules in `centering.py` are currently looser than official 2026 standards, and **TAG** centering tolerances (51/49 Pristine, 55/45 Gem Mint) + the **BGS lowest-subgrade +0.5 anchor rule** are missing.

---

## 1. Master Access & Compliance Matrix

| Resource | Category | Access Mode | Cost / Tier | Programmatic API? | Recommended CardScrape Role |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **eBay Browse API** | Active Comps | Official API (BYOK) | `$0` (Free dev keys, 5,000 calls/day) | Yes (REST + OAuth2) | Active Raw & Graded ask floors (`category_ids=261328`) |
| **eBay Marketplace Insights API** | Sold Comps (90d) | Official API (Partner-Gated) | Limited Release (approval required) | Restricted (not self-serve) | Do not rely on; keep adapter interface optional only |
| **eBay Finding API** | Sold Comps | **DECOMMISSIONED** | Dead (shut down Feb 4–5, 2025) | No (returns HTTP 418) | **Never use** |
| **eBay Sold Web Search** | Sold Comps (90d) | Sanctioned Deep Link | `$0` Free | No | Primary `$0/mo` 1-tap Raw/PSA 10/PSA 9 sold browser link |
| **eBay Terapeak / Product Research** | Sold Comps (3yr) | Web UI (Seller Hub) | `$0` (eBay Seller account) | No public API | Manual power-user lookup for vintage/low-volume cards |
| **130point.com** | Sold Comps + Best Offer | Sanctioned Deep Link | `$0` Free (Web/App) | No public API | Primary `$0/mo` true **Best Offer accepted** & auction comp check |
| **SportsCardsPro / PriceCharting** | Historical Sold Valuations | Official API (BYOK) + Free Web | **`$49/mo`** Legendary (API/CSV); `$0` Web | Yes (REST + 24h CSV) | Primary BYOK automated Raw/7/8/9/9.5/10 sold comp engine |
| **COMC** | Raw/Mid-End Ask Floors | Sanctioned Deep Link | `$0` Free | No public API | `$0/mo` Raw & low-to-mid-end market floor check |
| **Fanatics Collect (ex-PWCC)** | Auction Sold & Marketplace | Sanctioned Deep Link | `$0` Free | No public API | `$0/mo` Graded auction history & Card Ladder estimates |
| **Goldin** | High-End Auction Comps | Sanctioned Deep Link | `$0` Free | No public API | `$0/mo` High-end / Grail realized price check |
| **Heritage Auctions** | Vintage & High-End Comps | Sanctioned Deep Link | `$0` Free | No public API | `$0/mo` Vintage & pre-war/HOF realized auction archive |
| **Alt (`alt.xyz`)** | Graded Comps & Alt Value | Paid Web/App Research | `~$15/mo` Research tier | No self-serve public API | Manual deep-link / power-user slab lookup |
| **Card Ladder** | Multi-Venue Sales (100M+) | Paid Sub / Partner API | `$20/mo` or `$200/yr` Pro; Partner credits | Commercial/Partner only | Deep-link / power-user comp verification |
| **Market Movers (SCI)** | Multi-Venue Comps & Pop | Paid Subscription | `~$50/mo` Pro (7-day trial) | No public API | Not suitable for CardScrape API integration |
| **PSA Public API** | Cert Verify, Images, Pop | Official API (BYOK) | `$0` Free (100 calls/day, PSA account) | Yes (REST + Swagger) | Instant slab ID, slab images, `SpecID` pop & Gem Rate prior |
| **GemRate** | Universal Pop & Gem Rate | Free Web + Partner API | `$0` Web; B2B contract for API | Partner-only (`api.gemrate.com/v1`) | `$0/mo` multi-grader pop/gem-rate deep-link; optional partner BYOK |
| **TAG Grading (DIG Reports)** | Cert, 1000-pt Score, Pop | Sanctioned Web / QR Deep Link | `$0` Free | No public API | Scan slab QR → open `my.taggrading.com/card/{cert}` optical report |
| **SGC / BGS / CGC** | Cert Verify & Pop Reports | Sanctioned Web Deep Links | `$0` Free | No public APIs | 1-tap cert verification & pop report lookup from slab scans |

---

## 2. Live & Historical Sold Comps Resources (Raw vs. Graded Big-4)

### 2.1 eBay Browse API (`$0` Free BYOK — Active Listings Only)
* **Official Documentation:** [eBay Buy Browse API Overview](https://developer.ebay.com/api-docs/buy/browse/overview.html) | [`item_summary/search`](https://developer.ebay.com/api-docs/buy/browse/resources/item_summary/methods/search)
* **OAuth2 Token Endpoint:** `POST https://api.ebay.com/identity/v1/oauth2/token` (`grant_type=client_credentials`, `scope=https://api.ebay.com/oauth/api_scope`). **Implementation note:** Cache the Bearer token in memory (~7,200s TTL) instead of requesting a fresh token on every search call.
* **Rate Limit:** **5,000 calls/day** default production quota per application (expandable via eBay's free Application Growth Check).
* **Critical Limitation:** The Browse API returns **ACTIVE listings only** (fixed price and live auctions). It has **no sold or completed filter**. Use it strictly for active market floors (`raw_active_floor`, `graded_active_floors`) and never conflate active asking prices with realized comps.
* **Mandatory Headers & Parameters for Category `261328` (Sports Trading Card Singles):**
  * Header: `X-EBAY-C-MARKETPLACE-ID: EBAY_US`
  * Category parameter: `category_ids=261328`
  * **Condition ID Filter (`filter` param):** eBay migrated trading cards off legacy `3000` to two strict Condition IDs:
    * **Ungraded / Raw:** `filter=conditionIds:{4000}`
    * **Graded Slab:** `filter=conditionIds:{2750}`
    * Optional buying option filter (avoid $0.99 opening auction bids distorting ask floors!): `filter=conditionIds:{2750},buyingOptions:{FIXED_PRICE}`
  * **`aspect_filter` Syntax Rule:** eBay requires `categoryId:261328` **both** in `category_ids` and as the prefix inside `aspect_filter` (using a colon `:`, **not** `=`), with special characters URL-encoded (`:` → `%3A`, `{` → `%7B`, `}` → `%7D`, parentheses escaped with backslash inside `{...}` when required):
    * **Raw Big-4 query:**
      ```http
      GET https://api.ebay.com/buy/browse/v1/item_summary/search
        ?category_ids=261328
        &q=2023+Topps+Chrome+Victor+Wembanyama+%231
        &filter=conditionIds:{4000},buyingOptions:{FIXED_PRICE}
        &aspect_filter=categoryId:261328,Sport:{Basketball},Graded:{No}
        &sort=price
        &limit=25
      ```
    * **Graded PSA 10 Big-4 query:**
      ```http
      GET https://api.ebay.com/buy/browse/v1/item_summary/search
        ?category_ids=261328
        &q=2023+Topps+Chrome+Victor+Wembanyama+%231
        &filter=conditionIds:{2750},buyingOptions:{FIXED_PRICE}
        &aspect_filter=categoryId:261328,Sport:{Basketball},Graded:{Yes},Professional%20Grader:{Professional%20Sports%20Authenticator%20\(PSA\)},Grade:{10}
        &sort=price
        &limit=25
      ```
  * **Official eBay Condition Descriptor IDs (Category `261328`)** — useful if parsing `conditionDescriptors` returned on full item details (`GET /buy/browse/v1/item/{item_id}`) or building future listing-export features:
    * `27501` (**Professional Grader**): `275010` = PSA, `275011` = BCCG, `275012` = BVG, `275013` = BGS, `275014` = CSG, `275015` = CGC, `275016` = SGC, `2750114` = MNT, `2750123` = Other.
    * `27502` (**Grade**): `275020` = 10, `275021` = 9.5, `275022` = 9, `275023` = 8.5, `275024` = 8.
    * `27503` (**Certification Number**): free-text cert string (can be fed straight into PSA Public API!).
    * `40001` (**Raw Card Condition**): `400010` = Near Mint or Better, `400011` = Excellent, `400012` = Very Good, `400013` = Poor.
  * **Big-4 `Sport` Aspect Values:** `Baseball`, `Basketball`, `Football`, `Ice Hockey`.

### 2.2 eBay Finding API (Dead) & Marketplace Insights API (Gated)
* **Finding API (`findCompletedItems`):** Permanently **decommissioned February 4–5, 2025**. Calls fail (HTTP 418 / error). Do not reference or build against it.
* **Marketplace Insights API:** Active (`GET /buy/marketplace_insights/v1_beta/item_sales/search`, ~90-day sold window), **but remains strictly "Limited Release"** — closed to general/independent developers and requires enterprise/partner approval via eBay Developer Support.
* **Terapeak / eBay Product Research:** Provides up to **3 years** of sold history inside eBay Seller Hub (free for sellers), but has **no public API**.
* **Sanctioned `$0/mo` eBay Sold Web Deep-Links** (upgrade for `comp_cleaner.py` — adds category `261328`!):
  * Raw Sold: `https://www.ebay.com/sch/261328/i.html?_nkw={encoded_raw}&LH_Sold=1&LH_Complete=1&_sop=13`
  * PSA 10 Sold: `https://www.ebay.com/sch/261328/i.html?_nkw={encoded_psa10}&LH_Sold=1&LH_Complete=1&_sop=13&Grade=10`
  * PSA 9 Sold: `https://www.ebay.com/sch/261328/i.html?_nkw={encoded_psa9}&LH_Sold=1&LH_Complete=1&_sop=13&Grade=9`

### 2.3 130point.com (`$0` Free — Best Offer Accepted & Multi-Auction Comps)
* **Official Site:** `https://130point.com/sales/` (also native iOS/Android apps)
* **Why It Matters:** eBay web sold results strike through Buy-It-Now prices when a **Best Offer** is accepted, hiding the real transaction price. 130point reveals the **true accepted Best Offer price** and also aggregates realized prices from Goldin, Fanatics Collect, Heritage, MySlabs, and more.
* **API & ToS Reality:** **No public REST API.** Third-party scraping proxies (e.g., Anakin Wire / Apify actors) exist commercially but are **not sanctioned** by 130point; CardScrape should **not** scrape 130point programmatically.
* **URL Parameter & Search Syntax Findings (Important Fix for `comp_cleaner.py`):**
  * `https://130point.com/sales/` runs as a JavaScript Single-Page Application using internal POST/AJAX requests; passing `?search=...` on `/sales/` is **not a documented or reliable deep-link parameter** (unlike `comp_cleaner.py` line 73).
  * Third-party hobby guides document a card-search URL route at `https://www.130point.com/cards/?q={encoded_query}`, though `/sales/` remains the canonical interactive Best-Offer tool.
  * **Search Syntax Rules:** Use clean space-separated tokens: `[Year] [Brand/Set] [Player] [Card #] [Parallel]` (e.g., `2023 Topps Chrome Victor Wembanyama 1 Silver Prizm`). **Avoid** boolean operators (`AND`, `OR`, `NOT`) and eBay minus exclusions (`-PSA -lot`), as 130point's backend does not parse boolean queries reliably. Users can also paste an eBay Item Number directly.
  * **Best Android UX Pattern:** Provide a **"Copy Query & Open 130point"** action button that copies the clean space-separated query to the Android clipboard and opens `https://130point.com/sales/` in a Chrome Custom Tab (plus an optional `https://www.130point.com/cards/?q=...` shortcut).

### 2.4 SportsCardsPro / PriceCharting API (Primary BYOK Paid Sold-Comp Engine)
* **Official Documentation:** [SportsCardsPro API Docs](https://www.sportscardspro.com/api-documentation) / [PriceCharting API Docs](https://www.pricecharting.com/api-documentation) (shared backend & schema)
* **Subscription & Cost:** Requires the **Legendary** tier at **$49/month** (Free and Collector tiers do not include API tokens or bulk CSVs). Token is a 40-character string passed as query parameter `t=`.
* **Exact Endpoints:**
  * Search up to 20 matching cards: `GET https://www.sportscardspro.com/api/products?t={TOKEN}&q={QUERY}`
  * Fetch single card by ID / UPC / query: `GET https://www.sportscardspro.com/api/product?t={TOKEN}&id={PRODUCT_ID}`
  * **Sanctioned `$0/mo` Free Web Deep-Link:** `https://www.sportscardspro.com/search-products?q={encoded_base}&type=prices`
* **VERIFIED Trading Card JSON Field Mapping (Fixes Critical Bug in `market_provider.py`!):**  
  All prices are returned as **integer US pennies** (e.g., `1732` = `$17.32`). Because PriceCharting originally modeled video games, **video-game JSON keys are repurposed for sports cards**:

| JSON Key | Video Game Meaning | **Verified Sports Card Meaning** | Current `market_provider.py` Status |
| :--- | :--- | :--- | :--- |
| `loose-price` | Loose cart/disc | **Ungraded / Raw** | Correct (`RAW`) |
| `cib-price` | Complete in Box | **Graded 7 / 7.5** | **BUG** — currently mapped to `PSA_8`! |
| `new-price` | Factory Sealed | **Graded 8 / 8.5** | **BUG** — currently mapped to `PSA_9`! |
| `graded-price` | WATA/VGA Graded | **Graded 9** | **BUG** — currently mapped to `PSA_10`! |
| `box-only-price` | Box Only | **Graded 9.5** | **MISSING** — not mapped |
| `manual-only-price` | Manual Only | **PSA 10** | **BUG** — only fallback behind `graded-price`! |
| `bgs-10-price` | *(Card/Comic field)* | **BGS 10** | **BUG** — currently mapped to `BGS_9_5`! |
| `condition-17-price` | *(Card/Comic field)* | **CGC 10** | **MISSING** — not mapped |
| `condition-18-price` | *(Card/Comic field)* | **SGC 10** | **MISSING** — not mapped |
| `condition-19-price` | *(Card/Comic field)* | **CGC 10 Pristine** | **MISSING** — not mapped |
| `condition-20-price` | *(Card/Comic field)* | **BGS 10 Black Label** | **MISSING** — not mapped |
| `condition-21-price` | *(Card/Comic field)* | **TAG 10** | **MISSING** — not mapped |
| `product-name` / `console-name` | Title / Platform | Card Name / Set Name | Verify `console-name` matches target Year + Set! |

* **Rate Limits & ToS:** Bulk CSV downloads (regenerated every 24 hours) are hard-limited to **1 download per 10 minutes**. API calls require responsible throttling (no rapid hammering — excessive bursts trigger HTTP 500 or token revocation), **local caching is explicitly encouraged** (CardScrape's SQLite `.comps_cache.db` fits perfectly), and data is licensed for personal/internal app use only (no public raw-feed redistribution).
* **Matching Accuracy Tip:** Because `/api/products?q=...` returns up to 20 products (not always sorted with the exact parallel first), `market_provider.py` should score candidates against `identity.year`, `identity.set_name`, `identity.card_number`, and `identity.parallel` (using `console-name` + `product-name`) instead of blindly grabbing `products[0]`.

### 2.5 Other Major Comps Marketplaces & Analytics Platforms

| Platform | Coverage & Strength | Public API? | Pricing | Sanctioned Deep-Link / Integration Pattern |
| :--- | :--- | :--- | :--- | :--- |
| **COMC** | Millions of low-to-mid-end Raw & slabbed Big-4 singles; great for realistic Raw asking floors | No | `$0` Free web | Path-based URL: `https://www.comc.com/Cards/={encoded_base}` or sport-filtered `https://www.comc.com/Cards/Baseball,sr,vDetails,i100` (`aUngraded` for raw) |
| **Fanatics Collect** *(formerly PWCC)* | Weekly/Premier auctions + vault; PWCC archive migrated here; embeds **Card Ladder** value estimates | No | `$0` Free web | Marketplace: `https://www.fanaticscollect.com/marketplace?q={encoded_base}` ; Sales archive: `https://www.fanaticscollect.com/sales-history` |
| **Goldin** | High-end modern & vintage realized auction prices (includes buyer's premium) | No | `$0` Free web | `https://goldin.co/buy?search={encoded_base}` (Do not use unofficial Apify scrapers) |
| **Heritage Auctions** | Premier vintage, pre-war, and high-grade HOF auction realized archives | No | `$0` Free web | `https://sports.ha.com/c/search-results.zx?Ntt={encoded_base}` (individual lots at `sports.ha.com/itm/...`) |
| **Alt (`alt.xyz`)** | Graded slab valuations ("Alt Value"), cert-based Instant Pricer, liquid auctions | No self-serve API | `~$15/mo` Research tier | Web portal: `https://app.alt.xyz/` (best for slab cert research) |
| **Card Ladder** | 100M+ verified sales across eBay, Fanatics Collect, Goldin, Heritage, Alt; proprietary indexes | Partner/Commercial credits only | `$20/mo` or `$200/yr` Pro (some PSA bundles) | Power-user manual verification (`https://www.cardladder.com/`) |
| **Market Movers** *(SCI)* | Multi-marketplace comps, pop tracking, portfolio & CSV import | No public API | `~$50/mo` Pro (7-day trial) | Consumer app only; no BYOK path |

### 2.6 Open-Source GitHub Comp & Valuation Tools (Verified Repositories)
* **`Aendoarphin/comps_v1`** ([github.com/Aendoarphin/comps_v1](https://github.com/Aendoarphin/comps_v1)) — Python (`PyQt6`, `requests`, `matplotlib`) desktop trading card sold-price analyzer & outlier/trend visualizer; useful reference for price-distribution UI charts.
* **`dave-melillo/pokemonix`** ([github.com/dave-melillo/pokemonix](https://github.com/dave-melillo/pokemonix)) — Includes `sports_card_extractor.ipynb`: Vision LLM + Pydantic structured sports card extraction mapped directly to marketplace search URL generation.
* **`jeremy6680/sports-cards-inventory`** ([github.com/jeremy6680/sports-cards-inventory](https://github.com/jeremy6680/sports-cards-inventory)) — Python (`Flask`, `pandas`, `Chart.js`) collection ROI & financial gain/loss dashboard; good lightweight schema inspiration for CardScrape portfolio tracking.
* **`tostenzel/psa-prizes`** ([github.com/tostenzel/psa-prizes](https://github.com/tostenzel/psa-prizes)) — Python financial analyzer for PSA Auction Prices Realized (CAGR, grade distributions, historical multipliers). *ToS caution:* Use its financial/CAGR math patterns only; do **not** deploy automated scraping against PSA web pages when the official PSA Public API exists.
* **`samsilverman/PSA-Baseball-Grades`** ([github.com/samsilverman/PSA-Baseball-Grades](https://github.com/samsilverman/PSA-Baseball-Grades)) — Public dataset of baseball card images labeled by PSA grade, **but images are only 150×200 px with no license** (too low-resolution for corner/edge/surface defect training; use only as a conceptual reference).
* **`TravisGibbs/SportsCardToolLib`** ([github.com/TravisGibbs/SportsCardToolLib](https://github.com/TravisGibbs/SportsCardToolLib)) — Python library for sports card checklist querying and search string construction; **note: unmaintained since Sep 2023 and its hosted API (`travisapi.pythonanywhere.com`) is dead (HTTP 404)** — reuse local string/query helper patterns only, never the dead endpoint.

---

## 3. Grading Company Cert-Verification & Population-Report Resources

### 3.1 PSA Public API (`$0` Free BYOK — Gold Standard for Certs, Slab Scans & Pop Reports)
* **Base URL:** `https://api.psacard.com/publicapi`
* **Swagger UI & OpenAPI Spec:** `https://api.psacard.com/publicapi/swagger` | `https://api.psacard.com/publicapi/swagger.json`
* **Official Portal & Docs:** `https://www.psacard.com/publicapi/documentation`
* **Authentication:** `Authorization: Bearer <access_token>` (free token generated with a standard PSA account).
* **Rate Limit:** **100 API calls per day** on the free tier. Exceeding returns quota-exceeded JSON with `retry-after` (`"API calls quota exceeded! maximum admitted 100 per Day. Please contact collectors-apis@collectors.com"`). **Aggressive SQLite caching is mandatory** (`cert_number` metadata is immutable; `SpecID` pop reports can be cached for 7–30 days!).
* **Verified Swagger Endpoints:**

| Method & Endpoint | Returns | CardScrape Integration Value |
| :--- | :--- | :--- |
| `GET /cert/GetByCertNumber/{certNumber}` | `PSACert` (`CertNumber`, `SpecID`, `Year`, `Brand`, `Category`, `CardNumber`, `Subject`, `Variety`, `CardGrade`, `TotalPopulation`, `PopulationHigher`) | Already in `psa_provider.py` — **upgrade to also capture `SpecID`, `CardGrade`, `TotalPopulation`, and `PopulationHigher`**! |
| `GET /cert/GetByCertNumberForFileAppend/{certNumber}` | Compact cert fields for batch append | Optional batch import |
| `GET /cert/GetImagesByCertNumber/{certNumber}` | Official front & back PSA slab scan image URLs | Display verified slab scans directly in Android `CardDetailScreen` |
| `GET /pop/GetPSASpecPopulation/{specID}` | `PSASpecPopSummaryModel` (grade-by-grade pop breakdown including `Grade10`, `Grade9`, `Grade8`, total graded) | **Massive EV upgrade:** Compute real **PSA Gem Rate (`Grade10 / Total`)** and **Mint-or-Better Rate** for any card once its `SpecID` is known! |
| `GET /order/GetProgress/{orderNumber}` | Live grading order stage | Future "My Submissions" tracker |
| `GET /order/GetSubmissionProgress/{submissionNumber}` | Batch submission progress | Future "My Submissions" tracker |

* **Free Web Deep-Link (`$0` without token):** `https://www.psacard.com/cert/{certNumber}`

### 3.2 GemRate (Best Cross-Grader Pop Report & Gem-Rate Analytics)
* **Coverage:** Unified population reports, grade distributions, and **Gem Rate %** across **PSA, BGS, SGC, and CGC** (note: TAG is tracked separately on TAG's own portal).
* **Free Web Interface (`$0/mo`):** `https://www.gemrate.com/universal-search` — lets collectors paste any card query (or listing title) and instantly see cross-company pop totals, Gem Rates, and direct eBay Sold links.
* **Official Partner REST API (`https://api.gemrate.com/v1`):**
  * Auth: `x-api-key: YOUR_API_KEY`
  * Verified Endpoints:
    * `GET /v1/certs/{grader}/{cert}` (multi-grader cert lookup across PSA, BGS, SGC, CGC!)
    * `GET /v1/cards/{gemrate_id}/population` (unified multi-grader pop & gem rates)
    * `GET /v1/search/structured` (`<year> <set_name> <card_subject_name> <parallel> <card_number>`)
    * `GET /v1/catalogs/{catalog}` (bulk CSV catalogs)
  * **Access Reality:** **B2B / commercial partner contract only** — there is no self-serve free tier or consumer credit-card signup.
* **CardScrape Strategy:** Include `https://www.gemrate.com/universal-search` in `$0/mo` deep links with a copy-query helper so the user can check real Gem Rates before submitting borderline cards; reserve a clean optional BYOK provider slot if a partner key is ever supplied.

### 3.3 TAG Grading — Public DIG Optical Grading Reports (`$0` Free Deep-Link Goldmine)
* **Cert Number Format:** 8 characters — 1 uppercase letter + 7 digits (e.g., `M9956859`).
* **Public DIG Report Deep-Links:** `https://my.taggrading.com/card/{certNumber}` (and slab QR shortlink `https://tagd.co/{certNumber}`).
* **Public Pop Report:** `https://my.taggrading.com/` (portal pop report with 100–1000 score leaderboard rankings).
* **API Status:** No official public developer REST API.
* **Why TAG DIG Reports Matter for CardScrape:** Every TAG slab's QR code opens a public **Digital Imaging & Grading (DIG)** report exposing photometric stereo scans, exact front/back L/R & T/B centering percentages, itemized defect coordinates ("dings"), and the **100–1000 TAG Score**. On Android, scanning a TAG QR code can open the verified DIG report in 1 tap — and users can also cross-check CardScrape's centering calculator against their own real TAG DIG reports to calibrate accuracy!

### 3.4 SGC, BGS (Beckett), and CGC Cert Verification & Pop Portals

| Grader | Cert Format (Regex Hint) | Official Public API? | Sanctioned Cert Deep-Link (`$0`) | Pop Report Portal (`$0`) |
| :--- | :--- | :--- | :--- | :--- |
| **PSA** | 7–9 digits (`^\d{7,9}$`) | **Yes** (100/day free) | `https://www.psacard.com/cert/{cert}` | `https://www.psacard.com/pop` (+ API `/pop/GetPSASpecPopulation/{specID}`) |
| **SGC** | 7 digits (black label) or `XXXXXXX-XXX` / 10 digits (legacy) | No | `https://gosgc.com/cert-code-lookup` | `https://gosgc.com/pop-report` |
| **BGS / BVG / BCCG** | 10 digits (`^\d{10}$`) | No | `https://www.beckett.com/grading/card-lookup?item_type=BGS&item_id={cert}` | `https://www.beckett.com/grading/pop-report` |
| **CGC Cards** | 7 digits (new CAR) or 10 digits (legacy) | No | `https://www.cgccards.com/certlookup/{cert}/` | `https://www.cgccards.com/population-report/` |
| **TAG** | 1 uppercase + 7 digits (`^[A-Z]\d{7}$`) | No | `https://my.taggrading.com/card/{cert}` (`https://tagd.co/{cert}`) | `https://my.taggrading.com/` |

---

## 4. Current 2026 Grading Fees, Declared-Value Caps & Upcharge Rules

> **Note:** Grading companies periodically adjust entry-tier availability and turnaround estimates based on backlog. All fees below reflect verified 2026 public schedules; CardScrape's `roi.py` should keep these as updatable defaults while continuing to support `custom_fees` overrides in Settings.

### 4.1 PSA (2026 Reorganized Tiers — Strict Post-Grade Upcharges)
* **Source:** `psacard.com/services/tradingcardgrading` (late-2026 tier structure; Value Bulk / Value Plus / Value Max paused pending phased rollout).

| Service Level | Fee / Card | Max Declared Value (MDV) | Est. Turnaround | Upcharge Rule |
| :--- | :---: | :---: | :---: | :--- |
| **Value** *(reopened Oct 2026)* | **$39.99** | $500 | 90–100 bus. days | Auto-upcharged if post-grade FMV > $500 |
| **Standard** *(introduced Sept 2026)* | **$59.99** | $1,000 | 70–80 bus. days | Auto-upcharged if post-grade FMV > $1,000 |
| **Priority** *(formerly Regular)* | **$79.99** | $1,500 | 50–60 bus. days | Auto-upcharged if post-grade FMV > $1,500 |
| **Express** | **$199.00** | $2,500 | 20–30 bus. days | Auto-upcharged if post-grade FMV > $2,500 |
| **Super Express** | **$349.00** | $5,000 | 10–15 bus. days | Auto-upcharged if post-grade FMV > $5,000 |
| **Premier** *(formerly Walk-Through)* | **$599.00** | $10,000 | 7–10 bus. days | Auto-upcharged if post-grade FMV > $10,000 |
| **Premium 1+** | **$999.00+** | $25,000+ | 5–7 bus. days | Scales up to $9,999+ tiers |

* **Upcharge Mechanics:** Declared Value is the card's **post-grade fair market value**, not raw value. If a card submitted at Value ($39.99, $500 cap) gems a PSA 10 worth $850, PSA bills the $20.00 upcharge difference to Standard ($59.99) before shipping. MDV also caps PSA's maximum transit/custody liability.

### 4.2 SGC (2026 Fee Schedule — Baseline Shifted to $50)
* **Source:** `gosgc.com` (standard-size raw cards; entry baseline increased from historical $15 to $50).

| Max Declared Value (MDV) | Standard (40+ Bus. Days) | Expedited (2–3 Bus. Days) |
| :--- | :---: | :---: |
| **$1,500** | **$50.00** | — |
| **$3,500** | **$85.00** | **$150.00** |
| **$7,500** | — | **$250.00** |
| **$20,000** | — | **$500.00** |
| **$50,000** | — | **$1,000.00** |
| **$100,000** | — | **$2,000.00** |
| **$100,000+** | — | **$3,750.00** + $375 per extra $10,000 |

* **Upcharge Mechanics:** Automatic upcharge if post-grade FMV exceeds the submitted tier's MDV cap.

### 4.3 BGS / Beckett (2026 Turnaround-Based Tiers + Subgrades)
* **Source:** `beckett.com/grading` (note: Beckett periodically pauses Base/Standard dynamically during backlogs).

| Tier | Fee / Card | Est. Turnaround | Subgrades | Declared Value & Upcharge Policy |
| :--- | :---: | :---: | :--- | :--- |
| **Base** | **$14.95** (no subs) / **$17.95** (w/ subs) | ~75–90+ bus. days | Optional | No strict value-tier brackets; DV sets return shipping insurance & max liability cap |
| **Standard** | **$34.95** | ~45 bus. days | Included | Same; severe under-declaration or Pristine/Black Label outcomes may incur fee/insurance adjustment |
| **Express** | **$79.95** | ~15 bus. days | Included | Same |
| **Priority** | **$124.95** | ~5 bus. days | Included | Same |

* **Key Advantage:** Unlike PSA/SGC/CGC, BGS prices primarily by **turnaround speed** rather than strict declared-value brackets — making BGS Standard/Express especially attractive in EV modeling on high-value cards ($1,000–$3,000+) where PSA would force Express ($199) or Super Express ($349). Subgrades are **required** to qualify for a **BGS 10 Black Label**.

### 4.4 CGC Cards (2026 Direct US Fee Schedule)
* **Source:** `cgccards.com/submit/services-fees` (paid CGC Associate/Premium/Elite memberships save 10%–20%; invoice handling fee applies).

| Tier | Fee / Card | Max Declared Value (MDV) | Est. Turnaround | Notes |
| :--- | :---: | :---: | :---: | :--- |
| **Bulk** | **$17.00** | $500 | ~150 working days | 25-card minimum (mix allowed) |
| **Economy** | **$20.00** | $1,000 | ~90 working days | No card minimum *(fix `roi.py`: currently `$15/$500`!)* |
| **Standard** | **$55.00** | $3,000 | ~10 working days | Mid-tier speed |
| **Express** | **$100.00** | $10,000 | ~5 working days | High-value tier |

### 4.5 TAG Grading (2026 Flat-Fee Schedule — **ZERO Value Upcharges**)
* **Source:** `taggrading.com` (lower tiers Value/Base periodically subject to capacity caps/drops).

| Tier | Fee / Card | Min Cards | Est. Turnaround | Built-In Insurance Cap | Included Features |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Value** | **$29.95** | 10 | ~90 bus. days | Up to $250 | 1–10 Grade + DIG Report |
| **Base** | **$39.95** | 5 | ~60 bus. days | Up to $500 | 1–10 Grade + DIG Report |
| **Standard** | **$59.95** | None | ~45 bus. days | Up to $1,000 | **1,000-pt TAG Score**, Card Rank, Premium Slab Imaging |
| **Priority** | **$79.95** | None | ~30 bus. days | Up to $1,500 | Adds 360° Slab Video + TAG Score |
| **Express** | **$149.95** | None | ~10 bus. days | Up to $2,500 | Express + TAG Score |
| **Premier** | **$299.95** | None | 3–5 bus. days | Up to $5,000 *(+$10k opts)* | Enhanced DIG+ 1,000-pt subscores |

* **Key Advantage:** **Zero value upcharges** — tier dollar caps are solely built-in insurance limits, never penalty triggers if a card gems high.

### 4.6 eBay 2026 Selling Fees (For `roi.py` Net-Proceeds Calibration)
* **Trading Cards Final Value Fee (no Store / Starter Store):** **13.25%** on total sale amount up to **$7,500** per item, dropping to **2.35%** on the portion above $7,500, plus **$0.40/order** (orders > $10) or **$0.30/order** (orders ≤ $10).
* **Important EV Detail:** eBay calculates 13.25% on `item_price + buyer_shipping + buyer_sales_tax` (typically ~7–8% sales tax), making the **effective selling fee on card value ~14.2%–14.5% + $0.40** for non-PC flips!

---

## 5. Official Centering & Subgrade Standards Comparison (PSA, SGC, BGS, CGC, TAG)

| Grader | Top "Pristine / Black" Tier | "Gem Mint" Tier | "Mint+ / Mint" Tier | Subgrades / Special Formula |
| :--- | :--- | :--- | :--- | :--- |
| **PSA** | *(None — PSA 10 is top)* | **PSA 10 Gem Mint:** **55/45** front, **75/25** back *(officially tightened from 60/40 in 2025/2026)* | **PSA 9 Mint:** 60/40 front, 90/10 back. **PSA 8:** 65/35 front, 90/10 back | No subgrades. Eye-appeal discretion occasionally allows ~56/44 front if rest is flawless. |
| **SGC** | **SGC 10 Pristine (Gold):** **50/50** front **and** back | **SGC 10 Gem Mint:** **55/45** front **and** back | **SGC 9.5 Mint+:** **55/45** front **and** back. **SGC 9:** 60/40 front | No subgrades. Note: `centering.py` currently allows 75/25 back for SGC 10 GM and 52/48 for Pristine — **too lenient!** |
| **BGS** | **BGS 10 Black Label:** **50/50** front, **55/45** back + **Quad 10 subgrades**.<br>**BGS 10 Gold Pristine:** 50/50 front (~52/48 rare tolerance), 55/45 back + typically three 10s & one 9.5 | **BGS 9.5 Gem Mint:** **55/45** front (both axes), **60/40** back | **BGS 9 Mint:** **55/45** front, **70/30** back | **4 Subgrades (0.5 steps). Lowest-Subgrade Anchor Rule:** Final grade **cannot exceed the lowest subgrade by more than +0.5** (e.g., `10/10/10/8.5` → max `9.0`; cannot hit `9.5` if any subgrade < `9.0`). |
| **CGC Cards** | **CGC 10 Pristine:** **50/50** front (virtually flawless under 10x) | **CGC 10 Gem Mint:** **55/45** front, **75/25** back | **CGC 9.5 Mint+:** ~60/40 front, 80/20 back | No subgrades (retired in 2023 CSG→CGC merger). `centering.py` currently allows 55/45 Pristine & 60/40 Gem Mint — **too lenient!** |
| **TAG** | **TAG 10 Pristine (10P, Score 990–1000):** **~51/49** front, **~54.5/45.5** back (sports cards) | **TAG 10 Gem Mint (Score 950–989):** **~55/45** front, **~70/30** back (sports cards) | **TAG 9 Mint (Score 850–949):** stricter computer-vision rubric | Automated photometric **100–1000 point scale** + DIG defect map; **currently missing from `centering.py`!** |

---

## 6. Concrete Implementation Blueprint for CardScrape

### 6.1 `backend/app/providers/market_provider.py`
1. **Fix SportsCardsPro field mapping immediately:**
   ```python
   mapping = {
       "RAW": cents_to_usd("loose-price"),
       "PSA_7": cents_to_usd("cib-price"),
       "PSA_8": cents_to_usd("new-price"),
       "PSA_9": cents_to_usd("graded-price"),
       "BGS_9_5": cents_to_usd("box-only-price"),
       "PSA_10": cents_to_usd("manual-only-price"),
       "BGS_10": cents_to_usd("bgs-10-price"),
       "CGC_10": cents_to_usd("condition-17-price"),
       "SGC_10": cents_to_usd("condition-18-price"),
       "CGC_10_PRISTINE": cents_to_usd("condition-19-price"),
       "BGS_10_BLACK": cents_to_usd("condition-20-price"),
       "TAG_10": cents_to_usd("condition-21-price"),
   }
   ```
   And rank returned `products` by token similarity against `(year, set_name, player_name, card_number, parallel)` using both `console-name` and `product-name` instead of blindly selecting `products[0]`.
2. **Upgrade eBay Browse API calls:**
   * Cache the OAuth2 `access_token` in memory for `expires_in - 120` seconds.
   * Add header `"X-EBAY-C-MARKETPLACE-ID": "EBAY_US"`.
   * Use `filter=conditionIds:{4000},buyingOptions:{FIXED_PRICE}` for Raw and `filter=conditionIds:{2750},buyingOptions:{FIXED_PRICE}` + `aspect_filter=categoryId:261328,Sport:{...},Graded:{Yes},Professional Grader:{Professional Sports Authenticator \(PSA\)},Grade:{10}` for PSA 10 / PSA 9 (properly URL-encoded via `httpx` params), and `sort=price` to obtain accurate active buy-it-now floors.

### 6.2 `backend/app/services/comp_cleaner.py`
* Update `build_free_deep_links(identity)` to include category `261328` on eBay Sold links and expand `$0/mo` sanctioned deep-links:
  * `ebay_sold_raw`: `https://www.ebay.com/sch/261328/i.html?_nkw={encoded_raw}&LH_Sold=1&LH_Complete=1&_sop=13`
  * `ebay_sold_psa10`: `https://www.ebay.com/sch/261328/i.html?_nkw={encoded_psa10}&LH_Sold=1&LH_Complete=1&_sop=13&Grade=10`
  * `ebay_sold_psa9`: `https://www.ebay.com/sch/261328/i.html?_nkw={encoded_psa9}&LH_Sold=1&LH_Complete=1&_sop=13&Grade=9`
  * `130point_sales`: `https://130point.com/sales/` (pair with Android clipboard copy of clean `base_query` without `-PSA`/boolean operators)
  * `130point_cards`: `https://www.130point.com/cards/?q={encoded_base}`
  * `sportscardspro_web`: `https://www.sportscardspro.com/search-products?q={encoded_base}&type=prices`
  * `gemrate_pop`: `https://www.gemrate.com/universal-search` (pair with clipboard copy of `base_query`)
  * `comc_raw`: `https://www.comc.com/Cards/={encoded_base}`
  * `fanatics_collect`: `https://www.fanaticscollect.com/marketplace?q={encoded_base}`
  * `goldin`: `https://goldin.co/buy?search={encoded_base}`
  * `heritage`: `https://sports.ha.com/c/search-results.zx?Ntt={encoded_base}`
* Add a helper `build_cert_deep_link(grader: str, cert: str) -> str` for PSA (`/cert/{cert}`), CGC (`/certlookup/{cert}/`), BGS (`/grading/card-lookup?item_type=BGS&item_id={cert}`), TAG (`https://my.taggrading.com/card/{cert}`), and SGC (`https://gosgc.com/cert-code-lookup`).

### 6.3 `backend/app/providers/psa_provider.py`
* Parse `SpecID`, `CardGrade`, `TotalPopulation`, and `PopulationHigher` from `/cert/GetByCertNumber/{certNumber}`.
* Add `fetch_psa_spec_population(spec_id, token)` calling `GET /pop/GetPSASpecPopulation/{specID}` and `fetch_psa_cert_images(cert_number, token)` calling `GET /cert/GetImagesByCertNumber/{certNumber}` — backed by long-TTL SQLite caching to stay well inside the **100 calls/day** free quota.
* Feed observed `gem_rate = grade_10 / total_pop` into `centering.py` / `roi.py` as a Bayesian sanity-check warning (e.g., flag "Tough Gem: historical PSA 10 rate is only 14% on this card — condition sensitivity is high!").

### 6.4 `backend/app/services/roi.py` & `backend/app/services/centering.py`
* **Update `DEFAULT_GRADER_FEES` (`roi.py`):**
  * PSA: Value (`$39.99`, `$500` MDV), Standard (`$59.99`, `$1,000`), Priority (`$79.99`, `$1,500`), Express (`$199.00`, `$2,500`), Super Express (`$349.00`, `$5,000`).
  * SGC: Standard (`$50.00`, `$1,500`), Standard High (`$85.00`, `$3,500`).
  * CGC: Bulk (`$17.00`, `$500`, 25-min), Economy (`$20.00`, `$1,000`), Standard (`$55.00`, `$3,000`).
  * BGS: Base w/ Subgrades (`$17.95`, no DV cap), Standard (`$34.95`, no DV cap), Express (`$79.95`, no DV cap).
  * TAG: Value (`$29.95`, `$250` ins, 10-min, **no upcharge**), Base (`$39.95`, `$500` ins, 5-min, **no upcharge**), Standard (`$59.95`, `$1,000` ins, **no upcharge**).
* **Model Probabilistic Upcharges (`roi.py`):** Instead of only comparing `expected_gross` to `max_declared_value_usd`, compute exact expected fee per grade outcome `k ∈ {10, 9, 8, <=7}`:
  $$\mathbb{E}[\text{GradingFee}] = \sum_{k} P(k) \cdot \text{TierFeeForValue}(\text{grader}, \max(\text{tier.base\_dv}, V_k))$$
  For **TAG** (no value upcharges), `TierFeeForValue` remains flat at `tier.fee_usd`. Also default `selling_fee_pct` to `0.1325` + `$0.40` fixed order fee (with optional ~1% sales-tax-fee buffer toggle for non-PC flips, and `0.0235` marginal fee above `$7,500`).
* **Calibrate `centering.py`:** Tighten SGC (`50/50` F&B Pristine, `55/45` F&B Gem Mint), BGS (`55/45` F / `60/40` B for 9.5 + implement the `min_subgrade + 0.5` overall ceiling rule), CGC (`50/50` F Pristine, `55/45` F / `75/25` B Gem Mint), and add `tag_centering_ceiling` (`51/49` F / `54.5/45.5` B for 10P, `55/45` F / `70/30` B for 10 GM).

---

## 7. Cited Sources

1. eBay Developers Program — Buy Browse API (`item_summary/search`, `aspect_filter`, `X-EBAY-C-MARKETPLACE-ID`, Condition Descriptors `2750`/`4000`/`27501`/`27502`/`27503`/`40001`, 5,000 calls/day quota): https://developer.ebay.com/api-docs/buy/browse/resources/item_summary/methods/search
2. eBay Developers Program — Finding API Decommission (Feb 2025) & Marketplace Insights Limited Release: https://developer.ebay.com/api-docs/buy/marketplace-insights/overview.html
3. eBay Seller Fees — Trading Cards Final Value Fee (13.25% up to $7,500, 2.35% above, $0.30/$0.40 per order): https://www.ebay.com/help/selling/fees-credits-invoices/selling-fees
4. PriceCharting / SportsCardsPro Official API Documentation & Legendary Subscription ($49/mo): https://www.pricecharting.com/api-documentation and https://www.sportscardspro.com/api-documentation
5. 130point.com — Best Offer & Multi-Auction Sold Comps: https://130point.com/sales/
6. COMC / Fanatics Collect / Goldin / Heritage / Alt / Card Ladder / Market Movers: https://www.comc.com/ , https://www.fanaticscollect.com/ , https://goldin.co/ , https://sports.ha.com/ , https://alt.xyz/ , https://www.cardladder.com/ , https://www.sportscardinvestor.com/
7. PSA Public API Documentation, Swagger Spec & Grading Standards/Fees: https://www.psacard.com/publicapi/documentation , https://api.psacard.com/publicapi/swagger , https://www.psacard.com/gradingstandards , https://www.psacard.com/services/tradingcardgrading
8. GemRate Universal Pop Report & Partner API (`api.gemrate.com/v1`): https://www.gemrate.com/universal-search
9. SGC Grading Services, Cert Verification & Grading Scale: https://gosgc.com/ , https://gosgc.com/cert-code-lookup
10. Beckett (BGS) Grading Services, Subgrades & Cert Lookup: https://www.beckett.com/grading , https://www.beckett.com/grading/card-lookup
11. CGC Cards Services, Fees, Grading Scale & Cert Lookup: https://www.cgccards.com/submit/services-fees/ , https://www.cgccards.com/card-grading/grading-scale/ , https://www.cgccards.com/certlookup/
12. TAG Grading Tiers, DIG Optical Reports & 1,000-Point Rubric: https://taggrading.com/ , https://my.taggrading.com/
13. Open-Source GitHub Repositories: `Aendoarphin/comps_v1`, `dave-melillo/pokemonix`, `jeremy6680/sports-cards-inventory`, `tostenzel/psa-prizes`, `samsilverman/PSA-Baseball-Grades`, `TravisGibbs/SportsCardToolLib`.
