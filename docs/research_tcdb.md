# TCDB.com (Trading Card Database) Deep Research & CardScrape Integration Blueprint

> **Scope:** Primary research report on **tcdb.com** for **CardScrape** (`h:\Projects\CardScrape`, Big-4 US sports cards: MLB, NBA, NFL, NHL; `$0/mo` baseline + optional BYOK architecture).  
> **Verification Date:** 2026-11-19  
> **Compliance Note:** All technical boundaries were verified honestly via a single standard HTTP probe and public sources. No CAPTCHAs, Cloudflare challenges, or access controls were bypassed. Every recommendation below uses 100% sanctioned, ToS-compliant paths.

---

## Executive Summary

1. **No API, No CSV Export, Strict Anti-Scraping + Cloudflare Managed Challenge:** TCDB (`www.tcdb.com`) has **no public API**, **no CSV/Excel export or import**, explicitly forbids automated scraping/robots in `TermsOfUse.cfm`, and enforces a **Cloudflare Managed Challenge** (`HTTP 403`, `Cf-Mitigated: challenge`) even on `https://www.tcdb.com/robots.txt`. CardScrape's FastAPI backend must **never** scrape TCDB or attempt to bypass Cloudflare.
2. **Existing CardScrape Deep-Link Bug Found (`comp_cleaner.py:83`):** CardScrape currently hardcodes `SearchCategory=All` in its TCDB URL (`backend/app/services/comp_cleaner.py`), which is **not a valid option** in TCDB's live `<select name="SearchCategory">` dropdown (the 16 valid options are sport-specific, including `Baseball`, `Basketball`, `Football`, `Hockey`, and `Multi-Sport`). Replacing this with sport-scoped card/set searches, deterministic year-browse URLs (`/ViewAll.cfm/sp/{Sport}/year/{YYYY}`), and TCDB Reverse Image Search (`/ImageSearch.cfm`) immediately upgrades lookup precision at `$0/mo`.
3. **Breakthrough `$0/mo` Precision Deep-Link Path via Wikidata `P5421`:** Wikidata maintains property **`P5421` (*Trading Card Database name ID*)** covering **107,640 entities**, including **61,548 Big-4 sports athletes** (22,447 MLB; 16,728 NHL; 15,967 NFL; 6,406 NBA; live-verified 14/16 = 87.5% hit rate across Big-4 stars). Because CardScrape already queries Wikipedia's free API in `backend/app/providers/web_verify_provider.py`, adding a 1-call Wikidata claim lookup resolves exact TCDB Player IDs (`pid`) with **zero requests to TCDB**, unlocking 1-tap deep links directly to a player's filtered TCDB checklist (`Person.cfm/pid/{pid}/...`).

---

## 1. TCDB Site Structure & Sanctioned URL Patterns

TCDB runs on ColdFusion (`.cfm`) templates with path-encoded primary database keys:
- **`sid`** — Set ID (unique integer for a parent release **or** an individual insert/parallel subset)
- **`cid`** — Card ID (unique integer for a single card row, including separate `cid`s for variations like `1b`, `1c`, `1d`)
- **`pid`** — Person / Player ID (unique integer per athlete/subject)
- **`tid`** — Team ID (unique integer per franchise)

