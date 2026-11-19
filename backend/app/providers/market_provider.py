"""Pluggable market data adapters (eBay Browse, SportsCardsPro + sanctioned $0 deep links)."""

from __future__ import annotations

import base64
import re
import time
from typing import Any

import httpx
from rapidfuzz import fuzz

from app.config import Settings
from app.models.schemas import (
    CardIdentity,
    MarketCompsRequest,
    MarketCompsResponse,
    MarketListing,
    MarketSummaryStats,
    Sport,
)
from app.services.cache import CompsCache
from app.services.comp_cleaner import (
    build_base_query,
    build_free_deep_links,
    build_graded_query,
    build_raw_query,
    filter_and_dedupe_listings,
    infer_condition_bucket,
    trimmed_median,
)

EBAY_SPORTS_CARDS_CATEGORY = "261328"
EBAY_MARKETPLACE_US = "EBAY_US"
EBAY_OAUTH_DEFAULT_TTL_SECONDS = 7080  # ~2h token minus 120s safety margin

_SPORT_TO_EBAY_ASPECT: dict[Sport, str] = {
    Sport.BASEBALL: "Baseball",
    Sport.BASKETBALL: "Basketball",
    Sport.FOOTBALL: "Football",
    Sport.HOCKEY: "Ice Hockey",
}

_PARALLEL_HINT_TOKENS = (
    "refractor",
    "prizm",
    "silver",
    "gold",
    "green",
    "blue",
    "red",
    "orange",
    "purple",
    "pink",
    "black",
    "yellow",
    "aqua",
    "sepia",
    "mojo",
    "wave",
    "shimmer",
    "cracked ice",
    "x-fractor",
    "xfractor",
    "holo",
    "chrome",
    "auto",
    "autograph",
    "relic",
    "patch",
    "sapphire",
    "superfractor",
)

# In-memory eBay OAuth2 token cache: (client_id, client_secret) -> (access_token, expires_at_monotonic)
_EBAY_TOKEN_CACHE: dict[tuple[str, str], tuple[str, float]] = {}

SPORTSCARDSPRO_PENNY_MAPPING: dict[str, str] = {
    "RAW": "loose-price",
    "PSA_7": "cib-price",
    "PSA_8": "new-price",
    "PSA_9": "graded-price",
    "BGS_9_5": "box-only-price",
    "PSA_10": "manual-only-price",
    "BGS_10": "bgs-10-price",
    "CGC_10": "condition-17-price",
    "SGC_10": "condition-18-price",
    "CGC_10_P": "condition-19-price",
    "BGS_10_BL": "condition-20-price",
    "TAG_10": "condition-21-price",
}

ALL_GRADED_BUCKETS: tuple[str, ...] = (
    "PSA_10",
    "PSA_9",
    "PSA_8",
    "PSA_7",
    "SGC_10",
    "BGS_9_5",
    "BGS_10",
    "BGS_10_BL",
    "CGC_10",
    "CGC_10_P",
    "TAG_10",
)


def clear_ebay_token_cache() -> None:
    """Clear in-memory eBay OAuth2 token cache (useful for tests/credential rotation)."""
    _EBAY_TOKEN_CACHE.clear()


async def _fetch_ebay_oauth_token(client: httpx.AsyncClient, client_id: str, client_secret: str) -> str | None:
    cache_key = (client_id, client_secret)
    cached = _EBAY_TOKEN_CACHE.get(cache_key)
    now = time.monotonic()
    if cached and cached[1] > now:
        return cached[0]

    basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    resp = await client.post(
        "https://api.ebay.com/identity/v1/oauth2/token",
        headers={
            "Authorization": f"Basic {basic}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        data={
            "grant_type": "client_credentials",
            "scope": "https://api.ebay.com/oauth/api_scope",
        },
    )
    if resp.status_code != 200:
        return None
    payload = resp.json()
    token = payload.get("access_token")
    if not isinstance(token, str) or not token.strip():
        return None

    expires_in = payload.get("expires_in")
    if isinstance(expires_in, (int, float)) and expires_in > 180:
        ttl = min(int(expires_in) - 120, EBAY_OAUTH_DEFAULT_TTL_SECONDS)
    else:
        ttl = EBAY_OAUTH_DEFAULT_TTL_SECONDS
    _EBAY_TOKEN_CACHE[cache_key] = (token, now + max(60, ttl))
    return token


