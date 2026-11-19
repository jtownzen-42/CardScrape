"""End-to-end tests for PP-OCRv6 multi-pass spatial OCR, Big-4 knowledge parser, and local player catalog."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from app.models.schemas import Sport
from app.services.ocr_engine import extract_spatial_ocr
from app.services.player_catalog import PlayerCatalog
from app.services.sports_knowledge import extract_tcdb_glossary_markers, parse_sports_card_from_ocr


def _make_jpeg(img: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    assert ok
    return buf.tobytes()


def test_ppocr_v6_end_to_end_front_and_back_card_extraction() -> None:
    # Build a synthetic front + back NBA sports card with stat-table trap years + corner card #
    front = np.full((700, 500, 3), 240, dtype=np.uint8)
    cv2.putText(front, "PANINI PRIZM", (120, 75), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 3)
    cv2.putText(front, "VICTOR WEMBANYAMA", (35, 560), cv2.FONT_HERSHEY_SIMPLEX, 1.05, (15, 15, 15), 3)
    cv2.putText(front, "SAN ANTONIO SPURS", (95, 620), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (50, 50, 50), 2)
    cv2.putText(front, "RC", (420, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (180, 20, 20), 3)

    back = np.full((700, 500, 3), 245, dtype=np.uint8)
    # Standalone card number in top-right corner (no '#' prefix!)
    cv2.putText(back, "136", (415, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (10, 10, 10), 2)
    cv2.putText(back, "VICTOR WEMBANYAMA", (70, 95), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (10, 10, 10), 2)
    cv2.putText(back, "Born: 2004", (40, 220), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2)
    cv2.putText(back, "2021 2022 CAREER TOTALS", (40, 300), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2)
    cv2.putText(back, "2023 PANINI AMERICA INC", (60, 660), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (20, 20, 20), 2)

    front_tokens = extract_spatial_ocr(_make_jpeg(front), side="front")
    back_tokens = extract_spatial_ocr(_make_jpeg(back), side="back")
    assert front_tokens
    assert back_tokens

    identity = parse_sports_card_from_ocr(front_tokens + back_tokens)
    assert identity.player_name == "Victor Wembanyama"
    assert identity.sport == Sport.BASKETBALL
    assert identity.team == "San Antonio Spurs"
    assert identity.year == 2023
    assert identity.maker == "Panini"
    assert identity.set_name == "Prizm"
    assert identity.card_number == "136"
    assert identity.is_rookie is True
    assert identity.source_provider == "ppocr_v6_spatial"


def test_fuzzy_ocr_typo_recovery_and_team_exclusion() -> None:
    messy_ocr = """
    T0PPS CHR0ME
    AARON JUDGE
    NEW YORK YANKEES
    US110
    24/99
    Copyright 2024 The Topps Company Inc
    """
    identity = parse_sports_card_from_ocr([], mlkit_ocr_text=messy_ocr)
    assert identity.player_name == "Aaron Judge"
    assert identity.sport == Sport.BASEBALL
    assert identity.team == "New York Yankees"
    assert identity.year == 2024
    assert identity.maker == "Topps"
    assert identity.set_name == "Topps Chrome"
    assert identity.card_number == "US110"
    assert identity.serial_numbered == "24/99"


def test_vertical_front_strip_rotated_ocr_extracts_sideways_player_name() -> None:
    """Verify 90°/270° rotated front-edge strip passes capture vertical player names."""
    # Draw clean horizontal text on a banner, rotate 90° CCW so it runs vertically along the left 22% strip
    banner = np.full((100, 620, 3), 245, dtype=np.uint8)
    cv2.putText(banner, "CONNOR BEDARD", (60, 68), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (15, 15, 15), 3)
    vert_strip = cv2.rotate(banner, cv2.ROTATE_90_COUNTERCLOCKWISE)  # shape (620, 100, 3)

    front = np.full((700, 500, 3), 245, dtype=np.uint8)
    front[40:660, 5:105] = vert_strip
    cv2.putText(front, "UPPER DECK", (180, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (20, 20, 20), 2)
    cv2.putText(front, "CHICAGO BLACKHAWKS", (130, 640), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (20, 20, 20), 2)

    tokens = extract_spatial_ocr(_make_jpeg(front), side="front")
    joined = " ".join(t.text.upper() for t in tokens)
    assert "CONNOR" in joined and "BEDARD" in joined


def test_big4_new_and_historical_franchises_and_tcdb_glossary_markers() -> None:
    # Utah Mammoth (NHL) + TCDB glossary markers (AU, MEM, SN50, SSP)
    utah_ocr = """
    CLAYTON KELLER
    UTAH MAMMOTH
    2025 UPPER DECK
    #142 AU MEM SN50 SSP
    """
    utah_id = parse_sports_card_from_ocr([], mlkit_ocr_text=utah_ocr)
    assert utah_id.team == "Utah Mammoth"
    assert utah_id.sport == Sport.HOCKEY
    assert utah_id.is_auto is True
    assert utah_id.is_relic is True
    assert utah_id.serial_numbered == "/50"
    assert "SSP" in utah_id.parallel_candidates

    # Additional added Big-4 franchises
    for snippet, expected_team, expected_sport in [
        ("LOGAN COOLEY\nUTAH HOCKEY CLUB\n2024 UPPER DECK", "Utah Hockey Club", Sport.HOCKEY),
        ("SHANE DOAN\nARIZONA COYOTES\n2015 UPPER DECK", "Arizona Coyotes", Sport.HOCKEY),
        ("BRENT ROOKER\nSACRAMENTO ATHLETICS\n2025 TOPPS", "Sacramento Athletics", Sport.BASEBALL),
        ("TERRY MCLAURIN\nWASHINGTON FOOTBALL TEAM\n2020 PANINI PRIZM", "Washington Football Team", Sport.FOOTBALL),
        ("SHAREEF ABDUR-RAHIM\nVANCOUVER GRIZZLIES\n1996 TOPPS", "Vancouver Grizzlies", Sport.BASKETBALL),
        ("KEMBA WALKER\nCHARLOTTE BOBCATS\n2012 PANINI PRIZM", "Charlotte Bobcats", Sport.BASKETBALL),
        ("JIM HART\nST. LOUIS CARDINALS\nNFL QUARTERBACK 1978 TOPPS", "St. Louis Cardinals", Sport.FOOTBALL),
        ("OZZIE SMITH\nST. LOUIS CARDINALS\nMLB SHORTSTOP 1985 TOPPS", "St. Louis Cardinals", Sport.BASEBALL),
    ]:
        parsed = parse_sports_card_from_ocr([], mlkit_ocr_text=snippet)
        assert parsed.team == expected_team
        assert parsed.sport == expected_sport

    # TCDB glossary marker parser checks (UER, COR, VAR, SP, SSP, SN<N>, MEM, AU, RC)
    markers = extract_tcdb_glossary_markers("1990 Topps #414 Frank Thomas UER VAR SP SN99 RC AU MEM")
    assert markers["is_rookie"] is True
    assert markers["is_auto"] is True
    assert markers["is_relic"] is True
    assert markers["serial_numbered"] == "/99"
    assert set(markers["variation_tags"]) >= {"UER", "VAR", "SP"}

    # Ensure "SP Authentic" does NOT trigger a false-positive SP short-print tag
    spa_markers = extract_tcdb_glossary_markers("2023 Upper Deck SP Authentic Connor Bedard")
    assert "SP" not in spa_markers["variation_tags"]


def test_player_catalog_graceful_missing_db_and_career_span_rookie_lookup(tmp_path: Path) -> None:
    # 1. Missing DB degrades gracefully and does NOT create an empty file on disk
    missing_path = tmp_path / "not_synced_yet.db"
    empty_catalog = PlayerCatalog(db_path=missing_path)
    assert empty_catalog.is_available() is False
    assert empty_catalog.lookup_player("Shohei Ohtani") is None
    assert empty_catalog.get_stats()["total_players"] == 0
    assert not missing_path.exists()

    # 2. Seed temp catalog with duplicate names + rookie/draft metadata
    db_path = tmp_path / "players_test.db"
    catalog = PlayerCatalog(db_path=db_path)
    inserted = catalog.upsert_players(
        [
            {
                "full_name": "Ken Griffey Sr.",
                "sport": "BASEBALL",
                "team": "Cincinnati Reds",
                "rookie_year": 1973,
                "active_from": 1973,
                "active_to": 1991,
                "source": "test",
                "source_id": "kg_sr",
            },
            {
                "full_name": "Ken Griffey Jr.",
                "sport": "BASEBALL",
                "team": "Seattle Mariners",
                "rookie_year": 1989,
                "draft_year": 1987,
                "active_from": 1989,
                "active_to": 2010,
                "is_hof": True,
                "source": "test",
                "source_id": "kg_jr",
            },
            {
                "full_name": "Shohei Ohtani",
                "sport": "BASEBALL",
                "team": "Los Angeles Angels",
                "rookie_year": 2018,
                "active_from": 2018,
                "active_to": 2026,
                "source": "test",
                "source_id": "ohtani",
            },
            {
                "full_name": "Clayton Keller",
                "sport": "HOCKEY",
                "team": "Utah Mammoth",
                "rookie_year": 2017,
                "draft_year": 2016,
                "active_from": 2017,
                "active_to": 2026,
                "source": "test",
                "source_id": "keller",
            },
        ]
    )
    assert inserted == 4
    assert catalog.is_available() is True
    stats = catalog.get_stats()
    assert stats["available"] is True
    assert stats["total_players"] == 4
    assert stats["by_sport"]["BASEBALL"] == 3
    assert stats["by_sport"]["HOCKEY"] == 1

    # Career-span disambiguation: 1978 Ken Griffey -> Sr., 1995 Ken Griffey -> Jr.
    sr = catalog.lookup_player("Ken Griffey", sport=Sport.BASEBALL, card_year=1978, team="Cincinnati Reds")
    jr = catalog.lookup_player("Ken Griffey", sport=Sport.BASEBALL, card_year=1995, team="Seattle Mariners")
    assert sr is not None and sr.full_name == "Ken Griffey Sr."
    assert jr is not None and jr.full_name == "Ken Griffey Jr."

    # RapidFuzz typo canonicalization + automatic is_rookie verification (no "RC" text in OCR!)
    ocr_no_rc = """
    SH0HEI 0HTANI
    TOPPS CHROME
    #150
    Copyright 2018 The Topps Company Inc
    """
    ident = parse_sports_card_from_ocr([], mlkit_ocr_text=ocr_no_rc, catalog=catalog)
    assert ident.player_name == "Shohei Ohtani"
    assert ident.sport == Sport.BASEBALL
    assert ident.team == "Los Angeles Angels"
    assert ident.year == 2018
    assert ident.is_rookie is True