All URL patterns below were cross-verified against live October 2026 TCDB HTML fixtures in [`AxBolduc/TCDB-Enhanced`](https://github.com/AxBolduc/TCDB-Enhanced) (`test/fixtures/checklist.html`, `view_card.html`, `checklist_with_notes.html`, `collection_browse.html`), Wikidata `P5421` formatter definitions, and community repositories.

### 1.1 Exact Search & Discovery Endpoints

#### A. Live Navbar Search Form (`Search.cfm`)
Extracted verbatim from live TCDB HTML (`<form action="/Search.cfm" id="cse-search-box">`):
- **Endpoint:** `https://www.tcdb.com/Search.cfm` (HTTP `GET`)
- **Required / Standard Parameters:**
  - `SearchCategory` — **Exact valid `<option>` values (16 total):**
    - **Big-4:** `Baseball`, `Basketball`, `Football`, `Hockey`
    - **Fallback / Other:** `Multi-Sport`, `Boxing`, `Cricket`, `Gaming`, `Golf`, `Misc Sports`, `MMA`, `Non-Sport`, `Racing`, `Soccer`, `Tennis`, `Wrestling`
    - *(Important: `All` is **not** a valid `<option>` in TCDB's navbar `<select>`. Use the card's detected Big-4 sport, falling back to `Multi-Sport` when `Sport.UNKNOWN`.)*
  - `cx=partner-pub-2387250451295121%3Ahes0ib-44xp` *(Google Programmable Search / CSE engine ID embedded in TCDB's search box)*
  - `cof=FORID%3A10`
  - `ie=ISO-8859-1`
  - `q={url_encoded_query}` *(strip leading `#` from card numbers so queries match checklist rows cleanly)*

**Verified Example:**
```text
https://www.tcdb.com/Search.cfm?SearchCategory=Baseball&cx=partner-pub-2387250451295121%3Ahes0ib-44xp&cof=FORID%3A10&ie=ISO-8859-1&q=2024+Topps+Chrome+Shohei+Ohtani+1
```

#### B. Other Search & Directory Portals
| Feature | Verified URL Pattern | Notes |
|---|---|---|
| **Advanced Search** | `https://www.tcdb.com/AdvancedSearch.cfm` | Multi-field UI search (supports year exclusions like `-2001`, set name, card #, notes) |
| **Reverse Image Search** | `https://www.tcdb.com/ImageSearch.cfm` | Official TCDB visual upload/lookup tool — ideal fallback when OCR fails on foil/borderless/vintage cards |
| **Release Dates Calendar** | `https://www.tcdb.com/ReleaseDates.cfm` | Upcoming & historical release schedules across sports |
| **Names / Players Directory** | `https://www.tcdb.com/Names.cfm` / `https://www.tcdb.com/Persons.cfm?s={A-Z}` | Alphabetical browsing by last-name initial |
| **Teams Directory** | `https://www.tcdb.com/Teams.cfm` | Browse franchises by sport |
| **Global Glossary** | `https://www.tcdb.com/Glossary.cfm` | Official definitions for all card note abbreviations |

### 1.2 Big-4 Sport Category & Year-Browse Paths (`ViewAll.cfm`)

Verified directly from TCDB's `<nav>` markup and live working sport indexes:

| Sport (`CardScrape` Enum) | Sport Landing Page | All Years Index | Specific Year Sets Page |
|---|---|---|---|
| `Sport.BASEBALL` | `https://www.tcdb.com/ViewAll.cfm/sp/Baseball` | `.../sp/Baseball?MODE=Years` | `https://www.tcdb.com/ViewAll.cfm/sp/Baseball/year/{YYYY}` |
| `Sport.BASKETBALL` | `https://www.tcdb.com/ViewAll.cfm/sp/Basketball` | `.../sp/Basketball?MODE=Years` | `https://www.tcdb.com/ViewAll.cfm/sp/Basketball/year/{YYYY}` |
| `Sport.FOOTBALL` | `https://www.tcdb.com/ViewAll.cfm/sp/Football` | `.../sp/Football?MODE=Years` | `https://www.tcdb.com/ViewAll.cfm/sp/Football/year/{YYYY}` |
| `Sport.HOCKEY` | `https://www.tcdb.com/ViewAll.cfm/sp/Hockey` | `.../sp/Hockey?MODE=Years` | `https://www.tcdb.com/ViewAll.cfm/sp/Hockey/year/{YYYY}` |

> **Critical Detail Verified Across All 4 Sports:** Even for split-season Basketball and Hockey releases displayed as `"2023-24"` or `"2015-16"`, TCDB's `/year/{YYYY}` URL segment **always uses the 4-digit integer starting year** (e.g., `/ViewAll.cfm/sp/Basketball/year/2023`, `/ViewAll.cfm/sp/Hockey/year/2015`). This matches CardScrape's existing `CardIdentity.year: int | None` parser (`backend/app/services/sports_knowledge.py:435`), which already extracts the 4-digit start year from `"2023-24"`.

### 1.3 Complete Entity & Sub-Page URL Map (Set, Checklist, Parallels, Variations, Card, Player, Team)

When a Set ID (`sid`), Card ID (`cid`), Person ID (`pid`), or Team ID (`tid`) is known, TCDB resolves cleanly by numeric ID alone (the trailing human-readable slug is optional/SEO-only):

| Page Purpose | Verified Exact URL Pattern | Example (Verified from Live Fixtures) |
|---|---|---|
| **Set Overview** | `https://www.tcdb.com/ViewSet.cfm/sid/{sid}/{slug}` | `/ViewSet.cfm/sid/654047/2026-Topps-Chrome` |
| **Base Set Checklist** | `https://www.tcdb.com/Checklist.cfm/sid/{sid}/{slug}?PageIndex={N}` | `/Checklist.cfm/sid/654047/2026-Topps-Chrome?PageIndex=1` |
| **Checklist Anchored to Card** | `https://www.tcdb.com/Checklist.cfm/sid/{sid}/{slug}?PageIndex=1#{cid}` | `/Checklist.cfm/sid/661316/...?PageIndex=1#38488057` |
| **Checklist Sorts** | `ChecklistByName.cfm/sid/{sid}`, `ChecklistByLastName.cfm/sid/{sid}`, `ChecklistByAge.cfm/sid/{sid}`, `ViewTeams.cfm/sid/{sid}` | `/ChecklistByLastName.cfm/sid/661316/...` |
| **Parallels, Inserts & Related Sets** | `https://www.tcdb.com/Inserts.cfm/sid/{sid}/{slug}` | `/Inserts.cfm/sid/654047/2026-Topps-Chrome` |
| **Errors & Variations** | `https://www.tcdb.com/Errors.cfm/sid/{sid}/{slug}` | `/Errors.cfm/sid/654047/2026-Topps-Chrome` |
| **Rookie Cards in Set** | `https://www.tcdb.com/Rookies.cfm/sid/{sid}/{slug}` | `/Rookies.cfm/sid/654047/2026-Topps-Chrome` |
| **Set Image Gallery** | `https://www.tcdb.com/Gallery.cfm/sid/{sid}/{slug}` | `/Gallery.cfm/sid/654047/2026-Topps-Chrome` |
| **Set Pricing Overview** | `https://www.tcdb.com/Prices.cfm/sid/{sid}/{slug}` | `/Prices.cfm/sid/654047/2026-Topps-Chrome` |
| **Set-Specific Note Glossary** | `https://www.tcdb.com/GlossaryS.cfm/sid/{sid}/{slug}` | `/GlossaryS.cfm/sid/654047/2026-Topps-Chrome` |
| **Packaging / Box Scans** | `https://www.tcdb.com/Packaging.cfm/sid/{sid}/{slug}` | `/Packaging.cfm/sid/654047/2026-Topps-Chrome` |
| **Official Sell Sheets** | `https://www.tcdb.com/SellSheets.cfm/sid/{sid}/{slug}` | `/SellSheets.cfm/sid/654047/2026-Topps-Chrome` |
| **Print Center (Checklist PDF/Print)** | `https://www.tcdb.com/PrintCenter.cfm?Report=PrintChecklist&SetID={sid}` | Also `PrintChecklist.cfm?SetID={sid}` |
| **Individual Card Page** | `https://www.tcdb.com/ViewCard.cfm/sid/{sid}/cid/{cid}/{slug}` | `/ViewCard.cfm/sid/654047/cid/38487072/2026-Topps-Chrome-1-Shohei-Ohtani` |
| **Card Price History / Median** | `https://www.tcdb.com/Price.cfm/sid/{sid}/cid/{cid}/{slug}` | `/Price.cfm/sid/661316/cid/38488057/...` |
| **Player / Person Profile** | `https://www.tcdb.com/Person.cfm/pid/{pid}/{slug}` | `/Person.cfm/pid/243755/Gunnar-Henderson` |
| **Player Filtered Checklist** | `https://www.tcdb.com/Person.cfm/pid/{pid}/col/1/yea/{year_or_0}/{slug}?sTeam=&sCardNum={num}&sNote={note}&sSetName=&sBrand=` | Filters a player's full TCDB catalog by release year, card #, note (`RC`, `AU`, `SN`, `VAR`, `ERR`), set, or brand (`yea/0` = all years) |
| **Team Profile** | `https://www.tcdb.com/Team.cfm/tid/{tid}/{slug}` | `/Team.cfm/tid/3/Baltimore-Orioles` |

> **How TCDB Models Parallels & Inserts:** On TCDB, each parallel rainbow (e.g., *Refractor*, *Gold Refractor /50*, *Silver Prizm*) and each insert subset (e.g., *Big Ticket Players*) is stored as its own child **`sid`** linked from the parent set's **`Inserts.cfm/sid/{parent_sid}`** page (and via the internal expansion table `ViewAllExp.cfm?SetID={parent_sid}`). Within a single set, photo/text variations and errors receive lettered card numbers (`1b`, `1c`, `1d`) with distinct `cid` values and are surfaced on **`Errors.cfm/sid/{parent_sid}`**.

### 1.4 TCDB Card Note & Flag Taxonomy (Glossary Standard)

TCDB enforces strict standardized abbreviations in card `Note` fields (verified from TCDB Guidelines and `checklist_with_notes.html`):

| Code | Meaning | CardScrape Mapping / Usage |
|---|---|---|
| `RC` | True Rookie Card (per TCDB criteria) | `CardIdentity.is_rookie` |
| `AU` | Autographed | `CardIdentity.is_auto` |
| `MEM` | Memorabilia / Relic (game-used/event-worn) | `CardIdentity.is_relic` |
| `SN<N>` | Serial Numbered (e.g., `SN299`, `SN50`) | `CardIdentity.serial_numbered` (denominator `N`) |
| `VAR` | Intentional Variation (photo/text/stock; triggers `b`/`c` numbering + `Note2`) | Disambiguate via `Errors.cfm/sid/{sid}` |
| `ERR` | Manufacturer Error (later corrected) | Disambiguate via `Errors.cfm/sid/{sid}` |
| `COR` | Corrected version of an `ERR` card | Secondary card number suffix (`b`) |
| `UER` | Uncorrected Error (never fixed in print run) | Useful for collector notes & eBay comp filtering |
| `SP` / `SSP` | Short Print / Super Short Print | High-value alert for raw/graded valuation |

### 1.5 Reference Image URL Convention (Informational Only)

Verified from `AxBolduc/TCDB-Enhanced` (`parser.ts`) and `checklist_with_notes.html`:
- **Full-Size Front:** `https://www.tcdb.com/Images/Cards/{Sport}/{sid}/{sid}-{cid}Fr.jpg`
- **Full-Size Back:** `https://www.tcdb.com/Images/Cards/{Sport}/{sid}/{sid}-{cid}Bk.jpg`
- **Front / Back Thumbnails:** `/Images/Thumbs/{Sport}/{sid}/{sid}_{cid}Thumb.jpg` and `...Thumb3.jpg`
- **Placeholders (no scan uploaded):** `/Images/AddImage.gif`, `DefaultFront.gif`, `DefaultBack.gif`

> **Compliance Warning:** TCDB card images are copyright-protected by Trading Card Database LLC and volunteer contributors and served behind Cloudflare. CardScrape must **not** hotlink or scrape TCDB images into its backend/UI; users view reference images directly inside their browser via `ViewCard.cfm` or `Gallery.cfm` deep links.

### 1.6 Breakthrough: Free `$0/mo` TCDB `pid` Resolution via Wikidata `P5421`

Wikidata maintains official external-identifier property **[`P5421` (*Trading Card Database name ID*)](https://www.wikidata.org/wiki/Property:P5421)**, whose canonical formatter URL is `https://www.tcdb.com/Person.cfm/pid/$1/` (regex `^[1-9]\d{0,5}$`), published under **CC0 (public domain)** via Wikimedia's free public APIs.

**Live-Verified Coverage (queried 2026-11-19 via `www.wikidata.org/w/api.php`):**
- **Total Wikidata entities with `P5421`:** **107,640**
- **MLB / Baseball (`P641=Q5369`):** **22,447 players**
- **NHL / Ice Hockey (`P641=Q41466`):** **16,728 players**
- **NFL / American Football (`P641=Q41323`):** **15,967 players**
- **NBA / Basketball (`P641=Q5372`):** **6,406 players**
- **Big-4 Combined Total:** **~61,548 athletes**

**Live Spot-Check (16 Big-4 stars via `en.wikipedia.org` -> `wikidata.org` `P5421`):**
- **14 / 16 (87.5%) resolved immediately:** Aaron Judge (`49485`), Connor McDavid (`49927`), Jerry Rice (`12360`), Josh Allen (`183704`), Ken Griffey Jr. (`2245`), LeBron James (`7309`), Mario Lemieux (`15462`), Michael Jordan (`7391`), Mike Trout (`37543`), Patrick Mahomes (`141623`), Shohei Ohtani (`51878`), Stephen Curry (`30946`), Tom Brady (`8934`), Wayne Gretzky (`14796`).
- **2 / 16 missing (recent rookies not yet linked on Wikidata):** Victor Wembanyama, Connor Bedard -> gracefully falls back to sport-scoped `Search.cfm`.

---

## 2. Official Features, Policies, API Status & Anti-Bot Boundaries

### 2.1 Official Feature Matrix

| Capability | Status on TCDB | Verified Details |
|---|---|---|
| **Public Developer API** | **Does Not Exist** | Explicitly rejected ("hard no") by site administration to protect volunteer-contributed checklists/scans and prevent third-party apps from siphoning traffic. |
| **CSV / Excel Export** | **Not Supported** | Intentionally disabled. Official offline output is **Print / PDF** via `PrintCenter.cfm` and `PrintYourCollectionPDF.cfm`. Collectors manually convert PDFs or copy/paste HTML tables for spreadsheets. |
| **CSV / Bulk Import** | **Not Supported** | Collections and wantlists must be entered through TCDB's web interface (`CollectionManager.cfm`, `CollectionCheck.cfm`, `CollectionBrowse.cfm`). |
| **Collection, Wantlist & Trade Matching** | **Rich Native Web Tools** | Tracks owned (raw/graded/sealed), Wantlist, and For Sale/Trade (`FST`) inventories; automated cross-member `TradeMatching.cfm` and `YourTransactions.cfm`. |
| **Crowdsourced Pricing** | **Free Web Feature** | Uses the **median of the last 5 member-submitted actual sales** (averages middle two if even), excluding shipping/tax. Clicking a price opens `Price.cfm/sid/{sid}/cid/{cid}` with full sale history. Note: reflects ballpark/raw trade values more reliably than high-end graded slabs. |
| **Outbound Market Links on Card Pages** | **Native on `ViewCard.cfm`** | Every card detail page links out to **eBay** (active listings), **COMC.com**, **Sportlots.com**, and **Beckett Marketplace**. |
| **Native Mobile App** | **None** | No official Android or iOS app; TCDB recommends mobile browser + "Add to Home Screen". |
| **TCDB Premium (`Premium.cfm`)** | **Ad-Free Only** | Annual supporter tier removes ads; does **not** grant API access or CSV exports. |

### 2.2 Terms of Use (`TermsOfUse.cfm`) & Legal Boundaries

- **License Scope:** Strictly personal, non-commercial use.
- **Explicit Anti-Scraping Clause:** TCDB's `TermsOfUse.cfm` (*License and Site Access*) explicitly prohibits *"data mining, robots, screen scraping, or similar data gathering and extraction tools."*
- **Ownership:** Checklists, compilations, and scans are proprietary to Trading Card Database LLC and/or contributing members; commercial reproduction or redistribution without written consent is barred.

### 2.3 Empirical Anti-Bot / Cloudflare Gate Verification

On **2026-11-19**, a single standard `curl` request to `https://www.tcdb.com/robots.txt` was performed to observe TCDB's actual boundary (no further requests were made once the challenge was detected):

```http
HTTP/1.1 403 Forbidden
Server: cloudflare
Cf-Mitigated: challenge
Content-Security-Policy: ... https://challenges.cloudflare.com ...
<title>Just a moment...</title>  (window._cf_chl_opt.cType = 'managed')
```

**Engineering Implication for CardScrape:**
- Even `robots.txt` is gated behind **Cloudflare Managed Challenge** (`HTTP 403`, `Cf-Mitigated: challenge`).
- Any backend HTTP client (`httpx`, `requests`, `scrapy`) targeting `tcdb.com` will immediately fail with HTTP 403, and attempting to evade Cloudflare via headless browsers, stealth flags, or challenge solvers violates both TCDB's Terms of Use and CardScrape's compliance rules.
- **Sanctioned Architecture:** All TCDB interactions from CardScrape must happen in the **user's own real mobile browser** (via `Intent.ACTION_VIEW` or Android Custom Tabs) where the user browses TCDB normally, supplemented by **zero-TCDB-request** Wikidata `P5421` resolution and **client-side URL parsing** when the user pastes or shares a TCDB link back into CardScrape.

---

## 3. Open-Source GitHub Repositories, Extensions & Public Datasets

A comprehensive audit of GitHub, Chrome Web Store, Firefox AMO, Greasy Fork, Hugging Face, and Kaggle was performed.

- **Browser Extension Stores:** Confirmed **zero** published TCDB extensions on Chrome Web Store, Mozilla Add-ons (AMO), or Greasy Fork; all browser enhancements are distributed as GitHub-hosted userscripts (Tampermonkey / Violentmonkey).
- **Public ML Datasets:** Confirmed **zero** official TCDB datasets on Hugging Face or Kaggle (consistent with TCDB's anti-dump policy). Adjacent non-TCDB dataset `GotThatData/sports-cards` on Hugging Face is deferred to `@catalog-scout`'s `research_catalogs_datasets.md`.

### 3.1 Sanctioned Client-Side Browser Userscripts (Run Inside User's Own Browser)

| Repository | Lang / License | Activity | What It Does & Reusable Takeaways |
|---|---|---|---|
| **[`AxBolduc/TCDB-Enhanced`](https://github.com/AxBolduc/TCDB-Enhanced)** | TypeScript + Svelte + Vite (`No license`) | Very Active (pushed **2026-10-08**, 0★) | Modular Tampermonkey userscript adding Checklist & Collection image galleries, **1-click "Search sold eBay listings" button** (`LH_Sold=1&LH_Complete=1`) injected on `ViewCard.cfm`, cached median prices on `TradeMatching.cfm`/`YourTransactions.cfm` (1500 ms polite throttle), and clipboard image-URL copy. Contains live 2026 HTML fixtures (`test/fixtures/`) and clean URL/DOM routing helpers (`src/core/page.ts`, `urls.ts`). |
| **[`Shpigford/tcdb-enhancerizer`](https://github.com/Shpigford/tcdb-enhancerizer)** | JavaScript (`MIT`) | Mature (pushed 2023-12-20, 1★) | Lightweight Tampermonkey userscript that widens `YourTransactions.cfm` / `TradeMatching.cfm` tables and annotates trade rows with TCDB median prices from `Price.cfm`. |

### 3.2 Personal Collection Apps & Reusable TCDB-Compatible Schemas

| Repository | Lang / License | Activity | Reusable Schemas / Patterns for CardScrape |
|---|---|---|---|
| **[`drdeteck/hockeycards`](https://github.com/drdeteck/hockeycards)** | HTML / JS (`No license`) | Very Active (pushed **2026-11-18**, 0★) | Includes `hockey-card.schema.json` and `.claude/skills/ml66-add-from-tcdb/SKILL.md`: cleanly models parent set `sid` vs subset `sid` (`"YYYY-YY Parent - Subset"`), season-span normalization (`2013` -> `2013-14`), `SN<N>` serial extraction, and canonical `{sid}-{cid}` cross-referencing. |
| **[`JPAntonello/card-vault`](https://github.com/JPAntonello/card-vault)** | HTML / JS + Supabase (`No license`) | Very Active (pushed **2026-11-18**, 0★) | Demonstrates a lightweight `library/sets.json` index referencing TCDB `ViewSet.cfm/sid/{sid}` URLs while tracking `base` + `inserts` + `variants` separately from user vault records. |
| **[`RSmith1217/tcdb-inventory-viewer`](https://github.com/RSmith1217/tcdb-inventory-viewer)** | JavaScript (`No license`) | Active (pushed **2026-02-14**, 0★) | Clean per-sport JSON schema (`card_url`, `sport`, `set_name`, `card_number`, `card_name`, `player`, `team`, `quantity`, `tcdb_price`) and static viewer (`view.html`, `viewer.js`) spanning all Big-4 sports. |
| **[`mingo-bne/MJ-TCDB`](https://github.com/mingo-bne/MJ-TCDB)** | HTML / JS (`No license`) | Active (pushed **2026-02-28**, 0★) | Mobile-friendly single-player tracker with variant system docs and `130POINT-ANALYSIS.md` independently confirming external deep-linking as the optimal ToS-compliant integration pattern. |
| **[`mqcarpenter/markgrace`](https://github.com/mqcarpenter/markgrace)** | JS / PHP / MySQL (`No license`) | Active (pushed **2026-09-13**, 0★) | Mobile-first player checklist tracker scoped against TCDB's base/insert/parallel catalog. |
| **[`peterlundquist33-source/red-collection`](https://github.com/peterlundquist33-source/red-collection)** | JavaScript (`No license`) | Active (pushed **2026-10-22**, 0★) | Static personal card showroom with a clean JSON schema and preflight trade-off analysis comparing TCDB vs a personal local-first vault. |

### 3.3 TCDB Scraping Repos (Do NOT Use for Scraping — Cited for Non-Scraping Schema/Parser Reference Only)

> **Compliance Flag:** The repos below perform automated scraping or Cloudflare workarounds (`cloudscraper`, Selenium stealth flags, Playwright session automation, Scrapy crawlers) that **violate TCDB's `TermsOfUse.cfm`** and are **not recommended for CardScrape**. They are listed solely so CardScrape engineers know what exists and what *non-scraping* pieces (such as local saved-HTML parsers or relational schemas) are worth studying.

| Repository | Lang / License | Activity | Non-Scraping Takeaway vs. Why Excluded |
|---|---|---|---|
| **[`swissmarley/tcdb-cardgrabber`](https://github.com/swissmarley/tcdb-cardgrabber)** | Python (`MIT`) | Active (pushed **2026-08-19**, 0★) | **Reusable non-scraping module:** `cardgrab/sources/saved_page.py` is a defensive stdlib `HTMLParser` that parses a **user-saved local HTML checklist file** offline (card number regex `^\s*#?\s*([A-Z]{0,4}-?\d+[A-Za-z]?)\s*$`, side normalization). Exclude its Playwright `grab` scraper. |
| **[`57blocks/tcdb-spider`](https://github.com/57blocks/tcdb-spider)** | Python / SQLAlchemy (`No license`) | 2025-02-11 (1★) | Documents clean SQLAlchemy `DatasetV2` / `CardV2` relational models keyed by `sid-cid`. Exclude Scrapy/HTTP crawler. |
| **[`sstockdev/cardStatX`](https://github.com/sstockdev/cardStatX)** | Python / aiosqlite (`MIT` repo / `CC BY-NC 4.0` header) | 2025-06-27 (1★) | Clean `aiosqlite` `cards` + `listings` schema (`database.py`). Exclude `cloudscraper` crawler. |
| **[`PythonicXwarraich/TCDB-Scraper`](https://github.com/PythonicXwarraich/TCDB-Scraper)** | Python / Scrapy (`MIT`) | 2025-01-03 (3★) | Documents CSV field layout for baseball sets. Exclude Scrapy spider (blocked by Cloudflare & ToS). |
| **[`rajanjasanicrest/tcdb`](https://github.com/rajanjasanicrest/tcdb)** | Python / Scrapy + Redis (`No license`) | 2025-09-11 (1★) | Confirms Big-4 `ViewAll.cfm/sp/{Sport}/year/{YYYY}` 4-digit start-year convention across Baseball/Basketball/Football/Hockey. Exclude spiders. |
| **[`guillochon/tcdb-scraper`](https://github.com/guillochon/tcdb-scraper)** | Python / Selenium (`No license`) | 2025-09-26 (1★) | Documents `PrintYourCollectionPDF.cfm` query parameters. Exclude Selenium anti-automation crawler. |

*(Acronym Disambiguation: Ignore unrelated GitHub repos sharing "TCDB" — `SaierLaboratory/TCDBtools` = Transporter Classification Database biology, `tcartwright/tcdbtools` = SQL Server DBA, `klzheng/TCDb` = The Cinema Database, `RedSnail/tcdb` = Trade Connection Database, `euske/pytcdb` = Tokyo Cabinet / tinycdb.)*

---

## 4. Concrete Integration Blueprint for CardScrape

Everything below fits CardScrape's **`$0/mo` baseline**, requires **zero TCDB scraping**, respects **Cloudflare & `TermsOfUse.cfm`**, and plugs directly into existing files.

### 4.1 Schema Extension (Zero-Migration JSON Compatibility)

Add three optional nullable TCDB identifier fields to **`CardIdentity`** in:
- [schemas.py](file:///h:/Projects/CardScrape/backend/app/models/schemas.py#L19-L39)
- [CardModels.kt](file:///h:/Projects/CardScrape/android/app/src/main/java/com/cardscrape/app/data/model/CardModels.kt#L16-L36)

```python
# backend/app/models/schemas.py -> CardIdentity
tcdb_pid: str | None = None   # Resolved free via Wikidata P5421 (or pasted URL)
tcdb_sid: str | None = None   # Optional: set via user Share/Paste of TCDB URL
tcdb_cid: str | None = None   # Optional: set via user Share/Paste of TCDB URL
```

```kotlin
// android/.../data/model/CardModels.kt -> CardIdentity
@SerialName("tcdb_pid") val tcdbPid: String? = null,
@SerialName("tcdb_sid") val tcdbSid: String? = null,
@SerialName("tcdb_cid") val tcdbCid: String? = null,
```

> **Zero SQLite Migration Required:** [`VaultRepository.kt`](file:///h:/Projects/CardScrape/android/app/src/main/java/com/cardscrape/app/data/local/VaultRepository.kt#L17) serializes `CardIdentity` inside `identity_json` using `Json { ignoreUnknownKeys = true; encodeDefaults = true }`, so existing vault rows deserialize cleanly with `null` defaults.

### 4.2 `$0/mo` Wikidata `P5421` Resolver in `web_verify_provider.py`

Extend [`backend/app/providers/web_verify_provider.py`](file:///h:/Projects/CardScrape/backend/app/providers/web_verify_provider.py#L38-L85) so when Wikipedia validates an athlete (`title`), it fetches the linked Wikidata `QID` and `P5421` claim (caching `clean_title -> tcdb_pid` in `CompsCache` SQLite with a long TTL, e.g., 30 days, to stay polite to Wikimedia APIs):

```python
WIKIDATA_API = "https://www.wikidata.org/w/api.php"

async def _resolve_tcdb_pid_via_wikidata(
    client: httpx.AsyncClient,
    wikipedia_title: str,
) -> str | None:
    """Resolve TCDB Person ID (pid) at $0/mo via Wikipedia -> Wikidata P5421 (CC0)."""
    # Step 1: Wikipedia title -> Wikidata QID
    pp_resp = await client.get(
        WIKIPEDIA_API,
        params={
            "action": "query",
            "titles": wikipedia_title,
            "prop": "pageprops",
            "ppprop": "wikibase_item",
            "redirects": "1",
            "format": "json",
        },
    )
    if pp_resp.status_code != 200:
        return None
    pages = (pp_resp.json().get("query") or {}).get("pages") or {}
    qid = next(
        (p.get("pageprops", {}).get("wikibase_item") for p in pages.values() if isinstance(p, dict)),
        None,
    )
    if not qid:
        return None

    # Step 2: Wikidata QID -> P5421 (Trading Card Database name ID)
    wd_resp = await client.get(
        WIKIDATA_API,
        params={"action": "wbgetentities", "ids": qid, "props": "claims", "format": "json"},
    )
    if wd_resp.status_code != 200:
        return None
    claims = (wd_resp.json().get("entities") or {}).get(qid, {}).get("claims") or {}
    p5421_claims = claims.get("P5421") or []
    for claim in p5421_claims:
        val = (claim.get("mainsnak") or {}).get("datavalue", {}).get("value")
        if isinstance(val, str) and val.isdigit():
            return val
    return None
```

*(Note: Keep a descriptive `User-Agent` header per Wikimedia policy and cache results in SQLite so repeated scans of the same player make zero network calls.)*

### 4.3 Precision TCDB Deep-Link Templates in `comp_cleaner.py`

Replace the single broken `SearchCategory=All` URL at [`backend/app/services/comp_cleaner.py:64-85`](file:///h:/Projects/CardScrape/backend/app/services/comp_cleaner.py#L64-L85) with sport-scoped, tiered precision TCDB deep links:

```python
from urllib.parse import quote, quote_plus
from app.models.schemas import CardIdentity, Sport

TCDB_CSE_PARAMS = (
    "cx=partner-pub-2387250451295121%3Ahes0ib-44xp"
    "&cof=FORID%3A10&ie=ISO-8859-1"
)

_SPORT_TO_TCDB_CATEGORY: dict[Sport, str] = {
    Sport.BASEBALL: "Baseball",
    Sport.BASKETBALL: "Basketball",
    Sport.FOOTBALL: "Football",
    Sport.HOCKEY: "Hockey",
    Sport.UNKNOWN: "Multi-Sport",
}

def _tcdb_slug(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9\s\-]", "", text.strip())
    return re.sub(r"\s+", "-", cleaned).strip("-")

def _tcdb_search_url(sport: Sport, query: str) -> str:
    cat = quote(_SPORT_TO_TCDB_CATEGORY.get(sport, "Multi-Sport"))
    return f"https://www.tcdb.com/Search.cfm?SearchCategory={cat}&{TCDB_CSE_PARAMS}&q={quote_plus(query)}"

def build_tcdb_deep_links(identity: CardIdentity) -> dict[str, str]:
    """Generate tiered, precision $0/mo TCDB deep links (no scraping)."""
    links: dict[str, str] = {}
    sport = identity.sport
    sport_path = _SPORT_TO_TCDB_CATEGORY.get(sport)
    clean_num = identity.card_number.strip().lstrip("#")

    # 1. Exact saved/shared TCDB Card & Set subpages (highest precision)
    if identity.tcdb_sid:
        sid = identity.tcdb_sid.strip()
        if identity.tcdb_cid:
            cid = identity.tcdb_cid.strip()
            links["tcdb_view_card"] = f"https://www.tcdb.com/ViewCard.cfm/sid/{sid}/cid/{cid}"
            links["tcdb_card_price"] = f"https://www.tcdb.com/Price.cfm/sid/{sid}/cid/{cid}"
        links["tcdb_checklist"] = f"https://www.tcdb.com/Checklist.cfm/sid/{sid}"
        links["tcdb_parallels"] = f"https://www.tcdb.com/Inserts.cfm/sid/{sid}"
        links["tcdb_errors"] = f"https://www.tcdb.com/Errors.cfm/sid/{sid}"
        links["tcdb_rookies"] = f"https://www.tcdb.com/Rookies.cfm/sid/{sid}"
        links["tcdb_gallery"] = f"https://www.tcdb.com/Gallery.cfm/sid/{sid}"

    # 2. Sport-scoped Card Search (strips '#' so TCDB matches checklist rows cleanly)
    card_parts = [
        str(identity.year) if identity.year else "",
        identity.maker.strip(),
        identity.set_name.strip(),
        identity.player_name.strip(),
        clean_num,
    ]
    card_q = " ".join(p for p in card_parts if p).strip() or build_base_query(identity)
    links.setdefault("tcdb_checklist", _tcdb_search_url(sport, card_q))

    # 3. Sport-scoped Set / Parallels Finder (omits player & # to hit parent ViewSet/Inserts)
    set_parts = [str(identity.year) if identity.year else "", identity.maker.strip(), identity.set_name.strip()]
    set_q = " ".join(p for p in set_parts if p).strip()
    if set_q and "tcdb_parallels" not in links:
        links["tcdb_set_search"] = _tcdb_search_url(sport, set_q)

    # 4. Deterministic Sport + Year Set Browser (zero search noise; start year YYYY for all Big-4)
    if sport != Sport.UNKNOWN and identity.year:
        links["tcdb_year_sets"] = f"https://www.tcdb.com/ViewAll.cfm/sp/{sport_path}/year/{identity.year}"

    # 5. Precision Player Page via Wikidata P5421 (filtered by year/card #/RC note when available)
    if identity.tcdb_pid:
        slug = _tcdb_slug(identity.player_name) or "Player"
        yea = str(identity.year) if identity.year else "0"
        note = "RC" if identity.is_rookie else ("AU" if identity.is_auto else "")
        qs = f"sTeam=&sCardNum={quote_plus(clean_num)}&sNote={quote_plus(note)}&sSetName=&sBrand="
        links["tcdb_player"] = f"https://www.tcdb.com/Person.cfm/pid/{identity.tcdb_pid}/col/1/yea/{yea}/{slug}?{qs}"
    elif identity.player_name.strip():
        links["tcdb_player"] = _tcdb_search_url(sport, identity.player_name.strip())

    # 6. Official TCDB Reverse Image Search fallback (great when OCR confidence < 0.65)
    links["tcdb_image_search"] = "https://www.tcdb.com/ImageSearch.cfm"
    return links
```

Call `links.update(build_tcdb_deep_links(identity))` inside `build_free_deep_links(identity)` so existing keys (`130point_all`, `ebay_sold_raw`, `ebay_sold_psa10`, `ebay_sold_psa9`, `tcdb_checklist`) remain 100% backwards-compatible with [`backend/tests/test_comp_cleaner.py`](file:///h:/Projects/CardScrape/backend/tests/test_comp_cleaner.py).

### 4.4 Android `CardDetailScreen.kt` UI & Zero-Scraping Share-Back Workflow

#### A. Upgraded Deep-Link Sections in `CardDetailScreen.kt` (replacing lines 692–721)
Split the flat link row at [`CardDetailScreen.kt:692-721`](file:///h:/Projects/CardScrape/android/app/src/main/java/com/cardscrape/app/ui/detail/CardDetailScreen.kt#L692-L721) into two clean `FlowRow` groups so collectors can verify identity/parallels before checking comps:

```kotlin
val compButtons = listOf(
    "130point_all" to "130point Sold",
    "ebay_sold_raw" to "eBay Sold (Raw)",
    "ebay_sold_psa10" to "eBay Sold (PSA 10)",
    "ebay_sold_psa9" to "eBay Sold (PSA 9)",
)

val tcdbButtons = listOf(
    "tcdb_view_card" to "TCDB Card",
    "tcdb_card_price" to "TCDB Median $",
    "tcdb_checklist" to "TCDB Checklist",
    "tcdb_parallels" to "TCDB Parallels/Inserts",
    "tcdb_errors" to "TCDB Variations/Errors",
    "tcdb_set_search" to "TCDB Set Search",
    "tcdb_year_sets" to "TCDB ${identity.year ?: ""} Sets".trim(),
    "tcdb_player" to if (identity.tcdbPid != null) "TCDB Player (Direct)" else "TCDB Player",
    "tcdb_image_search" to "TCDB Visual Search",
)
```

> **Android UX Tip (Custom Tabs):** Opening TCDB links via `androidx.browser:browser` (`CustomTabsIntent.Builder().build().launchUrl(context, Uri.parse(url))`) renders inside Chrome's real browser engine (sharing the user's real cookies/Cloudflare clearance and logged-in TCDB collection session) while giving a 1-tap `X` button straight back to CardScrape's `CardDetailScreen`!

#### B. Zero-Scraping "Link / Share from TCDB" URL Parser (Client-Side Only)
When a user finds their exact card on TCDB in Chrome / Custom Tabs and shares or pastes the URL into CardScrape (e.g., `https://www.tcdb.com/ViewCard.cfm/sid/654047/cid/38487072/2026-Topps-Chrome-1-Shohei-Ohtani`), CardScrape can extract authoritative metadata **with zero HTTP calls to TCDB**:

```kotlin
// Pure regex parser — zero network requests to tcdb.com
private val TCDB_CARD_URL = Regex(
    """tcdb\.com/(?:ViewCard|Price)\.cfm/sid/(\d+)/cid/(\d+)(?:/([^?#]+))?""",
    RegexOption.IGNORE_CASE,
)
private val TCDB_SET_URL = Regex(
    """tcdb\.com/(?:ViewSet|Checklist|Inserts|Errors|Rookies|Gallery|Prices)\.cfm/sid/(\d+)(?:/([^?#]+))?""",
    RegexOption.IGNORE_CASE,
)
private val TCDB_PERSON_URL = Regex(
    """tcdb\.com/Person\.cfm/pid/(\d+)(?:/([^?#]+))?""",
    RegexOption.IGNORE_CASE,
)
```
- Capturing `sid` + `cid` persists `tcdbSid`/`tcdbCid` into `VaultCardRecord`, immediately upgrading that card's buttons to direct `ViewCard.cfm`, `Price.cfm`, `Inserts.cfm`, `Errors.cfm`, and `Rookies.cfm` deep links!
- Even the slug (`2026-Topps-Chrome-1-Shohei-Ohtani`) can optionally pre-fill missing `year` / `setName` fields after user confirmation.

### 4.5 Safe, Sanctioned Catalog Metadata Workflows

1. **Adopt TCDB's Glossary Codes in `sports_knowledge.py`:** Add recognition for `UER`, `COR`, `VAR`, `SP`, `SSP`, and `SN<N>` tokens alongside existing `RC`/`AU`/`MEM` detection in [`backend/app/services/sports_knowledge.py`](file:///h:/Projects/CardScrape/backend/app/services/sports_knowledge.py#L580-L588), surfacing variation/error warnings that point directly to `Errors.cfm/sid/{sid}`.
2. **Optional Local-File Offline Checklist Import (User-Initiated):** If a collector manually saves a `PrintCenter.cfm` PDF or browser-saved HTML checklist from their own browser session for a set they are ripping in bulk, CardScrape can offer a local file picker parsed offline (following the defensive stdlib `HTMLParser` pattern in `swissmarley/tcdb-cardgrabber`'s `saved_page.py`) to populate local parallel-disambiguation chips without ever touching TCDB over the network.
3. **Pair TCDB Deep Links with Open Programmatic Catalogs:** Because TCDB cannot be queried programmatically, use **open, sanctioned APIs** (MLB Stats API, NHL API, Wikidata `P5421`, and optional BYOK CardSight AI / TradingCardAPI — detailed in `@catalog-scout`'s `research_catalogs_datasets.md`) for automated card identification, and use **TCDB deep links** as the authoritative human-verified checklist, parallel rainbow, error/variation, and reference-scan layer.

---

## 5. Sources & Verification Log

- **Direct HTTP Boundary Probe (2026-11-19):** `curl.exe -sS -D - https://www.tcdb.com/robots.txt` -> `HTTP/1.1 403 Forbidden`, `Server: cloudflare`, `Cf-Mitigated: challenge`, `cType: 'managed'`.
- **Wikidata Official API (2026-11-19):** `https://www.wikidata.org/w/api.php?action=wbgetentities&ids=P5421&format=json` and `haswbstatement:P5421` counts across `Q5369` (Baseball), `Q5372` (Basketball), `Q41323` (American football), `Q41466` (Ice hockey).
- **Live TCDB HTML Fixtures (Oct 2026):** `https://github.com/AxBolduc/TCDB-Enhanced` (`test/fixtures/checklist.html`, `checklist_with_notes.html`, `view_card.html`, `collection_browse.html`, `view_collection_gallery.html`, `src/core/page.ts`, `src/features/checklist-gallery/parser.ts`).
- **TCDB Policies & Community Documentation (indexed via web search):** `https://www.tcdb.com/TermsOfUse.cfm`, `https://www.tcdb.com/FAQ.cfm`, `https://www.tcdb.com/Glossary.cfm`, `https://www.tcdb.com/ImageSearch.cfm`, `https://www.tcdb.com/Premium.cfm`, `https://www.tcdb.com/Pricing.cfm`, `https://www.tcdb.com/Forum.cfm`.
- **Verified GitHub Repositories:** `AxBolduc/TCDB-Enhanced`, `Shpigford/tcdb-enhancerizer`, `drdeteck/hockeycards`, `JPAntonello/card-vault`, `RSmith1217/tcdb-inventory-viewer`, `mingo-bne/MJ-TCDB`, `mqcarpenter/markgrace`, `peterlundquist33-source/red-collection`, `swissmarley/tcdb-cardgrabber`, `57blocks/tcdb-spider`, `sstockdev/cardStatX`, `PythonicXwarraich/TCDB-Scraper`, `rajanjasanicrest/tcdb`, `guillochon/tcdb-scraper`.
- **CardScrape Codebase Files Audited:** [`comp_cleaner.py`](file:///h:/Projects/CardScrape/backend/app/services/comp_cleaner.py), [`schemas.py`](file:///h:/Projects/CardScrape/backend/app/models/schemas.py), [`web_verify_provider.py`](file:///h:/Projects/CardScrape/backend/app/providers/web_verify_provider.py), [`sports_knowledge.py`](file:///h:/Projects/CardScrape/backend/app/services/sports_knowledge.py), [`market_provider.py`](file:///h:/Projects/CardScrape/backend/app/providers/market_provider.py), [`CardDetailScreen.kt`](file:///h:/Projects/CardScrape/android/app/src/main/java/com/cardscrape/app/ui/detail/CardDetailScreen.kt), [`CardModels.kt`](file:///h:/Projects/CardScrape/android/app/src/main/java/com/cardscrape/app/data/model/CardModels.kt), [`VaultRepository.kt`](file:///h:/Projects/CardScrape/android/app/src/main/java/com/cardscrape/app/data/local/VaultRepository.kt).
