"""Search query builders, comp hygiene filters, IQR trimming, and sanctioned $0 deep links."""

from __future__ import annotations

import re
import statistics
from urllib.parse import quote, quote_plus

from app.models.schemas import CardIdentity, MarketListing, Sport

EXCLUDED_TITLE_KEYWORDS = (
    "lot of",
    "card lot",
    "mystery",
    "reprint",
    "digital",
    "bunt",
    "break",
    "pick your",
    "you pick",
    "complete your set",
    "custom card",
    "aceo",
    "proxy",
    "empty box",
    "box only",
    "pack only",
)

GRADER_TOKENS = ("psa", "bgs", "sgc", "cgc", "csg", "hga", "tag")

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


def build_base_query(identity: CardIdentity) -> str:
    """Build a concise canonical search query for Big 4 sports cards."""
    parts: list[str] = []
    if identity.year:
        parts.append(str(identity.year))
    if identity.maker:
        parts.append(identity.maker.strip())
    if identity.set_name:
        parts.append(identity.set_name.strip())
    if identity.player_name:
        parts.append(identity.player_name.strip())
    if identity.card_number:
        num = identity.card_number.strip().lstrip("#")
        parts.append(f"#{num}")
    if identity.parallel and identity.parallel.lower() not in ("base", "unknown"):
        parts.append(identity.parallel.strip())
    return " ".join(p for p in parts if p).strip() or "sports card"


def build_clipboard_query(identity: CardIdentity) -> str:
    """Clean space-separated query with no '#' or '-PSA' boolean flags (for 130point & GemRate)."""
    parts: list[str] = []
    if identity.year:
        parts.append(str(identity.year))
    if identity.maker:
        parts.append(identity.maker.strip())
    if identity.set_name:
        parts.append(identity.set_name.strip())
    if identity.player_name:
        parts.append(identity.player_name.strip())
    if identity.card_number:
        num = identity.card_number.strip().lstrip("#")
        if num:
            parts.append(num)
    if identity.parallel and identity.parallel.lower() not in ("base", "unknown"):
        parts.append(identity.parallel.strip())
    return " ".join(p for p in parts if p).strip() or "sports card"


def build_raw_query(identity: CardIdentity) -> str:
    """Query string tuned for ungraded/raw listings."""
    base = build_base_query(identity)
    return f"{base} -PSA -BGS -SGC -CGC -lot -reprint -break -digital"


def build_graded_query(identity: CardIdentity, grade_label: str = "PSA 10") -> str:
    """Query string tuned for graded slab listings."""
    base = build_base_query(identity)
    return f"{base} {grade_label} -lot -reprint -break -digital"


def _tcdb_slug(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9\s\-]", "", text.strip())
    return re.sub(r"\s+", "-", cleaned).strip("-")


def _tcdb_search_url(sport: Sport, query: str) -> str:
    category = quote(_SPORT_TO_TCDB_CATEGORY.get(sport, "Multi-Sport"))
    return f"https://www.tcdb.com/Search.cfm?SearchCategory={category}&{TCDB_CSE_PARAMS}&q={quote_plus(query)}"


