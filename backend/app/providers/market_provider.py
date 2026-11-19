"""Pluggable market data adapters (eBay Browse, SportsCardsPro, Ximilar + free deep links)."""

from __future__ import annotations

import base64
from typing import Any

import httpx

from app.config import Settings
from app.models.schemas import (
    MarketCompsRequest,
    MarketCompsResponse,
    MarketListing,
    MarketSummaryStats,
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


async def _fetch_ebay_oauth_token(client: httpx.AsyncClient, client_id: str, client_secret: str) -> str | None:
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
    return resp.json().get("access_token")


async def _fetch_ebay_active_listings(
    query: str,
    expected_bucket: str,
    settings: Settings,
) -> list[MarketListing]:
    if not (settings.ebay_client_id.strip() and settings.ebay_client_secret.strip()):
        return []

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
            headers={"Authorization": f"Bearer {token}"},
            params={
                "q": query,
                "category_ids": EBAY_SPORTS_CARDS_CATEGORY,
                "limit": "20",
            },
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


async def _fetch_sportscardspro_sold(
    query: str,
    settings: Settings,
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

    top = products[0]

    def cents_to_usd(key: str) -> float | None:
        raw = top.get(key)
        if isinstance(raw, (int, float)) and raw > 0:
            return round(float(raw) / 100.0, 2)
        return None

    # PriceCharting / SportsCardsPro standard penny price fields
    mapping = {
        "RAW": cents_to_usd("loose-price"),
        "PSA_8": cents_to_usd("cib-price"),
        "PSA_9": cents_to_usd("new-price"),
        "PSA_10": cents_to_usd("graded-price") or cents_to_usd("manual-only-price"),
        "BGS_9_5": cents_to_usd("bgs-10-price"),
    }
    medians = {k: v for k, v in mapping.items() if v is not None}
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
            raw_active = await _fetch_ebay_active_listings(query_raw, "RAW", settings)
            psa10_active = await _fetch_ebay_active_listings(query_graded, "PSA_10", settings)
            psa9_active = await _fetch_ebay_active_listings(
                build_graded_query(request.identity, "PSA 9"), "PSA_9", settings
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
            scp_medians, scp_listings = await _fetch_sportscardspro_sold(base_query, settings)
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

    graded_buckets = ("PSA_10", "PSA_9", "PSA_8", "SGC_10", "BGS_9_5")
    graded_sold_medians: dict[str, float] = {}
    graded_sold_counts: dict[str, int] = {}
    for bucket in graded_buckets:
        prices = [s.total_usd for s in recent_sales if s.condition_bucket == bucket]
        med = scp_medians.get(bucket) or trimmed_median(prices)
        if med is not None:
            graded_sold_medians[bucket] = med
            graded_sold_counts[bucket] = len(prices) or 1

    raw_active_prices = [a.total_usd for a in active_listings if a.condition_bucket == "RAW"]
    graded_active_floors = {
        bucket: round(min(a.total_usd for a in active_listings if a.condition_bucket == bucket), 2)
        for bucket in graded_buckets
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
