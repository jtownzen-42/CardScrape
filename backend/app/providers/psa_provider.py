"""Official PSA Public API cert verification, spec population & slab image provider."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from app.models.schemas import CardIdentity, Sport
from app.services.cache import CompsCache

PSA_API_BASE = "https://api.psacard.com/publicapi"
PSA_CERT_URL = f"{PSA_API_BASE}/cert/GetByCertNumber/{{cert_number}}"
PSA_CERT_IMAGES_URL = f"{PSA_API_BASE}/cert/GetImagesByCertNumber/{{cert_number}}"
PSA_SPEC_POP_URL = f"{PSA_API_BASE}/pop/GetPSASpecPopulation/{{spec_id}}"

PSA_DAILY_QUOTA_LIMIT = 100
PSA_CERT_TTL_SECONDS = 30 * 86400  # 30 days (cert metadata is immutable)
PSA_SPEC_POP_TTL_SECONDS = 7 * 86400  # 7 days
PSA_CERT_IMAGES_TTL_SECONDS = 30 * 86400  # 30 days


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


def _to_int_or_none(val: Any) -> int | None:
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    if isinstance(val, float):
        return int(val)
    if isinstance(val, str) and val.strip().isdigit():
        return int(val.strip())
    return None


def _case_insensitive_get(data: dict[str, Any], *keys: str) -> Any:
    lowered = {k.lower(): v for k, v in data.items()}
    for key in keys:
        if key.lower() in lowered:
            return lowered[key.lower()]
    return None


def _quota_cache_key() -> str:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"psa_api_daily_calls:{today}"


def _can_consume_psa_quota(cache: CompsCache | None) -> bool:
    """Return False if today's 100-call free PSA Public API quota is already exhausted."""
    if cache is None:
        return True
    state = cache.get(_quota_cache_key())
    if not state:
        return True
    return int(state.get("count", 0)) < PSA_DAILY_QUOTA_LIMIT


def _record_psa_call(cache: CompsCache | None, exhausted: bool = False) -> None:
    if cache is None:
        return
    key = _quota_cache_key()
    state = cache.get(key) or {"count": 0}
    new_count = PSA_DAILY_QUOTA_LIMIT if exhausted else int(state.get("count", 0)) + 1
    cache.set(key, {"count": new_count}, ttl_seconds=86400)


def _is_quota_exceeded_response(resp: httpx.Response) -> bool:
    if resp.status_code == 429:
        return True
    try:
        text = resp.text.lower()
        return "quota exceeded" in text or "maximum admitted" in text
    except Exception:
        return False


def parse_psa_cert_payload(payload: dict[str, Any], cert_number: str) -> CardIdentity | None:
    """Parse PSACert JSON (including SpecID, TotalPopulation, PopulationHigher) into CardIdentity."""
    cert_data = payload.get("PSACert") if isinstance(payload, dict) else None
    if not isinstance(cert_data, dict):
        return None

    year_val = _to_int_or_none(cert_data.get("Year"))
    brand = str(cert_data.get("Brand") or "").strip()
    subject = str(cert_data.get("Subject") or "").strip()
    variety = str(cert_data.get("Variety") or "").strip() or "Base"
    card_num = str(cert_data.get("CardNumber") or "").strip()
    category = str(cert_data.get("Category") or "").strip()

    spec_id = _to_int_or_none(_case_insensitive_get(cert_data, "SpecID", "SpecId"))
    total_pop = _to_int_or_none(_case_insensitive_get(cert_data, "TotalPopulation", "Population"))
    pop_higher = _to_int_or_none(_case_insensitive_get(cert_data, "PopulationHigher", "PopHigher"))

    # If the cert itself is PSA 10 (pop_higher == 0) we don't know total across all grades yet;
    # exact gem_rate is filled via fetch_psa_spec_population(spec_id). Still preserve total_pop.
    effective_total_pop = total_pop
    if total_pop is not None and pop_higher is not None and total_pop >= 0 and pop_higher >= 0:
        effective_total_pop = total_pop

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
        slab_cert=cert_number.strip(),
        psa_spec_id=spec_id,
        psa_total_pop=effective_total_pop,
        confidence=0.99,
        source_provider="psa_public_api",
    )


