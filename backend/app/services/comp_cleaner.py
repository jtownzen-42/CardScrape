"""Search query builders, comp hygiene filters, IQR trimming, and free deep links."""

from __future__ import annotations

import re
import statistics
from urllib.parse import quote_plus

from app.models.schemas import CardIdentity, MarketListing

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


def build_raw_query(identity: CardIdentity) -> str:
    """Query string tuned for ungraded/raw listings."""
    base = build_base_query(identity)
    return f"{base} -PSA -BGS -SGC -CGC -lot -reprint -break -digital"


def build_graded_query(identity: CardIdentity, grade_label: str = "PSA 10") -> str:
    """Query string tuned for graded slab listings."""
    base = build_base_query(identity)
    return f"{base} {grade_label} -lot -reprint -break -digital"


def build_free_deep_links(identity: CardIdentity) -> dict[str, str]:
    """Generate always-free $0/mo comp lookup URLs for 130point and eBay Sold."""
    base = build_base_query(identity)
    encoded_base = quote_plus(base)
    encoded_raw = quote_plus(build_raw_query(identity))
    encoded_psa10 = quote_plus(build_graded_query(identity, "PSA 10"))
    encoded_psa9 = quote_plus(build_graded_query(identity, "PSA 9"))

    return {
        "130point_all": f"https://130point.com/sales/?search={encoded_base}",
        "ebay_sold_raw": (
            f"https://www.ebay.com/sch/i.html?_nkw={encoded_raw}&LH_Sold=1&LH_Complete=1&_sop=13"
        ),
        "ebay_sold_psa10": (
            f"https://www.ebay.com/sch/i.html?_nkw={encoded_psa10}&LH_Sold=1&LH_Complete=1&_sop=13"
        ),
        "ebay_sold_psa9": (
            f"https://www.ebay.com/sch/i.html?_nkw={encoded_psa9}&LH_Sold=1&LH_Complete=1&_sop=13"
        ),
        "tcdb_checklist": f"https://www.tcdb.com/Search.cfm?SearchCategory=All&cx=partner-pub-2387250451295121%3Ahes0ib-44xp&cof=FORID%3A10&ie=ISO-8859-1&q={encoded_base}",
    }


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
    if re.search(r"\bsgc\s*10\b", lowered):
        return "SGC_10"
    if re.search(r"\bbgs\s*9\.?5\b", lowered):
        return "BGS_9_5"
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
