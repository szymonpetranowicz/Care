"""Przepływ: ingest → ekstrakcja → ocena → pytania do sprzedającego."""

import hashlib
import logging
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.extraction.llm import extract_with_llm, merge
from app.extraction.notes import apply_user_notes
from app.extraction.rules import excluded_title, extract_with_rules, is_buy_request
from app.models import Assessment, Device, Listing, ListingSnapshot, SellerQuestion
from app.pricing import reference_stats
from app.questions.generator import build_question
from app.schemas import ExtractedDevice, RawListing
from app.scoring.engine import assess
from app.scrapers import ADAPTERS, SourceBlocked
from app.vision import apply_vision

log = logging.getLogger(__name__)


def content_hash(raw: RawListing) -> str:
    payload = f"{raw.title}\n{raw.description}\n{raw.price_pln}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def ingest(session: Session, raw: RawListing) -> tuple[Listing, bool]:
    """Wstawia lub aktualizuje ogłoszenie. Zwraca (listing, czy_zmienione)."""
    h = content_hash(raw)
    price = Decimal(str(raw.price_pln)) if raw.price_pln is not None else None
    listing = session.scalar(
        select(Listing).where(Listing.source == raw.source, Listing.external_id == raw.external_id)
    )
    now = datetime.now(UTC)
    if listing is None:
        listing = Listing(source=raw.source, external_id=raw.external_id, content_hash=h)
        session.add(listing)
        changed = True
    else:
        changed = listing.content_hash != h
        listing.last_seen_at = now
        if listing.status == "gone":  # wróciło do źródła; kupionych / zarchiwizowanych nie ruszamy
            listing.status = "active"

    if changed:
        listing.url = raw.url
        listing.title = raw.title
        listing.description = raw.description
        listing.price_pln = price
        listing.negotiable = raw.negotiable
        listing.location = raw.location
        listing.seller_name = raw.seller_name
        listing.seller_external_id = raw.seller_external_id
        listing.photos = raw.photos
        listing.params = raw.params
        listing.raw = raw.raw
        listing.content_hash = h
        listing.needs_processing = True
        listing.snapshots.append(ListingSnapshot(price_pln=price, content_hash=h))
    # Data wystawienia nie wpływa na ocenę, więc aktualizujemy ją niezależnie od zmian treści
    # (np. ponowne kliknięcie w rozszerzeniu uzupełnia brakującą datę).
    if raw.posted_at is not None:
        listing.posted_at = raw.posted_at
    return listing, changed


def process_part(listing: Listing) -> None:
    """Ogłoszenie części: model / numer A z tytułu i opisu (reguły, bez LLM). Bez wyceny i pytań."""
    d = extract_with_rules(listing.title, listing.description, listing.params)
    device = listing.device or Device(listing_id=listing.id)
    for field in DEVICE_FIELDS:
        setattr(device, field, getattr(d, field))
    device.faults = []
    device.missing_fields = []
    device.extraction_method = "rules (część)"
    device.extraction_notes = None
    device.extracted_at = datetime.now(UTC)
    listing.device = device
    listing.needs_processing = False


def process(session: Session, listing: Listing, use_llm: bool = True) -> Assessment | None:
    """Ekstrakcja + ocena + ewentualny szkic pytania. Uwzględnia odpowiedzi sprzedającego."""
    if listing.kind == "part":
        process_part(listing)
        return None
    answers = "\n".join(f"Odpowiedź sprzedającego: {a.text}" for a in listing.answers)
    description = f"{listing.description}\n{answers}".strip()

    notes = (listing.user_notes or "").strip()
    rules = extract_with_rules(listing.title, description, listing.params)
    params_text = "\n".join(f"{k}: {v}" for k, v in (listing.params or {}).items())
    llm_input = f"Tytuł: {listing.title}\nParametry:\n{params_text}\nOpis:\n{description}"
    if notes:
        llm_input += (
            "\n\nUWAGI KUPUJĄCEGO (sprawdzone informacje – mają pierwszeństwo przed opisem "
            f"i odpowiedziami; jeśli przeczą opisowi, wierz uwagom):\n{notes}"
        )
    llm = extract_with_llm(llm_input) if use_llm else None
    device_data = merge(rules, llm, llm_input)
    device_data = apply_vision(device_data, listing.vision)
    if notes:
        device_data = apply_user_notes(device_data, notes, llm.faults if llm else None)

    price = float(listing.price_pln) if listing.price_pln is not None else None
    result = assess(device_data, price, reference=reference_stats(session, device_data.model_key))

    device = listing.device or Device(listing_id=listing.id)
    for field in DEVICE_FIELDS:
        setattr(device, field, getattr(device_data, field))
    device.missing_fields = result.missing_fields
    device.extraction_method = (
        ("llm+rules" if llm else "rules") + ("+vision" if listing.vision else "") + ("+notes" if notes else "")
    )
    device.extraction_notes = device_data.notes
    device.extracted_at = datetime.now(UTC)
    listing.device = device

    assessment = Assessment(**result.model_dump(exclude={"missing_fields"}))
    listing.assessments.insert(0, assessment)  # relacja posortowana od najnowszej

    _sync_question(session, listing, result.verdict, result.missing_fields)
    listing.needs_processing = False
    return assessment