async def fetch_psa_spec_population(
    spec_id: int,
    token: str,
    cache: CompsCache | None = None,
) -> dict[str, Any] | None:
    """Fetch & cache (7-day TTL) full grade-by-grade PSA population for a SpecID.

    Respects the 100 calls/day free PSA Public API quota.
    """
    if spec_id <= 0 or not token.strip():
        return None

    cache_key = f"psa_spec_pop:{spec_id}"
    if cache is not None:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

    if not _can_consume_psa_quota(cache):
        return None

    headers = {"Authorization": f"Bearer {token.strip()}"}
    url = PSA_SPEC_POP_URL.format(spec_id=spec_id)

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(url, headers=headers)
        if _is_quota_exceeded_response(resp):
            _record_psa_call(cache, exhausted=True)
            return None
        _record_psa_call(cache)
        if resp.status_code != 200:
            return None
        payload = resp.json()

    if not isinstance(payload, dict):
        return None

    pop_obj = payload.get("PSAPop") or payload.get("PSASpecPopSummaryModel") or payload
    if not isinstance(pop_obj, dict):
        return None

    grade_10 = _to_int_or_none(_case_insensitive_get(pop_obj, "Grade10", "GemMint10", "PSA10")) or 0
    grade_9 = _to_int_or_none(_case_insensitive_get(pop_obj, "Grade9", "Mint9", "PSA9")) or 0
    grade_8 = _to_int_or_none(_case_insensitive_get(pop_obj, "Grade8", "PSA8")) or 0
    total_pop = _to_int_or_none(_case_insensitive_get(pop_obj, "Total", "TotalPopulation", "TotalPop"))

    if total_pop is None:
        # Sum known numeric Grade* fields if Total is omitted
        grade_sum = sum(
            v
            for k, v in pop_obj.items()
            if k.lower().startswith("grade") and isinstance(v, int) and v >= 0
        )
        total_pop = grade_sum if grade_sum > 0 else 0

    gem_rate = round(grade_10 / total_pop, 4) if total_pop > 0 else None
    mint_or_better_rate = round((grade_10 + grade_9) / total_pop, 4) if total_pop > 0 else None

    result: dict[str, Any] = {
        "spec_id": spec_id,
        "total_pop": total_pop,
        "grade_10": grade_10,
        "grade_9": grade_9,
        "grade_8": grade_8,
        "gem_rate": gem_rate,
        "mint_or_better_rate": mint_or_better_rate,
    }
    if cache is not None:
        cache.set(cache_key, result, ttl_seconds=PSA_SPEC_POP_TTL_SECONDS)
    return result


async def fetch_psa_cert_images(
    cert: str,
    token: str,
    cache: CompsCache | None = None,
) -> list[dict[str, Any]] | None:
    """Fetch & cache (30-day TTL) official PSA front/back slab images for a cert number.

    Respects the 100 calls/day free PSA Public API quota.
    """
    cleaned_cert = cert.strip()
    if not cleaned_cert or not token.strip():
        return None

    cache_key = f"psa_cert_images:{cleaned_cert}"
    if cache is not None:
        cached = cache.get(cache_key)
        if cached is not None and isinstance(cached.get("images"), list):
            return cached["images"]

    if not _can_consume_psa_quota(cache):
        return None

    headers = {"Authorization": f"Bearer {token.strip()}"}
    url = PSA_CERT_IMAGES_URL.format(cert_number=cleaned_cert)

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(url, headers=headers)
        if _is_quota_exceeded_response(resp):
            _record_psa_call(cache, exhausted=True)
            return None
        _record_psa_call(cache)
        if resp.status_code != 200:
            return None
        payload = resp.json()

    raw_items = payload if isinstance(payload, list) else (payload.get("Images") if isinstance(payload, dict) else [])
    if not isinstance(raw_items, list):
        return None

    images: list[dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        image_url = _case_insensitive_get(item, "ImageURL", "Url", "image_url")
        if isinstance(image_url, str) and image_url.strip():
            images.append(
                {
                    "is_front": bool(_case_insensitive_get(item, "IsFrontImage", "is_front")),
                    "url": image_url.strip(),
                }
            )

    if cache is not None:
        cache.set(cache_key, {"images": images}, ttl_seconds=PSA_CERT_IMAGES_TTL_SECONDS)
    return images


async def fetch_psa_cert(
    cert_number: str,
    token: str,
    cache: CompsCache | None = None,
    fetch_population: bool = False,
) -> CardIdentity | None:
    """Fetch verified card identity (including SpecID & population) from the PSA Public API."""
    cleaned_cert = cert_number.strip()
    if not cleaned_cert or not token.strip():
        return None

    cache_key = f"psa_cert:{cleaned_cert}"
    identity: CardIdentity | None = None
    if cache is not None:
        cached = cache.get(cache_key)
        if cached is not None:
            identity = CardIdentity.model_validate(cached)

    if identity is None:
        if not _can_consume_psa_quota(cache):
            return None

        headers = {"Authorization": f"Bearer {token.strip()}"}
        url = PSA_CERT_URL.format(cert_number=cleaned_cert)

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, headers=headers)
            if _is_quota_exceeded_response(resp):
                _record_psa_call(cache, exhausted=True)
                return None
            _record_psa_call(cache)
            if resp.status_code != 200:
                return None
            payload = resp.json()

        identity = parse_psa_cert_payload(payload, cleaned_cert)
        if identity is None:
            return None

        if cache is not None:
            cache.set(cache_key, identity.model_dump(mode="json"), ttl_seconds=PSA_CERT_TTL_SECONDS)

    if fetch_population and identity.psa_spec_id is not None and identity.psa_gem_rate is None:
        pop = await fetch_psa_spec_population(identity.psa_spec_id, token, cache=cache)
        if pop is not None:
            identity = identity.model_copy(
                update={
                    "psa_gem_rate": pop.get("gem_rate"),
                    "psa_total_pop": pop.get("total_pop") or identity.psa_total_pop,
                }
            )
            if cache is not None:
                cache.set(cache_key, identity.model_dump(mode="json"), ttl_seconds=PSA_CERT_TTL_SECONDS)

    return identity