def build_tcdb_deep_links(identity: CardIdentity) -> dict[str, str]:
    """Generate tiered, precision $0/mo TCDB deep links (zero backend scraping).

    Uses valid Big-4 SearchCategory values (Baseball/Basketball/Football/Hockey/Multi-Sport)
    instead of the invalid 'All' category, plus direct Wikidata P5421 player links and
    exact sid/cid set/card links when linked.
    """
    links: dict[str, str] = {}
    sport = identity.sport
    sport_path = _SPORT_TO_TCDB_CATEGORY.get(sport, "Multi-Sport")
    clean_num = identity.card_number.strip().lstrip("#")

    # 1. Exact saved/shared TCDB Card & Set subpages (highest precision)
    if identity.tcdb_sid is not None:
        sid = str(identity.tcdb_sid).strip()
        if sid:
            if identity.tcdb_cid is not None:
                cid = str(identity.tcdb_cid).strip()
                if cid:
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
    card_q = " ".join(p for p in card_parts if p).strip() or build_clipboard_query(identity)
    links.setdefault("tcdb_checklist", _tcdb_search_url(sport, card_q))

    # 3. Sport-scoped Set / Parallels Finder (omits player & # to locate parent ViewSet/Inserts)
    set_parts = [str(identity.year) if identity.year else "", identity.maker.strip(), identity.set_name.strip()]
    set_q = " ".join(p for p in set_parts if p).strip()
    if set_q and "tcdb_parallels" not in links:
        links["tcdb_set_search"] = _tcdb_search_url(sport, set_q)

    # 4. Deterministic Sport + Year Set Index (always uses 4-digit starting year YYYY)
    if sport != Sport.UNKNOWN and identity.year:
        links["tcdb_year_sets"] = f"https://www.tcdb.com/ViewAll.cfm/sp/{sport_path}/year/{identity.year}"

    # 5. Direct Filtered Player Checklist via Wikidata P5421 (zero requests to TCDB)
    if identity.tcdb_pid is not None:
        slug = _tcdb_slug(identity.player_name) or "Player"
        yea = str(identity.year) if identity.year else "0"
        note = "RC" if identity.is_rookie else ("AU" if identity.is_auto else "")
        qs = f"sTeam=&sCardNum={quote_plus(clean_num)}&sNote={quote_plus(note)}&sSetName=&sBrand="
        links["tcdb_player"] = f"https://www.tcdb.com/Person.cfm/pid/{identity.tcdb_pid}/col/1/yea/{yea}/{slug}?{qs}"
    elif identity.player_name.strip():
        links["tcdb_player"] = _tcdb_search_url(sport, identity.player_name.strip())

    # 6. Official TCDB Reverse Image Search fallback
    links["tcdb_image_search"] = "https://www.tcdb.com/ImageSearch.cfm"
    return links


def build_cert_deep_links(grader: str | None, cert: str | None) -> dict[str, str]:
    """Build sanctioned $0 cert verification & population report links for PSA/SGC/BGS/CGC/TAG."""
    clean_cert = (cert or "").strip()
    if not clean_cert:
        return {}

    norm_grader = (grader or "").strip().upper()
    if not norm_grader:
        if re.fullmatch(r"[A-Z]\d{7}", clean_cert):
            norm_grader = "TAG"
        elif re.fullmatch(r"\d{10}", clean_cert):
            norm_grader = "BGS"
        elif re.fullmatch(r"\d{7,9}", clean_cert):
            norm_grader = "PSA"

    if norm_grader == "PSA":
        return {
            "cert_verify": f"https://www.psacard.com/cert/{quote(clean_cert)}",
            "pop_report": "https://www.psacard.com/pop",
        }
    if norm_grader == "SGC":
        return {
            "cert_verify": "https://gosgc.com/cert-code-lookup",
            "pop_report": "https://gosgc.com/pop-report",
        }
    if norm_grader in ("BGS", "BVG", "BCCG"):
        return {
            "cert_verify": (
                f"https://www.beckett.com/grading/card-lookup"
                f"?item_type={quote_plus(norm_grader)}&item_id={quote_plus(clean_cert)}"
            ),
            "pop_report": "https://www.beckett.com/grading/pop-report",
        }
    if norm_grader in ("CGC", "CSG"):
        return {
            "cert_verify": f"https://www.cgccards.com/certlookup/{quote(clean_cert)}/",
            "pop_report": "https://www.cgccards.com/population-report/",
        }
    if norm_grader == "TAG":
        return {
            "cert_verify": f"https://my.taggrading.com/card/{quote(clean_cert)}",
            "pop_report": "https://my.taggrading.com/",
        }
    return {}


