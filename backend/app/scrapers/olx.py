"""Adapter OLX.pl.

Korzysta z JSON-owego endpointu, z którego ładuje się wyszukiwarka OLX. Struktura odpowiedzi
nie jest publicznie udokumentowana i może się zmienić – parser jest celowo defensywny.

Zasady: wolne tempo (scrape_delay_seconds), jawny User-Agent, brak omijania zabezpieczeń.
Jeśli serwis odpowie 403/429, przebieg jest przerywany (SourceBlocked).
"""

import logging
import time
from collections.abc import Iterator
from datetime import datetime

import httpx

from app.config import get_settings
from app.schemas import RawListing
from app.scrapers.base import SourceAdapter, SourceBlocked

log = logging.getLogger(__name__)

API_URL = "https://www.olx.pl/api/v1/offers/"
PAGE_SIZE = 40


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def parse_offer(offer: dict) -> RawListing:
    price = None
    negotiable = None
    params: dict[str, str] = {}
    for p in offer.get("params") or []:
        value = p.get("value") or {}
        if p.get("key") == "price":
            price = value.get("value")
            negotiable = value.get("negotiable")
            continue
        label = value.get("label") or value.get("key")
        if p.get("name") and label:
            params[p["name"]] = str(label)

    location = offer.get("location") or {}
    city = (location.get("city") or {}).get("name")
    region = (location.get("region") or {}).get("name")

    photos = []
    for ph in offer.get("photos") or []:
        link = ph.get("link")
        if link:
            photos.append(
                link.replace("{width}", str(ph.get("width", 1000))).replace(
                    "{height}", str(ph.get("height", 1000))
                )
            )

    user = offer.get("user") or {}
    return RawListing(
        source="olx",
        external_id=str(offer["id"]),
        url=offer.get("url"),
        title=offer.get("title") or "",
        description=offer.get("description") or "",
        price_pln=float(price) if price is not None else None,
        negotiable=negotiable,
        location=", ".join(x for x in (city, region) if x) or None,
        seller_name=user.get("name"),
        seller_external_id=str(user["id"]) if user.get("id") else None,
        photos=photos,
        params=params,
        posted_at=_parse_dt(offer.get("created_time")),
        raw=offer,
    )


class OlxAdapter(SourceAdapter):
    name = "olx"

    def __init__(self, client: httpx.Client | None = None):
        s = get_settings()
        self.delay = s.scrape_delay_seconds
        self.max_pages = s.scrape_max_pages_per_query
        self.client = client or httpx.Client(
            headers={"User-Agent": s.scraper_user_agent, "Accept": "application/json"},
            timeout=30,
        )

    def search(self, query: str) -> Iterator[RawListing]:
        for page in range(self.max_pages):
            resp = self.client.get(API_URL, params={"offset": page * PAGE_SIZE, "limit": PAGE_SIZE, "query": query})
            if resp.status_code in (401, 403, 429):
                raise SourceBlocked(f"OLX odpowiedział {resp.status_code} dla zapytania '{query}'")
            resp.raise_for_status()
            offers = resp.json().get("data") or []
            for offer in offers:
                try:
                    yield parse_offer(offer)
                except (KeyError, TypeError, ValueError) as exc:
                    log.warning("Pominięto nieparsowalne ogłoszenie OLX: %s", exc)
            if len(offers) < PAGE_SIZE:
                break
            time.sleep(self.delay)

