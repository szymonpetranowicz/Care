"""Wspólne przyjmowanie list ogłoszeń: z otwartej strony wyników (rozszerzenie) i z maili z powiadomieniami.

Każda pozycja trafia w jedno miejsce:
- ogłoszenie już w Care → potwierdzenie, że nadal istnieje,
- skup / etui / sklep / serwis / akcesorium / nie-Mac → pomijane,
- część → kolejka części (wyszukiwarka "Szukam części"),
- uszkodzony Mac (albo lista "uszkodzonych") → kolejka "Nowe",
- sprawny Mac → cena rynkowa; jeśli wyraźnie poniżej rynku → także "okazja" w kolejce.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.extraction.rules import (
    excluded_title,
    is_buy_request,
    is_mac_title,
    is_part_listing,
    looks_like_damaged_mac,
    market_device,
)
from app.knowledge.catalog import AppleModel, load_catalog
from app.models import Listing, PendingListing, ReferencePrice
from app.pricing import ReferenceStats, config_factor, reference_stats

log = logging.getLogger(__name__)


@dataclass
class Item:
    url: str
    title: str
    price_pln: float | None = None
    photo: str | None = None
    location: str | None = None
    posted_at: datetime | None = None


def normalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"), "", ""))


def mark_alive(listing: Listing, now: datetime) -> None:
    listing.last_seen_at = now
    if listing.status == "gone":  # wróciło (np. sprzedający wznowił ogłoszenie)
        listing.status = "active"


def deal_margin(
    model: AppleModel, ram_gb: int | None, storage_gb: int | None, price: float, stats: ReferenceStats | None
) -> float:
    """Ile zostaje po odsprzedaży sprawnego egzemplarza: realna cena sprzedaży − cena − wysyłka."""
    factor, _ = config_factor(model, ram_gb, storage_gb)
    resale_min = (stats.min if stats and stats.used else model.working[0]) * factor
    return resale_min - price - get_settings().shipping_cost_pln


def ingest_results(
    session: Session, source: str, items: list[Item], context: str | None, origin: str = "results"
) -> tuple[dict, set[str]]:
    """`context` – adres listy wyników albo temat maila (po nim poznajemy, czy szukano uszkodzonych).

    Zwraca (statystyki, modele z nowymi cenami rynkowymi – do przeliczenia).
    """
    now = datetime.now(UTC)
    s = get_settings()
    catalog = load_catalog()
    known_urls = set(session.scalars(select(Listing.url).where(Listing.url.is_not(None))).all())
    stats = {
        "received": len(items), "new": 0, "in_care": 0, "skipped": 0, "market": 0, "deals": 0, "parts": 0,
        "working": 0, "damaged": 0, "skip_reasons": {},
    }
    seen: list[str] = []
    touched: set[str] = set()

    def classify(title: str) -> str | None:
        """Powód, dla którego pozycja normalnie by odpadła. Zapisujemy ją mimo to (filtrowanie później)."""
        if is_buy_request(title):
            return "skup"
        if not is_mac_title(title):
            return "nie MacBook"
        if reason := excluded_title(title):
            return reason.split(" (")[0].split(",")[0]
        return None

    for item in items:
        url = normalize_url(item.url)
        if url in known_urls:
            stats["in_care"] += 1
            seen.append(url)
            continue
        excluded = classify(item.title)
        if excluded:
            stats["skipped"] += 1
            stats["skip_reasons"][excluded] = stats["skip_reasons"].get(excluded, 0) + 1
        kind = "other" if excluded else ("part" if is_part_listing(item.title) else "device")
        damaged = kind == "device" and looks_like_damaged_mac(item.title)
        margin = None

        # Sprawny MacBook z listy "sprawnych": cena rynkowa (gdy model pewny) i ewentualna okazja.
        # Do kolejki trafia zawsze – jako "sprawny" (widoczny w trybie "wszystkie") albo "okazja".
        if kind == "device" and not damaged and excluded is None:
            dev = market_device(item.title) if item.price_pln else None
            model = catalog.by_key(dev.model_key) if dev else None
            if model and 0.4 * model.working[0] <= item.price_pln <= 1.8 * model.working[1]:
                factor, _ = config_factor(model, dev.ram_gb, dev.storage_gb)
                ref = session.scalar(select(ReferencePrice).where(ReferencePrice.url == url))
                if ref is None:
                    ref = ReferencePrice(url=url, origin=origin)
                    session.add(ref)
                if ref.origin != "manual":  # ręcznie zapisanych nie nadpisujemy
                    ref.model_key, ref.source, ref.title = model.key, source, item.title
                    ref.price_pln, ref.ram_gb, ref.storage_gb = item.price_pln, dev.ram_gb, dev.storage_gb
                    ref.base_price_pln = round(item.price_pln / factor)
                    stats["market"] += 1
                    touched.add(model.key)
                margin = deal_margin(
                    model, dev.ram_gb, dev.storage_gb, item.price_pln, reference_stats(session, model.key)
                )
                if margin >= s.min_profit_pln:
                    stats["deals"] += 1
                else:
                    margin = None
        if kind == "device":
            stats["damaged" if damaged else "working"] += 1

        p = session.scalar(select(PendingListing).where(PendingListing.url == url))
        if p is None:
            p = PendingListing(url=url, source=source, first_seen_at=now, origin=origin)
            session.add(p)
            stats["new"] += 1
        p.title, p.price_pln = item.title, item.price_pln
        p.photo_url = item.photo or p.photo_url
        p.location = item.location or p.location
        p.posted_at = item.posted_at or p.posted_at
        p.last_seen_at = now
        p.kind, p.damaged = kind, damaged
        p.excluded_reason = excluded
        p.deal, p.deal_margin = margin is not None, round(margin) if margin is not None else None
        if kind == "part":
            stats["parts"] += 1

    for listing in session.scalars(select(Listing).where(Listing.url.in_(seen))).all():
        mark_alive(listing, now)
    log.info("Lista (%s, %s): %s", source, origin, stats)
    return stats, touched