def build_ebay_browse_params(
    query: str,
    expected_bucket: str,
    identity: CardIdentity | None = None,
    limit: int = 25,
) -> dict[str, str]:
    """Construct precision eBay Browse API search parameters for Category 261328."""
    aspect_parts = [f"categoryId:{EBAY_SPORTS_CARDS_CATEGORY}"]
    if identity is not None:
        ebay_sport = _SPORT_TO_EBAY_ASPECT.get(identity.sport)
        if ebay_sport:
            aspect_parts.append(f"Sport:{{{ebay_sport}}}")

    if expected_bucket == "RAW":
        filter_str = "conditionIds:{4000},buyingOptions:{FIXED_PRICE}"
        aspect_parts.append("Graded:{No}")
    elif expected_bucket == "AUTO":
        filter_str = "conditionIds:{4000|2750},buyingOptions:{FIXED_PRICE}"
    else:
        filter_str = "conditionIds:{2750},buyingOptions:{FIXED_PRICE}"
        aspect_parts.append("Graded:{Yes}")
        if expected_bucket.startswith("PSA_"):
            aspect_parts.append(r"Professional Grader:{Professional Sports Authenticator \(PSA\)}")
            grade_num = expected_bucket.split("_", 1)[1]
            if grade_num.isdigit():
                aspect_parts.append(f"Grade:{{{grade_num}}}")
        elif expected_bucket == "SGC_10":
            aspect_parts.append(r"Professional Grader:{Sportscard Guaranty Corporation \(SGC\)}")
            aspect_parts.append("Grade:{10}")
        elif expected_bucket.startswith("BGS_"):
            aspect_parts.append(r"Professional Grader:{Beckett Grading Services \(BGS\)}")
            if expected_bucket == "BGS_9_5":
                aspect_parts.append("Grade:{9.5}")
            elif expected_bucket in ("BGS_10", "BGS_10_BL"):
                aspect_parts.append("Grade:{10}")
        elif expected_bucket.startswith("CGC_"):
            aspect_parts.append(r"Professional Grader:{Certified Guaranty Company \(CGC\)}")
            aspect_parts.append("Grade:{10}")

    return {
        "q": query,
        "category_ids": EBAY_SPORTS_CARDS_CATEGORY,
        "filter": filter_str,
        "aspect_filter": ",".join(aspect_parts),
        "sort": "price",
        "limit": str(limit),
    }


async def _fetch_ebay_active_listings(
    query: str,
    expected_bucket: str,
    settings: Settings,
    identity: CardIdentity | None = None,
) -> list[MarketListing]:
    if not (settings.ebay_client_id.strip() and settings.ebay_client_secret.strip()):
        return []

    params = build_ebay_browse_params(query, expected_bucket, identity=identity)
    async with httpx.AsyncClient(timeout=15.0) as client:
        token = await _fetch_ebay_oauth_token(
            client,
            settings.ebay_client_id.strip(),
            settings.ebay_client_secret.strip(),
        )
        if not token:
            return []

        resp = await client.get(
            "https://api.ebay.com/buy/browse/v1/item_summary/search",
            headers={
                "Authorization": f"Bearer {token}",
                "X-EBAY-C-MARKETPLACE-ID": EBAY_MARKETPLACE_US,
            },
            params=params,
        )
        if resp.status_code != 200:
            return []
        data = resp.json()

    results: list[MarketListing] = []
    for item in data.get("itemSummaries", []):
        title = str(item.get("title") or "").strip()
        price_val = float((item.get("price") or {}).get("value") or 0.0)
        shipping_options = item.get("shippingOptions") or []
        ship_val = 0.0
        if shipping_options:
            ship_cost = (shipping_options[0].get("shippingCost") or {}).get("value")
            if ship_cost is not None:
                ship_val = float(ship_cost)
        if price_val <= 0:
            continue
        bucket = expected_bucket if expected_bucket != "AUTO" else infer_condition_bucket(title)
        results.append(
            MarketListing(
                title=title,
                price_usd=price_val,
                shipping_usd=ship_val,
                total_usd=round(price_val + ship_val, 2),
                condition_bucket=bucket,  # type: ignore[arg-type]
                listing_type="ACTIVE",
                source="ebay_browse_api",
                url=item.get("itemWebUrl"),
            )
        )
    return results


