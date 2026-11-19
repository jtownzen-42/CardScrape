"""Official PSA Public API cert verification provider."""

from __future__ import annotations

import httpx

from app.models.schemas import CardIdentity, Sport

PSA_CERT_URL = "https://api.psacard.com/publicapi/cert/GetByCertNumber/{cert_number}"


def _infer_sport_from_psa(category: str, brand: str) -> Sport:
    combined = f"{category} {brand}".lower()
    if "baseball" in combined:
        return Sport.BASEBALL
    if "basketball" in combined:
        return Sport.BASKETBALL
    if "football" in combined:
        return Sport.FOOTBALL
    if "hockey" in combined:
        return Sport.HOCKEY
    return Sport.UNKNOWN


async def fetch_psa_cert(cert_number: str, token: str) -> CardIdentity | None:
    """Fetch verified card identity from the official PSA Public API."""
    cleaned_cert = cert_number.strip()
    if not cleaned_cert or not token.strip():
        return None

    headers = {"Authorization": f"Bearer {token.strip()}"}
    url = PSA_CERT_URL.format(cert_number=cleaned_cert)

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(url, headers=headers)
        if resp.status_code != 200:
            return None
        payload = resp.json()

    cert_data = payload.get("PSACert") if isinstance(payload, dict) else None
    if not isinstance(cert_data, dict):
        return None

    year_raw = cert_data.get("Year")
    year_val = int(year_raw) if isinstance(year_raw, (int, str)) and str(year_raw).isdigit() else None
    brand = str(cert_data.get("Brand") or "").strip()
    subject = str(cert_data.get("Subject") or "").strip()
    variety = str(cert_data.get("Variety") or "").strip() or "Base"
    card_num = str(cert_data.get("CardNumber") or "").strip()
    category = str(cert_data.get("Category") or "").strip()

    return CardIdentity(
        player_name=subject,
        sport=_infer_sport_from_psa(category, brand),
        year=year_val,
        maker=brand.split()[0] if brand else "",
        set_name=brand,
        card_number=card_num,
        parallel=variety,
        parallel_candidates=list(dict.fromkeys([variety, "Base"])),
        slab_grader="PSA",
        slab_cert=cleaned_cert,
        confidence=0.99,
        source_provider="psa_public_api",
    )
