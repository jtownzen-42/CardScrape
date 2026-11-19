"""Tests for sports card comp query building, junk filtering, and outlier trimming."""

from __future__ import annotations

from app.models.schemas import CardIdentity, MarketListing, Sport
from app.services.comp_cleaner import (
    build_free_deep_links,
    build_graded_query,
    build_raw_query,
    filter_and_dedupe_listings,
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
    )
    raw_q = build_raw_query(card)
    graded_q = build_graded_query(card, "PSA 10")
    assert "2015 Upper Deck Young Guns Connor McDavid #201" in raw_q
    assert "-PSA" in raw_q
    assert "PSA 10" in graded_q

    links = build_free_deep_links(card)
    assert "130point.com/sales/" in links["130point_all"]
    assert "LH_Sold=1" in links["ebay_sold_raw"]
    assert "PSA+10" in links["ebay_sold_psa10"]


def test_listing_hygiene_filters_lots_reprints_and_mismatched_slabs() -> None:
    assert is_clean_listing_title("2020 Panini Prizm Justin Herbert #325 Silver Prizm", expect_raw=True)
    assert not is_clean_listing_title("2020 Panini Prizm Justin Herbert Lot of 5 Cards", expect_raw=True)
    assert not is_clean_listing_title("1986 Fleer Michael Jordan #57 Reprint RP", expect_raw=True)
    assert not is_clean_listing_title("2020 Panini Prizm Justin Herbert #325 PSA 10", expect_raw=True)
    assert is_clean_listing_title("2020 Panini Prizm Justin Herbert #325 PSA 10", expect_raw=False)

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


def test_iqr_trimmed_median_removes_extreme_outlier() -> None:
    prices = [48.0, 50.0, 51.0, 52.0, 53.0, 5000.0]
    assert trimmed_median(prices) == 51.0
