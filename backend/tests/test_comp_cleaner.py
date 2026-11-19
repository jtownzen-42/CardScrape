"""Tests for comp query builders, TCDB/market deep links, SportsCardsPro mapping, PSA, and Wikidata P5421."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import httpx

from app.models.schemas import CardIdentity, MarketListing, Sport
from app.providers.market_provider import (
    build_ebay_browse_params,
    clear_ebay_token_cache,
    parse_sportscardspro_prices,
    rank_sportscardspro_product,
    _fetch_ebay_oauth_token,
)
from app.providers.psa_provider import (
    fetch_psa_cert_images,
    fetch_psa_spec_population,
    parse_psa_cert_payload,
)
from app.providers.web_verify_provider import (
    lookup_baseballcardpedia_set,
    resolve_tcdb_pid_via_wikidata,
)
from app.services.cache import CompsCache
from app.services.comp_cleaner import (
    build_cert_deep_links,
    build_clipboard_query,
    build_free_deep_links,
    build_graded_query,
    build_raw_query,
    build_tcdb_deep_links,
    filter_and_dedupe_listings,
    infer_condition_bucket,
    is_clean_listing_title,
    trimmed_median,
)


def test_query_builders_and_deep_links() -> None:
    card = CardIdentity(
        player_name="Connor McDavid",
        sport=Sport.HOCKEY,
        year=2015,
        maker="Upper Deck",
        set_name="Young Guns",
        card_number="201",
        parallel="Base",
        is_rookie=True,
    )
    raw_q = build_raw_query(card)
    graded_q = build_graded_query(card, "PSA 10")
    assert "2015 Upper Deck Young Guns Connor McDavid #201" in raw_q
    assert "-PSA" in raw_q
    assert "PSA 10" in graded_q

    clip_q = build_clipboard_query(card)
    assert clip_q == "2015 Upper Deck Young Guns Connor McDavid 201"
    assert "-PSA" not in clip_q
    assert "#" not in clip_q

    links = build_free_deep_links(card)
    assert links["clipboard_query"] == clip_q
    assert links["130point_sales"] == "https://130point.com/sales/"
    assert "130point.com/sales/" in links["130point_all"]
    assert "LH_Sold=1" in links["ebay_sold_raw"]
    assert "&_sacat=261328" in links["ebay_sold_raw"]
    assert "&_sacat=261328" in links["ebay_sold_psa10"]
    assert "&_sacat=261328" in links["ebay_sold_psa9"]
    assert "PSA+10" in links["ebay_sold_psa10"]

    # Sanctioned $0 market & pop deep links
    assert links["gemrate_pop"] == "https://www.gemrate.com/universal-search"
    assert "comc.com/Cards/=" in links["comc"]
    assert "fanaticscollect.com/marketplace?q=" in links["fanatics_collect"]
    assert "goldin.co/buy?search=" in links["goldin"]
    assert "sports.ha.com/c/search-results.zx?Ntt=" in links["heritage"]
    assert "sportscardspro.com/search-products?q=" in links["sportscardspro_web"]

    # TCDB sport-scoped links (NEVER SearchCategory=All!)
    assert "SearchCategory=All" not in links["tcdb_checklist"]
    assert "SearchCategory=Hockey" in links["tcdb_checklist"]
    assert links["tcdb_year_sets"] == "https://www.tcdb.com/ViewAll.cfm/sp/Hockey/year/2015"
    assert links["tcdb_image_search"] == "https://www.tcdb.com/ImageSearch.cfm"


def test_tcdb_precision_links_with_wikidata_pid_and_linked_sid_cid() -> None:
    card = CardIdentity(
        player_name="Shohei Ohtani",
        sport=Sport.BASEBALL,
        year=2024,
        maker="Topps",
        set_name="Chrome",
        card_number="#1",
        tcdb_pid=51878,
        tcdb_sid=654047,
        tcdb_cid=38487072,
    )
    links = build_tcdb_deep_links(card)
    assert links["tcdb_view_card"] == "https://www.tcdb.com/ViewCard.cfm/sid/654047/cid/38487072"
    assert links["tcdb_card_price"] == "https://www.tcdb.com/Price.cfm/sid/654047/cid/38487072"
    assert links["tcdb_checklist"] == "https://www.tcdb.com/Checklist.cfm/sid/654047"
    assert links["tcdb_parallels"] == "https://www.tcdb.com/Inserts.cfm/sid/654047"
    assert links["tcdb_errors"] == "https://www.tcdb.com/Errors.cfm/sid/654047"
    assert links["tcdb_rookies"] == "https://www.tcdb.com/Rookies.cfm/sid/654047"
    assert links["tcdb_year_sets"] == "https://www.tcdb.com/ViewAll.cfm/sp/Baseball/year/2024"
    assert links["tcdb_player"].startswith(
        "https://www.tcdb.com/Person.cfm/pid/51878/col/1/yea/2024/Shohei-Ohtani?sTeam=&sCardNum=1&sNote="
    )

    # Sport.UNKNOWN falls back to valid Multi-Sport (never All)
    unknown_links = build_tcdb_deep_links(CardIdentity(player_name="Bo Jackson", sport=Sport.UNKNOWN))
    assert "SearchCategory=Multi-Sport" in unknown_links["tcdb_checklist"]
    assert "SearchCategory=All" not in unknown_links["tcdb_checklist"]


def test_cert_deep_links_all_five_graders() -> None:
    assert build_cert_deep_links("PSA", "12345678")["cert_verify"] == "https://www.psacard.com/cert/12345678"
    assert build_cert_deep_links("SGC", "7654321")["cert_verify"] == "https://gosgc.com/cert-code-lookup"
    assert "item_type=BGS&item_id=0012345678" in build_cert_deep_links("BGS", "0012345678")["cert_verify"]
    assert build_cert_deep_links("CGC", "1401234")["cert_verify"] == "https://www.cgccards.com/certlookup/1401234/"
    assert build_cert_deep_links("TAG", "M9956859")["cert_verify"] == "https://my.taggrading.com/card/M9956859"


def test_sportscardspro_penny_mapping_and_product_ranking() -> None:
    product = {
        "console-name": "2023 Panini Prizm Basketball",
        "product-name": "Victor Wembanyama #136 Silver Prizm",
        "loose-price": 4500,          # RAW -> $45.00
        "cib-price": 5500,            # PSA_7 -> $55.00
        "new-price": 7500,            # PSA_8 -> $75.00
        "graded-price": 12000,        # PSA_9 -> $120.00
        "box-only-price": 18000,      # BGS_9_5 -> $180.00
        "manual-only-price": 35000,   # PSA_10 -> $350.00
        "bgs-10-price": 55000,        # BGS_10 -> $550.00
        "condition-17-price": 28000,  # CGC_10 -> $280.00
        "condition-18-price": 30000,  # SGC_10 -> $300.00
        "condition-19-price": 42000,  # CGC_10_P -> $420.00
        "condition-20-price": 95000,  # BGS_10_BL -> $950.00
        "condition-21-price": 31000,  # TAG_10 -> $310.00
    }
    parsed = parse_sportscardspro_prices(product)
    assert parsed == {
        "RAW": 45.0,
        "PSA_7": 55.0,
        "PSA_8": 75.0,
        "PSA_9": 120.0,
        "BGS_9_5": 180.0,
        "PSA_10": 350.0,
        "BGS_10": 550.0,
        "CGC_10": 280.0,
        "SGC_10": 300.0,
        "CGC_10_P": 420.0,
        "BGS_10_BL": 950.0,
        "TAG_10": 310.0,
    }

    # Product ranking chooses matching year/set/card#/parallel over products[0]
    card = CardIdentity(
        player_name="Victor Wembanyama",
        sport=Sport.BASKETBALL,
        year=2023,
        maker="Panini",
        set_name="Prizm",
        card_number="136",
        parallel="Silver Prizm",
    )
    candidates = [
        {"console-name": "2023 Panini Prizm Basketball", "product-name": "Victor Wembanyama #136"},
        {"console-name": "2023 Panini Hoops Basketball", "product-name": "Victor Wembanyama #277"},
        {"console-name": "2023 Panini Prizm Basketball", "product-name": "Victor Wembanyama #136 Silver Prizm"},
    ]
    best = rank_sportscardspro_product(candidates, identity=card)
    assert best["product-name"] == "Victor Wembanyama #136 Silver Prizm"


def test_ebay_browse_params_and_oauth_cache() -> None:
    card = CardIdentity(
        player_name="Victor Wembanyama",
        sport=Sport.BASKETBALL,
        year=2023,
        maker="Panini",
        set_name="Prizm",
        card_number="136",
    )
    raw_params = build_ebay_browse_params("2023 Panini Prizm Victor Wembanyama", "RAW", identity=card)
    assert raw_params["category_ids"] == "261328"
    assert raw_params["filter"] == "conditionIds:{4000},buyingOptions:{FIXED_PRICE}"
    assert "categoryId:261328" in raw_params["aspect_filter"]
    assert "Sport:{Basketball}" in raw_params["aspect_filter"]
    assert "Graded:{No}" in raw_params["aspect_filter"]
    assert raw_params["sort"] == "price"

    psa10_params = build_ebay_browse_params("2023 Panini Prizm Victor Wembanyama", "PSA_10", identity=card)
    assert psa10_params["filter"] == "conditionIds:{2750},buyingOptions:{FIXED_PRICE}"
    assert "Graded:{Yes}" in psa10_params["aspect_filter"]
    assert "Grade:{10}" in psa10_params["aspect_filter"]

    # Verify in-memory OAuth2 token caching hits endpoint only once
    clear_ebay_token_cache()
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(200, json={"access_token": "tok_cached_123", "expires_in": 7200})

    async def _run() -> tuple[str | None, str | None]:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            t1 = await _fetch_ebay_oauth_token(client, "cid", "csec")
            t2 = await _fetch_ebay_oauth_token(client, "cid", "csec")
            return t1, t2

    t1, t2 = asyncio.run(_run())
    assert t1 == "tok_cached_123"
    assert t2 == "tok_cached_123"
    assert calls["count"] == 1
    clear_ebay_token_cache()


def test_wikidata_p5421_and_baseballcardpedia_cached(tmp_path: Path) -> None:
    cache = CompsCache(db_path=tmp_path / "cache.db")
    seen_hosts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_hosts.append(request.url.host)
        if request.url.host == "en.wikipedia.org":
            return httpx.Response(
                200,
                json={"query": {"pages": {"123": {"pageprops": {"wikibase_item": "Q17218574"}}}}},
            )
        if request.url.host == "www.wikidata.org":
            return httpx.Response(
                200,
                json={
                    "entities": {
                        "Q17218574": {
                            "claims": {
                                "P5421": [{"mainsnak": {"datavalue": {"value": "51878"}}}]
                            }
                        }
                    }
                },
            )
        if request.url.host == "baseballcardpedia.com":
            return httpx.Response(
                200,
                json={
                    "query": {
                        "search": [
                            {"title": "2024 Topps Chrome", "pageid": 999, "snippet": "300-card MLB set"}
                        ]
                    }
                },
            )
        return httpx.Response(404)

    async def _run() -> tuple[int | None, int | None, dict[str, Any] | None]:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            pid1 = await resolve_tcdb_pid_via_wikidata("Shohei Ohtani", client=client, cache=cache)
            # Second call must come from SQLite cache (no extra HTTP requests)
            pid2 = await resolve_tcdb_pid_via_wikidata("Shohei Ohtani", client=client, cache=cache)
            bcp = await lookup_baseballcardpedia_set(2024, "Chrome", maker="Topps", cache=cache, client=client)
            return pid1, pid2, bcp

    pid1, pid2, bcp = asyncio.run(_run())
    assert pid1 == 51878
    assert pid2 == 51878
    assert "www.tcdb.com" not in seen_hosts
    assert seen_hosts.count("www.wikidata.org") == 1
    assert bcp is not None
    assert bcp["title"] == "2024 Topps Chrome"
    assert "baseballcardpedia.com/index.php/2024_Topps_Chrome" in bcp["url"]


def test_psa_cert_parsing_spec_population_and_images_cached(tmp_path: Path, monkeypatch: Any) -> None:
    payload = {
        "PSACert": {
            "CertNumber": "12345678",
            "SpecID": 445566,
            "Year": "2024",
            "Brand": "TOPPS CHROME",
            "Category": "BASEBALL CARDS",
            "CardNumber": "1",
            "Subject": "SHOHEI OHTANI",
            "Variety": "REFRACTOR",
            "TotalPopulation": 1200,
            "PopulationHigher": 0,
        }
    }
    ident = parse_psa_cert_payload(payload, "12345678")
    assert ident is not None
    assert ident.psa_spec_id == 445566
    assert ident.psa_total_pop == 1200
    assert ident.sport == Sport.BASEBALL

    cache = CompsCache(db_path=tmp_path / "psa_cache.db")
    call_counts = {"pop": 0, "img": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if "/pop/GetPSASpecPopulation/" in str(request.url):
            call_counts["pop"] += 1
            return httpx.Response(200, json={"Total": 1000, "Grade10": 420, "Grade9": 480, "Grade8": 100})
        if "/cert/GetImagesByCertNumber/" in str(request.url):
            call_counts["img"] += 1
            return httpx.Response(
                200,
                json=[
                    {"IsFrontImage": True, "ImageURL": "https://d1htnxwo4o0jhw.cloudfront.net/front.jpg"},
                    {"IsFrontImage": False, "ImageURL": "https://d1htnxwo4o0jhw.cloudfront.net/back.jpg"},
                ],
            )
        return httpx.Response(404)

    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "app.providers.psa_provider.httpx.AsyncClient",
        lambda *args, **kwargs: real_async_client(transport=httpx.MockTransport(handler)),
    )

    async def _run() -> tuple[dict[str, Any] | None, dict[str, Any] | None, list[dict[str, Any]] | None]:
        pop1 = await fetch_psa_spec_population(445566, "tok", cache=cache)
        pop2 = await fetch_psa_spec_population(445566, "tok", cache=cache)
        imgs = await fetch_psa_cert_images("12345678", "tok", cache=cache)
        return pop1, pop2, imgs

    pop1, pop2, imgs = asyncio.run(_run())
    assert pop1 is not None and pop2 is not None
    assert pop1["gem_rate"] == 0.42
    assert pop1["total_pop"] == 1000
    assert call_counts["pop"] == 1  # second call served from 7-day SQLite cache
    assert imgs is not None and len(imgs) == 2
    assert imgs[0]["is_front"] is True


def test_listing_hygiene_buckets_and_iqr_trimmed_median() -> None:
    assert is_clean_listing_title("2020 Panini Prizm Justin Herbert #325 Silver Prizm", expect_raw=True)
    assert not is_clean_listing_title("2020 Panini Prizm Justin Herbert Lot of 5 Cards", expect_raw=True)
    assert not is_clean_listing_title("1986 Fleer Michael Jordan #57 Reprint RP", expect_raw=True)
    assert not is_clean_listing_title("2020 Panini Prizm Justin Herbert #325 PSA 10", expect_raw=True)
    assert is_clean_listing_title("2020 Panini Prizm Justin Herbert #325 PSA 10", expect_raw=False)

    assert infer_condition_bucket("2023 Prizm #136 PSA 7") == "PSA_7"
    assert infer_condition_bucket("2023 Prizm #136 BGS 10 Black Label") == "BGS_10_BL"
    assert infer_condition_bucket("2023 Prizm #136 BGS 10 Pristine") == "BGS_10"
    assert infer_condition_bucket("2023 Prizm #136 CGC 10 Pristine") == "CGC_10_P"
    assert infer_condition_bucket("2023 Prizm #136 CGC 10 Gem Mint") == "CGC_10"
    assert infer_condition_bucket("2023 Prizm #136 TAG 10 Gem Mint") == "TAG_10"

    deduped = filter_and_dedupe_listings(
        [
            MarketListing(
                title="2020 Panini Prizm Justin Herbert #325",
                price_usd=25.0,
                total_usd=25.0,
                condition_bucket="RAW",
                listing_type="SOLD",
                source="test",
            ),
            MarketListing(
                title="2020 Panini Prizm Justin Herbert #325",
                price_usd=25.0,
                total_usd=25.0,
                condition_bucket="RAW",
                listing_type="SOLD",
                source="test",
            ),
            MarketListing(
                title="2020 Panini Prizm Justin Herbert Mystery Pack",
                price_usd=20.0,
                total_usd=20.0,
                condition_bucket="RAW",
                listing_type="SOLD",
                source="test",
            ),
        ]
    )
    assert len(deduped) == 1

    prices = [48.0, 50.0, 51.0, 52.0, 53.0, 5000.0]
    assert trimmed_median(prices) == 51.0
