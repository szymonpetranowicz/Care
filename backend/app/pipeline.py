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
from app.extraction.rules import extract_with_rules
from app.models import Assessment, Device, Listing, ListingSnapshot, SellerQuestion
from app.questions.generator import build_question
from app.schemas import RawListing
from app.scoring.engine import assess
from app.scrapers import ADAPTERS, SourceBlocked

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


def process(session: Session, listing: Listing) -> Assessment:
    """Ekstrakcja + ocena + ewentualny szkic pytania. Uwzględnia odpowiedzi sprzedającego."""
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
    llm = extract_with_llm(llm_input)
    device_data = merge(rules, llm)
    if notes:
        device_data = apply_user_notes(device_data, notes, llm.faults if llm else None)

    price = float(listing.price_pln) if listing.price_pln is not None else None
    result = assess(device_data, price)

    device = listing.device or Device(listing_id=listing.id)
    for field in (
        "model_key", "family", "a_number", "board_number", "year", "chip", "ram_gb", "storage_gb",
        "icloud_lock", "mdm_lock", "firmware_lock", "powers_on", "faults", "is_for_parts",
    ):
        setattr(device, field, getattr(device_data, field))
    device.missing_fields = result.missing_fields
    device.extraction_method = ("llm+rules" if llm else "rules") + ("+notes" if notes else "")
    device.extraction_notes = device_data.notes
    device.extracted_at = datetime.now(UTC)
    listing.device = device

    assessment = Assessment(**result.model_dump(exclude={"missing_fields"}))
    listing.assessments.insert(0, assessment)  # relacja posortowana od najnowszej

    _sync_question(session, listing, result.verdict, result.missing_fields)
    listing.needs_processing = False
    return assessment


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