def rank_sportscardspro_product(
    products: list[dict[str, Any]],
    identity: CardIdentity | None = None,
    query: str = "",
) -> dict[str, Any]:
    """Select the best matching SportsCardsPro product via token similarity instead of products[0]."""
    if len(products) <= 1:
        return products[0]

    target_parts: list[str] = []
    if identity is not None:
        if identity.year:
            target_parts.append(str(identity.year))
        if identity.maker:
            target_parts.append(identity.maker.strip())
        if identity.set_name:
            target_parts.append(identity.set_name.strip())
        if identity.player_name:
            target_parts.append(identity.player_name.strip())
        if identity.card_number:
            target_parts.append(identity.card_number.strip().lstrip("#"))
        if identity.parallel and identity.parallel.strip().lower() not in ("base", "unknown"):
            target_parts.append(identity.parallel.strip())
    target_text = " ".join(p for p in target_parts if p).strip() or query.strip()
    target_lower = target_text.lower()

    set_lower = (identity.set_name.strip().lower() if identity else "")
    parallel_raw = (identity.parallel.strip() if identity and identity.parallel else "Base")
    is_base_parallel = parallel_raw.lower() in ("", "base", "unknown")
    clean_num = identity.card_number.strip().lstrip("#").lower() if identity and identity.card_number else ""
    year_str = str(identity.year) if identity and identity.year else ""

    best_product = products[0]
    best_score = float("-inf")

    for idx, prod in enumerate(products):
        console_name = str(prod.get("console-name") or "").strip()
        product_name = str(prod.get("product-name") or "").strip()
        combined = f"{console_name} {product_name}".strip()
        combined_lower = combined.lower()

        score = float(fuzz.token_set_ratio(target_lower, combined_lower))
        score += 0.25 * float(fuzz.token_sort_ratio(target_lower, combined_lower))

        if year_str:
            if re.search(rf"\b{re.escape(year_str)}\b", combined_lower):
                score += 25.0
            else:
                score -= 20.0

        if set_lower:
            set_sim = fuzz.partial_ratio(set_lower, combined_lower)
            if set_sim >= 80:
                score += 20.0
            elif set_sim < 50:
                score -= 10.0

        if clean_num:
            num_pat = rf"(?:#|\bno\.?\s*|\b){re.escape(clean_num)}\b"
            if re.search(num_pat, product_name.lower()):
                score += 30.0
            else:
                score -= 15.0

        if is_base_parallel:
            # Penalize colored/refractor/auto variants when searching for Base (unless in set_name)
            extra_variant_hits = sum(
                1
                for tok in _PARALLEL_HINT_TOKENS
                if re.search(rf"\b{re.escape(tok)}\b", product_name.lower())
                and tok not in set_lower
            )
            if re.search(r"/\d+\b", product_name.lower()):
                extra_variant_hits += 1
            score -= 12.0 * extra_variant_hits
        else:
            par_lower = parallel_raw.lower()
            par_tokens = [t for t in re.findall(r"[a-z0-9]+", par_lower) if t not in ("card", "parallel")]
            if par_tokens and all(re.search(rf"\b{re.escape(t)}\b", combined_lower) for t in par_tokens):
                score += 35.0
            elif fuzz.partial_ratio(par_lower, combined_lower) >= 80:
                score += 22.0
            else:
                score -= 20.0

        # Tiny tie-breaker preserving API ranking order
        score -= idx * 0.01

        if score > best_score:
            best_score = score
            best_product = prod

    return best_product


def parse_sportscardspro_prices(product: dict[str, Any]) -> dict[str, float]:
    """Convert verified SportsCardsPro/PriceCharting integer-penny keys to USD grade buckets."""
    medians: dict[str, float] = {}
    for bucket, json_key in SPORTSCARDSPRO_PENNY_MAPPING.items():
        raw = product.get(json_key)
        if isinstance(raw, (int, float)) and raw > 0:
            medians[bucket] = round(float(raw) / 100.0, 2)
    return medians


async def _fetch_sportscardspro_sold(
    query: str,
    settings: Settings,
    identity: CardIdentity | None = None,
) -> tuple[dict[str, float], list[MarketListing]]:
    """Query SportsCardsPro / PriceCharting API for historical Raw & Graded valuations."""
    token = settings.sportscardspro_api_token.strip()
    if not token:
        return {}, []

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            "https://www.sportscardspro.com/api/products",
            params={"t": token, "q": query},
        )
        if resp.status_code != 200:
            return {}, []
        data: dict[str, Any] = resp.json()

    products = data.get("products") or []
    if not products:
        return {}, []

    top = rank_sportscardspro_product(products, identity=identity, query=query)
    medians = parse_sportscardspro_prices(top)

    product_name = str(top.get("product-name") or query)
    listings: list[MarketListing] = [
        MarketListing(
            title=f"{product_name} ({bucket.replace('_', ' ')})",
            price_usd=val,
            shipping_usd=0.0,
            total_usd=val,
            condition_bucket=bucket,  # type: ignore[arg-type]
            listing_type="SOLD",
            source="sportscardspro_api",
        )
        for bucket, val in medians.items()
    ]
    return medians, listings