def build_free_deep_links(identity: CardIdentity) -> dict[str, str]:
    """Generate always-free $0/mo market comp, pop report, cert, and TCDB lookup URLs."""
    clipboard_query = build_clipboard_query(identity)
    encoded_clean = quote_plus(clipboard_query)
    encoded_raw = quote_plus(build_raw_query(identity))
    encoded_psa10 = quote_plus(build_graded_query(identity, "PSA 10"))
    encoded_psa9 = quote_plus(build_graded_query(identity, "PSA 9"))

    links: dict[str, str] = {
        "clipboard_query": clipboard_query,
        "130point_sales": "https://130point.com/sales/",
        "130point_all": "https://130point.com/sales/",
        "130point_cards": f"https://www.130point.com/cards/?q={encoded_clean}",
        "ebay_sold_raw": (
            f"https://www.ebay.com/sch/261328/i.html?_nkw={encoded_raw}&_sacat=261328&LH_Sold=1&LH_Complete=1&_sop=13"
        ),
        "ebay_sold_psa10": (
            f"https://www.ebay.com/sch/261328/i.html?_nkw={encoded_psa10}&_sacat=261328&LH_Sold=1&LH_Complete=1&_sop=13&Grade=10"
        ),
        "ebay_sold_psa9": (
            f"https://www.ebay.com/sch/261328/i.html?_nkw={encoded_psa9}&_sacat=261328&LH_Sold=1&LH_Complete=1&_sop=13&Grade=9"
        ),
        "gemrate_pop": "https://www.gemrate.com/universal-search",
        "comc": f"https://www.comc.com/Cards/={encoded_clean}",
        "fanatics_collect": f"https://www.fanaticscollect.com/marketplace?q={encoded_clean}",
        "goldin": f"https://goldin.co/buy?search={encoded_clean}",
        "heritage": f"https://sports.ha.com/c/search-results.zx?Ntt={encoded_clean}",
        "sportscardspro_web": f"https://www.sportscardspro.com/search-products?q={encoded_clean}&type=prices",
    }

    links.update(build_tcdb_deep_links(identity))

    if identity.slab_cert:
        links.update(build_cert_deep_links(identity.slab_grader, identity.slab_cert))

    return links


def is_clean_listing_title(title: str, expect_raw: bool | None = None) -> bool:
    """Reject noisy hobby listings (lots, breaks, reprints, digital, custom)."""
    lowered = f" {title.lower()} "
    if any(bad in lowered for bad in EXCLUDED_TITLE_KEYWORDS):
        return False

    # Reject multi-card lot markers like "x5" or "(5 cards)"
    if re.search(r"\b\d+\s*cards?\b", lowered) or re.search(r"\blot\b", lowered):
        return False

    has_grader = any(re.search(rf"\b{g}\b", lowered) for g in GRADER_TOKENS)
    if expect_raw is True and has_grader:
        return False
    if expect_raw is False and not has_grader:
        return False
    return True


def infer_condition_bucket(title: str) -> str:
    """Classify a listing title into Raw or a graded bucket."""
    lowered = title.lower()
    if re.search(r"\bpsa\s*10\b", lowered):
        return "PSA_10"
    if re.search(r"\bpsa\s*9\b", lowered):
        return "PSA_9"
    if re.search(r"\bpsa\s*8\b", lowered):
        return "PSA_8"
    if re.search(r"\bpsa\s*7\b", lowered):
        return "PSA_7"
    if re.search(r"\bsgc\s*10\b", lowered):
        return "SGC_10"
    if re.search(r"\bbgs\s*10\b.*black\s*label", lowered) or re.search(r"black\s*label.*\bbgs\s*10\b", lowered):
        return "BGS_10_BL"
    if re.search(r"\bbgs\s*10\b", lowered):
        return "BGS_10"
    if re.search(r"\bbgs\s*9\.?5\b", lowered):
        return "BGS_9_5"
    if re.search(r"\bcgc\s*10\b.*pristine", lowered) or re.search(r"pristine.*\bcgc\s*10\b", lowered):
        return "CGC_10_P"
    if re.search(r"\bcgc\s*10\b", lowered):
        return "CGC_10"
    if re.search(r"\btag\s*10\b", lowered):
        return "TAG_10"
    if any(re.search(rf"\b{g}\s*\d", lowered) for g in GRADER_TOKENS):
        return "OTHER_GRADED"
    return "RAW"


def trimmed_median(prices: list[float]) -> float | None:
    """Compute IQR-filtered median to ignore shill bids or mislabeled outliers."""
    valid = sorted(p for p in prices if p > 0)
    if not valid:
        return None
    if len(valid) < 4:
        return round(statistics.median(valid), 2)

    q1 = statistics.quantiles(valid, n=4)[0]
    q3 = statistics.quantiles(valid, n=4)[2]
    iqr = q3 - q1
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    filtered = [p for p in valid if lower <= p <= upper]
    if not filtered:
        filtered = valid
    return round(statistics.median(filtered), 2)


def filter_and_dedupe_listings(listings: list[MarketListing]) -> list[MarketListing]:
    """Strip junk listings and deduplicate identical source+title+total rows."""
    seen: set[tuple[str, str, float]] = set()
    cleaned: list[MarketListing] = []
    for item in listings:
        expect_raw = item.condition_bucket == "RAW"
        if not is_clean_listing_title(item.title, expect_raw=expect_raw):
            continue
        key = (item.source, item.title.strip().lower(), round(item.total_usd, 2))
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(item)
    return cleaned