DEVICE_FIELDS = (
    "model_key", "model_guessed", "family", "a_number", "board_number", "year", "chip", "ram_gb", "storage_gb",
    "icloud_lock", "mdm_lock", "firmware_lock", "powers_on", "faults", "is_for_parts",
)


def rescore(session: Session, listing: Listing) -> Assessment | None:
    """Ponowna ocena bez ekstrakcji (bez LLM) – np. po dodaniu ceny referencyjnej. Szybkie."""
    d = listing.device
    if d is None or listing.kind == "part":
        return None
    device_data = ExtractedDevice(**{f: getattr(d, f) for f in DEVICE_FIELDS})
    price = float(listing.price_pln) if listing.price_pln is not None else None
    result = assess(device_data, price, reference=reference_stats(session, d.model_key))
    d.missing_fields = result.missing_fields
    assessment = Assessment(**result.model_dump(exclude={"missing_fields"}))
    listing.assessments.insert(0, assessment)
    _sync_question(session, listing, result.verdict, result.missing_fields)
    return assessment


def rescore_model(session_factory: sessionmaker, model_key: str) -> int:
    """Przelicza wszystkie egzemplarze danego modelu (po zmianie cen referencyjnych)."""
    with session_factory() as session:
        listings = session.scalars(
            select(Listing).join(Listing.device).where(Device.model_key == model_key)
        ).all()
        for listing in listings:
            rescore(session, listing)
        session.commit()
        return len(listings)


def _sync_question(session: Session, listing: Listing, verdict: str, missing: list[str]) -> None:
    open_q = next((q for q in listing.questions if q.status in ("draft", "sent")), None)
    built = build_question(listing.title, missing) if verdict in ("ask", "maybe", "buy") else None
    if built is None:
        if open_q and open_q.status == "draft":
            open_q.status = "dismissed"
        return
    text, fields = built
    dismissed = {f for q in listing.questions if q.status == "dismissed" for f in q.fields}
    if open_q is None and set(fields) <= dismissed:
        return  # użytkownik już odrzucił pytanie o te same rzeczy – nie wracamy z nim
    if open_q is None:
        listing.questions.append(SellerQuestion(text=text, fields=fields))
    elif open_q.status == "draft":  # niewysłany szkic aktualizujemy, wysłanego nie ruszamy
        open_q.text, open_q.fields = text, fields


def process_pending(session_factory: sessionmaker, limit: int = 200) -> int:
    with session_factory() as session:
        ids = session.scalars(
            select(Listing.id).where(Listing.needs_processing.is_(True)).limit(limit)
        ).all()
    for listing_id in ids:
        with session_factory() as session:
            listing = session.get(Listing, listing_id)
            try:
                process(session, listing)
                session.commit()
            except Exception:
                session.rollback()
                log.exception("Przetwarzanie ogłoszenia %s nie powiodło się", listing_id)
    return len(ids)


def run_scrape(session_factory: sessionmaker, sources: list[str] | None = None) -> dict:
    s = get_settings()
    stats = {"seen": 0, "new_or_changed": 0, "blocked": [], "errors": []}
    for source in sources or list(ADAPTERS):
        adapter = ADAPTERS[source]()
        for query in s.scrape_queries:
            try:
                for raw in adapter.search(query):
                    if is_buy_request(raw.title, raw.description) or excluded_title(raw.title):
                        continue  # ogłoszenia skupu to nie oferty sprzedaży
                    with session_factory() as session:
                        _, changed = ingest(session, raw)
                        session.commit()
                    stats["seen"] += 1
                    stats["new_or_changed"] += int(changed)
            except SourceBlocked as exc:
                log.warning("%s", exc)
                stats["blocked"].append(str(exc))
                break  # nie próbujemy dalej tego źródła w tym przebiegu
            except Exception as exc:  # pojedyncze zapytanie nie może wywrócić całego przebiegu
                log.exception("Błąd scrapowania %s/%s", source, query)
                stats["errors"].append(f"{source}/{query}: {exc}")
    stats["processed"] = process_pending(session_factory)
    return stats