async def fetch_market_comps(
    request: MarketCompsRequest,
    settings: Settings,
    cache: CompsCache | None = None,
) -> MarketCompsResponse:
    """Aggregate active listings, historical sold comps, and free deep links."""
    query_raw = build_raw_query(request.identity)
    query_graded = build_graded_query(request.identity, "PSA 10")
    base_query = build_base_query(request.identity)
    deep_links = build_free_deep_links(request.identity)

    has_live_provider = bool(
        (settings.ebay_client_id.strip() and settings.ebay_client_secret.strip())
        or settings.sportscardspro_api_token.strip()
    )
    cache_key = f"comps:{base_query.lower()}:a={int(request.include_active)}:s={int(request.include_sold)}"
    if cache is not None and has_live_provider:
        cached = cache.get(cache_key)
        if cached:
            resp = MarketCompsResponse.model_validate(cached)
            if "sqlite_cache" not in resp.sources_used:
                resp.sources_used.append("sqlite_cache")
            return resp

    active_listings: list[MarketListing] = []
    recent_sales: list[MarketListing] = []
    sources_used: list[str] = ["free_deep_links"]
    warnings: list[str] = []

    if request.include_active and settings.ebay_client_id.strip() and settings.ebay_client_secret.strip():
        try:
            raw_active = await _fetch_ebay_active_listings(
                query_raw, "RAW", settings, identity=request.identity
            )
            psa10_active = await _fetch_ebay_active_listings(
                query_graded, "PSA_10", settings, identity=request.identity
            )
            psa9_active = await _fetch_ebay_active_listings(
                build_graded_query(request.identity, "PSA 9"),
                "PSA_9",
                settings,
                identity=request.identity,
            )
            active_listings.extend(filter_and_dedupe_listings(raw_active + psa10_active + psa9_active))
            sources_used.append("ebay_browse_api")
        except Exception as exc:
            warnings.append(f"eBay Browse API error ({type(exc).__name__}).")
    elif request.include_active:
        warnings.append("eBay Browse API keys not set — active listings skipped ($0 mode).")

    scp_medians: dict[str, float] = {}
    if request.include_sold and settings.sportscardspro_api_token.strip():
        try:
            scp_medians, scp_listings = await _fetch_sportscardspro_sold(
                base_query, settings, identity=request.identity
            )
            recent_sales.extend(scp_listings)
            if scp_listings:
                sources_used.append("sportscardspro_api")
        except Exception as exc:
            warnings.append(f"SportsCardsPro API error ({type(exc).__name__}).")
    elif request.include_sold:
        warnings.append(
            "No sold-comps API token set — use the 130point / eBay Sold buttons or enter comps manually."
        )

    raw_sold_prices = [s.total_usd for s in recent_sales if s.condition_bucket == "RAW"]
    raw_sold_median = scp_medians.get("RAW") or trimmed_median(raw_sold_prices)

    graded_sold_medians: dict[str, float] = {}
    graded_sold_counts: dict[str, int] = {}
    for bucket in ALL_GRADED_BUCKETS:
        prices = [s.total_usd for s in recent_sales if s.condition_bucket == bucket]
        med = scp_medians.get(bucket) or trimmed_median(prices)
        if med is not None:
            graded_sold_medians[bucket] = med
            graded_sold_counts[bucket] = len(prices) or 1

    raw_active_prices = [a.total_usd for a in active_listings if a.condition_bucket == "RAW"]
    graded_active_floors = {
        bucket: round(min(a.total_usd for a in active_listings if a.condition_bucket == bucket), 2)
        for bucket in ALL_GRADED_BUCKETS
        if any(a.condition_bucket == bucket for a in active_listings)
    }

    stats = MarketSummaryStats(
        raw_sold_median=raw_sold_median,
        raw_sold_count=len(raw_sold_prices) or (1 if "RAW" in scp_medians else 0),
        raw_active_floor=round(min(raw_active_prices), 2) if raw_active_prices else None,
        graded_sold_medians=graded_sold_medians,
        graded_sold_counts=graded_sold_counts,
        graded_active_floors=graded_active_floors,
    )

    response = MarketCompsResponse(
        query_raw=query_raw,
        query_graded=query_graded,
        stats=stats,
        recent_sales=recent_sales,
        active_listings=active_listings,
        deep_links=deep_links,
        sources_used=sources_used,
        warnings=warnings,
    )
    if cache is not None and has_live_provider and (recent_sales or active_listings):
        cache.set(cache_key, response.model_dump(mode="json"))
    return response
