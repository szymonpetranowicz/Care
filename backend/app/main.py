import hashlib
import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from urllib.parse import urlsplit, urlunsplit

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.db import SessionLocal, get_session
from app.donors import PART_NAMES, Match, Unit, hardware, inventory, match, needed_parts, rank
from app.extraction.llm import extract_with_llm, merge
from app.extraction.rules import (
    excluded_title,
    extract_with_rules,
    is_buy_request,
    is_mac_title,
    is_part_listing,
)
from app.knowledge.catalog import load_catalog
from app.mail_ingest import MailError, check_mailbox, process_message
from app.models import (
    Assessment,
    Listing,
    ListingPhoto,
    Outcome,
    PendingListing,
    ProcessedEmail,
    ReferencePrice,
    SellerAnswer,
    SellerQuestion,
)
from app.parts_search import find_parts, parse_query
from app.photos import PhotoError, download_photos, save_photo, storage
from app.pipeline import ingest, process, rescore_model, run_scrape
from app.pricing import config_factor, reference_stats
from app.results_ingest import Item, ingest_results
from app.results_ingest import mark_alive as _mark_alive
from app.schemas import (
    AnswerIn,
    ListingPatchIn,
    ManualListingIn,
    NotesIn,
    OutcomeIn,
    PendingBatchIn,
    QuestionStatusIn,
    QueueAdvanceIn,
    RawListing,
    ReferencePriceIn,
    UrlIn,
    UrlsIn,
)
from app.vision import VisionError, analyze_listing

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="I'll take care", version="0.1.0")
SessionDep = Annotated[Session, Depends(get_session)]


def normalize_url(url: str) -> str:
    """Ten sam link z innymi parametrami śledzącymi to wciąż to samo ogłoszenie."""
    parts = urlsplit(url.strip())
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"), "", ""))


def _latest(listing: Listing) -> Assessment | None:
    return listing.assessments[0] if listing.assessments else None


def _price_change(listing: Listing) -> float | None:
    """Różnica między obecną a pierwszą zanotowaną ceną (ujemna = obniżka)."""
    prices = [float(s.price_pln) for s in listing.snapshots if s.price_pln is not None]
    if len(prices) < 2 or listing.price_pln is None:
        return None
    return float(listing.price_pln) - prices[0] or None


def _condition(d) -> str:
    """damaged – usterki / na części / nie włącza się; working – bez usterek i włącza się; unknown – brak danych."""
    if d is None:
        return "unknown"
    if d.faults or d.is_for_parts or d.powers_on == "no":
        return "damaged"
    return "working" if d.powers_on == "yes" else "unknown"


def _summary(listing: Listing) -> dict:
    a = _latest(listing)
    d = listing.device
    return {
        "id": listing.id,
        "source": listing.source,
        "url": listing.url,
        "title": listing.title,
        "price_pln": float(listing.price_pln) if listing.price_pln is not None else None,
        "price_change": _price_change(listing),
        "location": listing.location,
        "status": listing.status,
        "favorite": listing.favorite,
        "kind": listing.kind,
        # dodane z danych listy wyników (bez treści ogłoszenia) – uzupełni się po otwarciu strony
        "title_only": bool((listing.raw or {}).get("title_only")),
        "viewed_at": listing.viewed_at,
        "last_seen_at": listing.last_seen_at,  # ostatnie potwierdzenie, że ogłoszenie istnieje
        # treść / cena zmieniła się od ostatniego przejrzenia
        "changed_since_view": bool(
            listing.viewed_at and listing.snapshots and listing.snapshots[-1].captured_at > listing.viewed_at
        ),
        "photo": f"/photos/{listing.stored_photos[0].id}" if listing.stored_photos else None,
        "model_key": d.model_key if d else None,
        "family": d.family if d else None,
        "faults": d.faults if d else [],
        "condition": _condition(d),
        "icloud_lock": d.icloud_lock if d else "unknown",
        "verdict": a.verdict if a else None,
        "difficulty": a.difficulty if a else None,
        "confidence": a.confidence if a else None,
        "expected_profit_min": a.expected_profit_min if a else None,
        "expected_profit_max": a.expected_profit_max if a else None,
        "posted_at": listing.posted_at,
        "first_seen_at": listing.first_seen_at,
    }


def _load(session: Session, listing_id: int) -> Listing:
    listing = session.get(Listing, listing_id)
    if listing is None:
        raise HTTPException(404, "Nie ma takiego ogłoszenia")
    return listing


@app.get("/health")
def health(session: SessionDep):
    session.execute(text("select 1"))
    return {"status": "ok"}


@app.get("/listings")
def list_listings(
    session: SessionDep,
    verdict: str | None = None,
    difficulty: str | None = None,
    sort: Literal["profit", "easy", "posted", "seen"] = "profit",
    status: Literal["active", "bought", "archived", "favorites", "all"] = "active",
    kind: Literal["device", "part"] = "device",
    limit: int = 50,
    offset: int = 0,
):
    query = select(Listing).options(
        selectinload(Listing.assessments),
        selectinload(Listing.device),
        selectinload(Listing.stored_photos),
        selectinload(Listing.snapshots),
    )
    query = query.where(Listing.kind == kind)
    if status == "favorites":  # ulubione z każdego statusu
        query = query.where(Listing.favorite.is_(True))
    elif status == "archived":  # archiwum = ręcznie ukryte + zniknięte ze źródła
        query = query.where(Listing.status.in_(("archived", "gone")))
    elif status != "all":
        query = query.where(Listing.status == status)
    listings = session.scalars(query).all()
    rows = [_summary(item) for item in listings]
    if verdict:
        rows = [r for r in rows if r["verdict"] == verdict]
    if difficulty:
        rows = [r for r in rows if r["difficulty"] == difficulty]
    if sort == "profit":
        rows.sort(key=lambda r: (r["expected_profit_max"] is None, -(r["expected_profit_max"] or 0)))
    elif sort == "easy":
        # najłatwiejsze naprawy pierwsze; nieznana trudność i blokady na końcu; w obrębie trudności – zysk
        rank = {"low": 0, "medium": 1, "high": 2, "unknown": 3, "blocked": 4, None: 5}
        rows.sort(key=lambda r: (rank.get(r["difficulty"], 5), -(r["expected_profit_max"] or -1e9)))
    else:
        # najnowsze pierwsze; ogłoszenia bez daty wystawienia na końcu
        key = "posted_at" if sort == "posted" else "first_seen_at"
        rows.sort(key=lambda r: (r[key] is None, -(r[key].timestamp() if r[key] else 0)))
    return {"total": len(rows), "items": rows[offset : offset + limit]}


@app.get("/listings/check-queue")
def check_queue(session: SessionDep, limit: int = 10, exclude: str = ""):
    """Najdawniej potwierdzone aktywne ogłoszenia – do ręcznego sprawdzenia aktualności (otwiera użytkownik)."""
    excluded = {int(x) for x in exclude.split(",") if x.strip().isdigit()}
    cutoff = datetime.now(UTC) - CHECK_AFTER
    q = (
        select(Listing)
        .where(Listing.status == "active", Listing.url.is_not(None), Listing.last_seen_at < cutoff)
        .order_by(Listing.last_seen_at.asc(), Listing.id)
    )
    rows = [r for r in session.scalars(q).all() if r.id not in excluded]
    return {
        "total": len(rows),
        "items": [{"id": r.id, "url": r.url, "title": r.title, "last_seen_at": r.last_seen_at} for r in rows[:limit]],
    }


@app.get("/listings/{listing_id}")
def get_listing(listing_id: int, session: SessionDep):
    listing = _load(session, listing_id)
    d = listing.device
    return {
        **_summary(listing),
        "description": listing.description,
        "hardware": hardware(load_catalog().by_key(d.model_key) if d else None, d.a_number if d else None),
        "user_notes": listing.user_notes,
        "params": listing.params,
        "photos": listing.photos,  # linki źródłowe
        "stored_photos": [{"id": p.id, "url": f"/photos/{p.id}"} for p in listing.stored_photos],
        "seller_name": listing.seller_name,
        "vision": listing.vision,
        "device": {c.name: getattr(d, c.name) for c in d.__table__.columns} if d else None,
        "assessments": [
            {c.name: getattr(a, c.name) for c in a.__table__.columns} for a in listing.assessments
        ],
        "questions": [
            {"id": q.id, "text": q.text, "fields": q.fields, "status": q.status, "created_at": q.created_at}
            for q in listing.questions
        ],
        "answers": [{"id": a.id, "text": a.text, "created_at": a.created_at} for a in listing.answers],
        "price_history": [
            {"price_pln": float(s.price_pln) if s.price_pln is not None else None, "at": s.captured_at}
            for s in listing.snapshots
        ],
        "outcome": (
            {c.name: getattr(listing.outcome, c.name) for c in listing.outcome.__table__.columns}
            if listing.outcome
            else None
        ),
    }


@app.post("/listings/import", status_code=201)
def import_listing(body: ManualListingIn, session: SessionDep):
    """Dodanie ogłoszenia ręcznie lub z rozszerzenia przeglądarki. Ponowne wysłanie tego samego linku
    aktualizuje istniejący rekord (np. zmiana ceny).

    `auto=true` (automatyczne dodawanie przy otwarciu strony): nowe ogłoszenie trafia do bazy tylko, jeśli
    wygląda na uszkodzonego Maca; w przeciwnym razie odpowiedź `{"skipped": powód}`. Znane ogłoszenia są
    zawsze odświeżane. Analiza LLM uruchamia się tylko, gdy treść lub cena się zmieniły.
    """
    url = normalize_url(body.url) if body.url else None
    key = url or f"{body.title}\n{body.description}"
    external_id = hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]
    existing = session.scalar(
        select(Listing).where(Listing.source == body.source, Listing.external_id == external_id)
    )
    # pozycja z kolejki "Nowe" – po otwarciu i sprawdzeniu przez rozszerzenie znika z kolejki (dodana czy nie)
    pending = session.scalar(select(PendingListing).where(PendingListing.url == url)) if url else None
    if pending is not None and pending.opened_at is None:
        pending.opened_at = datetime.now(UTC)
        session.commit()

    def rejected(reason: str, message: str | None = None):
        if body.auto:
            return {"skipped": reason}
        raise HTTPException(422, message or f"Care nie dodaje takich ogłoszeń: {reason}")

    if existing is None:
        if reason := excluded_title(body.title):
            return rejected(reason)
        if is_buy_request(body.title, body.description):
            return rejected(
                "ogłoszenie skupu / kupna", "To ogłoszenie skupu / kupna, a nie sprzedaży – Care go nie dodaje"
            )
        if is_part_listing(body.title) and not is_mac_title(body.title):
            return rejected("część, ale nie do komputera Apple", "To część, ale nie do komputera Apple")
        # automatyczne dodawanie przyjmuje każdego MacBooka (uszkodzonego i sprawnego) – filtrowanie w Care
    raw = RawListing(
        source=body.source,
        external_id=external_id,
        url=url,
        title=body.title,
        description=body.description,
        price_pln=body.price_pln,
        location=body.location,
        seller_name=body.seller_name,
        posted_at=body.posted_at,
        photos=body.photos,
        params=body.params,
    )
    listing, changed = ingest(session, raw)
    if existing is None:
        listing.kind = "part" if is_part_listing(body.title) else "device"
    session.flush()
    if changed or (not listing.assessments and listing.kind == "device") or listing.device is None:
        process(session, listing)
    session.commit()
    return {**get_listing(listing.id, session), "created": existing is None, "reprocessed": changed}


@app.patch("/listings/{listing_id}")
def update_listing(listing_id: int, body: ListingPatchIn, session: SessionDep):
    """Status: kupione (zostaje w bazie jako dawca części) / archiwum (ukryte) / aktywne; ulubione."""
    listing = _load(session, listing_id)
    if body.status is not None:
        listing.status = body.status
    if body.favorite is not None:
        listing.favorite = body.favorite
    session.commit()
    return get_listing(listing_id, session)


CHECK_AFTER = timedelta(hours=12)  # nie sprawdzamy ponownie ogłoszeń potwierdzonych niedawno


@app.post("/listings/{listing_id}/alive")
def mark_alive(listing_id: int, session: SessionDep):
    """Rozszerzenie: ogłoszenie otwarte przez użytkownika nadal istnieje."""
    listing = _load(session, listing_id)
    _mark_alive(listing, datetime.now(UTC))
    session.commit()
    return {"id": listing.id, "status": listing.status, "last_seen_at": listing.last_seen_at}


def _gone(listing: Listing) -> dict:
    if listing.status in ("active", "archived"):  # kupionych nie ruszamy – to nasz sprzęt
        listing.status = "gone"
    return {"id": listing.id, "status": listing.status}


@app.post("/listings/{listing_id}/gone")
def mark_gone(listing_id: int, session: SessionDep):
    """Rozszerzenie: na stronie ogłoszenia widać, że zostało zakończone (albo serwis przekierował gdzie indziej)."""
    out = _gone(_load(session, listing_id))
    session.commit()
    return out


@app.post("/listings/gone-by-url")
def mark_gone_by_url(body: UrlIn, session: SessionDep):
    """Jak wyżej, gdy rozszerzenie zna tylko adres (zwykłe otwarcie zakończonego ogłoszenia)."""
    listing = session.scalar(select(Listing).where(Listing.url == normalize_url(body.url)))
    if listing is None:
        return {"id": None, "status": None}
    out = _gone(listing)
    session.commit()
    return out


@app.post("/listings/{listing_id}/viewed")
def mark_viewed(listing_id: int, session: SessionDep):
    """Wywoływane przez UI przy otwarciu ogłoszenia – lista pokazuje, co już było sprawdzane."""
    listing = _load(session, listing_id)
    listing.viewed_at = datetime.now(UTC)
    session.commit()
    return {"id": listing.id, "viewed_at": listing.viewed_at}


@app.delete("/listings/{listing_id}", status_code=204)
def delete_listing(listing_id: int, session: SessionDep):
    """Trwałe usunięcie razem ze zdjęciami, ocenami i wynikiem."""
    listing = _load(session, listing_id)
    keys = [p.storage_key for p in listing.stored_photos]
    session.delete(listing)
    session.commit()
    for key in keys:
        storage().delete(key)


@app.post("/listings/{listing_id}/vision")
def analyze_photos(listing_id: int, session: SessionDep):
    """Analiza zapisanych zdjęć modelem wizyjnym (numer A, widoczne uszkodzenia) → ponowna ocena."""
    listing = _load(session, listing_id)
    try:
        listing.vision = analyze_listing(listing)
    except VisionError as exc:
        raise HTTPException(503, str(exc)) from exc
    process(session, listing)
    session.commit()
    return get_listing(listing_id, session)


@app.post("/listings/{listing_id}/answers", status_code=201)
def add_answer(listing_id: int, body: AnswerIn, session: SessionDep):
    """Wklejona odpowiedź sprzedającego → ponowna ekstrakcja i ocena."""
    listing = _load(session, listing_id)
    listing.answers.append(SellerAnswer(text=body.text))
    for q in listing.questions:
        if q.status == "sent":
            q.status = "answered"
    session.flush()
    process(session, listing)
    session.commit()
    return get_listing(listing_id, session)


@app.put("/listings/{listing_id}/notes")
def set_notes(listing_id: int, body: NotesIn, session: SessionDep):
    """Uwagi kupującego (korekty błędnie odczytanych danych) → ponowna ocena."""
    listing = _load(session, listing_id)
    listing.user_notes = body.text.strip() or None
    process(session, listing)
    session.commit()
    return get_listing(listing_id, session)


@app.post("/listings/{listing_id}/reprocess")
def reprocess(listing_id: int, session: SessionDep):
    listing = _load(session, listing_id)
    process(session, listing)
    session.commit()
    return get_listing(listing_id, session)


@app.put("/listings/{listing_id}/outcome")
def set_outcome(listing_id: int, body: OutcomeIn, session: SessionDep):
    """Rzeczywisty wynik transakcji/naprawy – paliwo dla przyszłego modelu ML."""
    listing = _load(session, listing_id)
    outcome = listing.outcome or Outcome(listing_id=listing_id, bought=body.bought)
    for k, v in body.model_dump().items():
        setattr(outcome, k, v)
    listing.outcome = outcome
    session.commit()
    return get_listing(listing_id, session)


@app.patch("/questions/{question_id}")
def update_question(question_id: int, body: QuestionStatusIn, session: SessionDep):
    q = session.get(SellerQuestion, question_id)
    if q is None:
        raise HTTPException(404, "Nie ma takiego pytania")
    q.status = body.status
    if body.status == "sent":
        q.sent_at = datetime.now(UTC)
    session.commit()
    return {"id": q.id, "status": q.status}


@app.post("/scrape/run", status_code=202)
def trigger_scrape(background: BackgroundTasks, sources: list[str] | None = None):
    background.add_task(run_scrape, SessionLocal, sources)
    return {"status": "started"}


@app.get("/catalog/models")
def catalog_models():
    return [
        {"key": m.key, "name": m.name, "family": m.family, "a_numbers": m.a_numbers,
         "working": m.working, "donor": m.donor}
        for m in load_catalog().models
    ]


@app.get("/catalog/faults")
def catalog_faults():
    return [
        {"key": f.key, "name": f.name, "difficulty": f.difficulty, "success": f.success}
        for f in load_catalog().faults.values()
    ]


class PhotoUrlsIn(BaseModel):
    urls: list[str] = Field(max_length=30)


@app.post("/listings/{listing_id}/photos", status_code=201)
def upload_photo(
    listing_id: int,
    session: SessionDep,
    file: Annotated[UploadFile, File()],
    source_url: Annotated[str | None, Form()] = None,
):
    """Zdjęcie pobrane przez rozszerzenie w przeglądarce użytkownika."""
    _load(session, listing_id)
    data = file.file.read(10 * 1024 * 1024 + 1)
    try:
        photo = save_photo(session, listing_id, data, source_url)
    except PhotoError as exc:
        raise HTTPException(422, str(exc)) from exc
    session.commit()
    if photo is None:
        return {"duplicate": True}
    return {"id": photo.id, "url": f"/photos/{photo.id}"}


@app.post("/listings/{listing_id}/photos/fetch", status_code=202)
def fetch_photos(listing_id: int, body: PhotoUrlsIn, background: BackgroundTasks, session: SessionDep):
    """Awaryjne pobranie zdjęć z linków (gdy przeglądarka nie mogła ich pobrać)."""
    _load(session, listing_id)
    background.add_task(download_photos, SessionLocal, listing_id, body.urls)
    return {"status": "started", "count": len(body.urls)}


@app.get("/photos/{photo_id}")
def get_photo(photo_id: int, session: SessionDep):
    photo = session.get(ListingPhoto, photo_id)
    if photo is None:
        raise HTTPException(404, "Nie ma takiego zdjęcia")
    path = storage().path(photo.storage_key)
    if not path.is_file():
        raise HTTPException(404, "Brak pliku zdjęcia")
    return FileResponse(
        path, media_type=photo.content_type, headers={"Cache-Control": "public, max-age=31536000, immutable"}
    )


def _unit(listing: Listing) -> Unit:
    d = listing.device
    a = _latest(listing)
    return Unit(
        id=listing.id,
        title=listing.title,
        model_key=d.model_key if d else None,
        a_number=d.a_number if d else None,
        faults=list(d.faults) if d else [],
        icloud_lock=d.icloud_lock if d else "unknown",
        price=float(listing.price_pln) if listing.price_pln is not None else None,
        url=listing.url,
        verdict=a.verdict if a else None,
    )


def _match_out(m: Match, other: Unit) -> dict:
    """`other` – egzemplarz pokazywany na liście (dawca albo biorca, zależnie od sekcji)."""
    return {
        "id": other.id,
        "title": other.title,
        "url": other.url,
        "price_pln": other.price,
        "verdict": other.verdict,
        "covers": [{"part": p, "name": PART_NAMES[p]} for p in m.covers],
        "missing": [{"part": p, "name": PART_NAMES[p]} for p in m.missing],
        "parts_value_min": m.parts_value_min,
        "parts_value_max": m.parts_value_max,
        "donor_cost": m.donor_cost,
        "net_min": m.net_min,
        "net_max": m.net_max,
        "warnings": m.warnings,
    }


@app.get("/listings/{listing_id}/donors")
def listing_donors(listing_id: int, session: SessionDep):
    """Dawcy części dla tego egzemplarza oraz egzemplarze, dla których on sam może być dawcą."""
    me = _unit(_load(session, listing_id))
    others = [
        _unit(item)
        for item in session.scalars(
            select(Listing)
            .where(Listing.status.in_(("active", "bought")), Listing.id != listing_id, Listing.kind == "device")
            .options(selectinload(Listing.device), selectinload(Listing.assessments))
        ).all()
    ]
    donors = rank([m for o in others if (m := match(me, o))])
    recipients = rank([m for o in others if (m := match(o, me))])
    return {
        "model_key": me.model_key,
        "needs": [{"part": p, "name": PART_NAMES[p]} for p in needed_parts(me.faults)],
        "parts": inventory(me),
        "donors": [_match_out(m, m.unit) for m in donors],
        "recipients": [_match_out(m, m.recipient) for m in recipients],
        # ogłoszenia samych części pasujące do potrzeb tego egzemplarza
        "part_offers": [
            {**o, "part": p, "part_name": PART_NAMES[p]}
            for p in (needed_parts(me.faults) if me.model_key else [])
            for o in find_parts(session, me.model_key, p, me.a_number, exclude_id=listing_id, limit=10)["offers"]
        ],
    }


# ---------- ceny referencyjne (sprawne egzemplarze) ----------


def _reference_out(r: ReferencePrice) -> dict:
    return {
        "id": r.id, "model_key": r.model_key, "url": r.url, "source": r.source, "title": r.title,
        "price_pln": r.price_pln, "ram_gb": r.ram_gb, "storage_gb": r.storage_gb,
        "base_price_pln": r.base_price_pln, "created_at": r.created_at, "origin": r.origin,
    }


def _model_prices(session: Session, model_key: str) -> dict:
    model = load_catalog().by_key(model_key)
    st = reference_stats(session, model_key)
    return {
        "model_key": model_key,
        "name": model.name if model else model_key,
        "catalog": model.working if model else None,
        "base": model.base if model else None,
        "count": st.count,
        "min": st.min,
        "max": st.max,
        "used": st.used,
    }


@app.post("/reference-prices", status_code=201)
def add_reference_price(body: ReferencePriceIn, background: BackgroundTasks, session: SessionDep):
    """Cena sprawnego egzemplarza (np. z rozszerzenia). Przeliczana do konfiguracji bazowej modelu."""
    catalog = load_catalog()
    if body.model_key and not catalog.by_key(body.model_key):
        raise HTTPException(422, "Nieznany model")
    if reason := excluded_title(body.title):
        raise HTTPException(422, f"Care nie zapisuje takich cen: {reason}")
    device = extract_with_rules(body.title, body.description, body.params)
    # LLM tylko gdy reguły nie wystarczą (model albo konfiguracja nieznane)
    if (not body.model_key and not device.model_key) or device.ram_gb is None or device.storage_gb is None:
        params_text = "\n".join(f"{k}: {v}" for k, v in body.params.items())
        text = f"Tytuł: {body.title}\nParametry:\n{params_text}\nOpis:\n{body.description}"
        device = merge(device, extract_with_llm(text))
    model_key = body.model_key or device.model_key
    if not model_key:
        raise HTTPException(422, "Nie rozpoznano modelu – dopisz numer A (np. A2337) albo model do tytułu")
    factor, _ = config_factor(catalog.by_key(model_key), device.ram_gb, device.storage_gb)

    url = normalize_url(body.url) if body.url else None
    ref = session.scalar(select(ReferencePrice).where(ReferencePrice.url == url)) if url else None
    if ref is None:
        ref = ReferencePrice(url=url)
        session.add(ref)
    ref.model_key, ref.source, ref.title = model_key, body.source, body.title
    ref.price_pln, ref.ram_gb, ref.storage_gb = body.price_pln, device.ram_gb, device.storage_gb
    ref.base_price_pln = round(body.price_pln / factor)
    session.commit()
    background.add_task(rescore_model, SessionLocal, model_key)
    return {"reference": _reference_out(ref), "model": _model_prices(session, model_key)}


@app.get("/reference-prices")
def list_reference_prices(session: SessionDep, model_key: str | None = None):
    query = select(ReferencePrice).order_by(ReferencePrice.model_key, ReferencePrice.created_at.desc())
    if model_key:
        query = query.where(ReferencePrice.model_key == model_key)
    refs = session.scalars(query).all()
    return {
        "models": [_model_prices(session, k) for k in sorted({r.model_key for r in refs})],
        "items": [_reference_out(r) for r in refs],
    }


@app.delete("/reference-prices/{ref_id}", status_code=204)
def delete_reference_price(ref_id: int, background: BackgroundTasks, session: SessionDep):
    ref = session.get(ReferencePrice, ref_id)
    if ref is None:
        raise HTTPException(404, "Nie ma takiej ceny")
    model_key = ref.model_key
    session.delete(ref)
    session.commit()
    background.add_task(rescore_model, SessionLocal, model_key)


# ---------- nowe w wynikach wyszukiwania (jeszcze nie w Care) ----------


def _pending_out(p: PendingListing) -> dict:
    return {
        "id": p.id, "source": p.source, "url": p.url, "title": p.title, "price_pln": p.price_pln,
        "photo": p.photo_url, "location": p.location, "posted_at": p.posted_at, "damaged": p.damaged,
        "first_seen_at": p.first_seen_at,
        "deal": p.deal,
        "opened_at": p.opened_at,
        "kind": p.kind,
        "excluded_reason": p.excluded_reason,
        "deal_margin": p.deal_margin,
        "origin": p.origin,
    }


PendingFilter = Literal["all", "damaged", "deals", "working", "everything"]


def _pending_mode(filter: str | None, damaged_only: bool) -> str:
    return filter or ("damaged" if damaged_only else "all")


def _pending_query(mode: str):
    known = select(Listing.url).where(Listing.url.is_not(None))
    q = select(PendingListing).where(PendingListing.dismissed.is_(False), PendingListing.url.not_in(known))
    if mode == "everything":  # surowe dane: wszystko, co rozszerzenie zobaczyło (także części i odfiltrowane)
        return q
    # kolejka do przejrzenia: bez ogłoszeń już otwartych i sprawdzonych przez rozszerzenie
    q = q.where(PendingListing.kind == "device", PendingListing.opened_at.is_(None))
    if mode == "damaged":
        q = q.where(PendingListing.damaged.is_(True))
    elif mode == "deals":
        q = q.where(PendingListing.deal.is_(True))
    elif mode == "working":
        q = q.where(PendingListing.damaged.is_(False))
    return q


@app.post("/pending")
def add_pending(body: PendingBatchIn, background: BackgroundTasks, session: SessionDep):
    """Lista wyników wyszukiwania otwarta przez użytkownika (rozszerzenie) – patrz results_ingest."""
    items = [Item(**i.model_dump()) for i in body.items]
    stats, touched = ingest_results(session, body.source, items, context=body.page_url, origin="results")
    session.commit()
    for key in touched:
        background.add_task(rescore_model, SessionLocal, key)
    stats["pending"] = len(session.scalars(_pending_query("all")).all())
    return stats


@app.get("/pending/counts")
def pending_counts(session: SessionDep):
    """Liczba rekordów w każdym trybie kolejki "Nowe"."""
    modes = ("damaged", "deals", "working", "all", "everything")
    counts = {m: session.scalar(select(func.count()).select_from(_pending_query(m).subquery())) for m in modes}
    # składniki trybu "wszystko": części i odfiltrowane
    base = _pending_query("everything").subquery()
    counts["parts"] = session.scalar(select(func.count()).select_from(base).where(base.c.kind == "part"))
    counts["other"] = session.scalar(select(func.count()).select_from(base).where(base.c.kind == "other"))
    return counts


@app.get("/pending")
def list_pending(session: SessionDep, damaged_only: bool = False, filter: PendingFilter | None = None):
    mode = _pending_mode(filter, damaged_only)
    order = (
        (PendingListing.deal_margin.desc().nulls_last(), PendingListing.id.desc())
        if mode == "deals"
        else (PendingListing.first_seen_at.desc(), PendingListing.id.desc())
    )
    rows = session.scalars(_pending_query(mode).order_by(*order)).all()
    return {"total": len(rows), "items": [_pending_out(p) for p in rows]}


@app.delete("/pending/{pending_id}", status_code=204)
def dismiss_pending(pending_id: int, session: SessionDep):
    """Ukrycie – ogłoszenie nie wróci do kolejki przy kolejnym odczycie wyników."""
    p = session.get(PendingListing, pending_id)
    if p is None:
        raise HTTPException(404, "Nie ma takiej pozycji")
    p.dismissed = True
    session.commit()


@app.post("/pending/dismiss-all", status_code=204)
def dismiss_all_pending(session: SessionDep, damaged_only: bool = False, filter: PendingFilter | None = None):
    for p in session.scalars(_pending_query(_pending_mode(filter, damaged_only))).all():
        p.dismissed = True
    session.commit()


@app.post("/pending/promote")
def promote_pending(body: UrlsIn, session: SessionDep):
    """Ogłoszenia z kolejki otwarte wcześniej w przeglądarce → do Care z danych kolejki ("tylko z tytułu").

    Bez LLM (same reguły) – szybko; pełna analiza po ponownym otwarciu strony (rozszerzenie uzupełni opis).
    """
    known = set(session.scalars(select(Listing.url).where(Listing.url.is_not(None))).all())
    wanted = {normalize_url(u) for u in body.urls if u}
    stats = {"received": len(wanted), "added": 0, "already": 0, "not_in_queue": 0, "excluded": 0}
    rows = session.scalars(select(PendingListing).where(PendingListing.url.in_(wanted))).all()
    stats["not_in_queue"] = len(wanted) - len(rows)
    for p in rows:
        if p.url in known:
            stats["already"] += 1
            continue
        if p.kind == "other":  # akcesoria, nie-MacBooki, skup… – nie do Care
            stats["excluded"] += 1
            continue
        raw = RawListing(
            source=p.source,
            external_id=hashlib.sha256(p.url.encode("utf-8")).hexdigest()[:32],
            url=p.url,
            title=p.title,
            price_pln=p.price_pln,
            location=p.location,
            posted_at=p.posted_at,
            photos=[p.photo_url] if p.photo_url else [],
            raw={"title_only": True},
        )
        listing, _ = ingest(session, raw)
        listing.kind = p.kind
        session.flush()
        process(session, listing, use_llm=False)
        p.opened_at = p.opened_at or datetime.now(UTC)
        stats["added"] += 1
    session.commit()
    return stats


@app.post("/pending/advance")
def advance_queue(body: QueueAdvanceIn, session: SessionDep):
    """Przeglądanie kolejki: obejrzane ogłoszenie znika z kolejki, zwracamy następne (otwiera je użytkownik)."""
    if body.current_url:
        current = session.scalar(select(PendingListing).where(PendingListing.url == normalize_url(body.current_url)))
        if current is not None:
            current.dismissed = True
            session.commit()
    mode = _pending_mode(body.filter, body.damaged_only)
    order = (
        (PendingListing.deal_margin.desc().nulls_last(), PendingListing.id.desc())
        if mode == "deals"
        else (PendingListing.first_seen_at.desc(), PendingListing.id.desc())
    )
    rows = session.scalars(_pending_query(mode).order_by(*order)).all()
    return {"next": _pending_out(rows[0]) if rows else None, "remaining": len(rows)}


# ---------- wyszukiwarka części ----------


@app.get("/parts/search")
def parts_search(session: SessionDep, q: str = "", model_key: str | None = None, part: str | None = None):
    """'A1989 ekran' (albo model_key + part) → ogłoszenia części, dawcy z bazy, części z list wyników."""
    q_model, q_a, q_part = parse_query(q) if q else (None, None, None)
    model_key = model_key or q_model
    part = part or q_part
    if not model_key:
        raise HTTPException(422, "Nie rozpoznano modelu – wpisz numer A (np. A1989) albo wybierz model z listy")
    if not part or part not in PART_NAMES:
        raise HTTPException(422, "Nie rozpoznano części – np. ekran, płyta, bateria, klawiatura, gładzik")
    return {"query_a_number": q_a, **find_parts(session, model_key, part, q_a)}


@app.get("/parts/types")
def parts_types():
    return [{"part": k, "name": v} for k, v in PART_NAMES.items()]


# ---------- poczta: powiadomienia OLX / Allegro ----------


@app.get("/mail/status")
def mail_status(session: SessionDep):
    s = get_settings()
    recent = session.scalars(select(ProcessedEmail).order_by(ProcessedEmail.id.desc()).limit(10)).all()
    user = s.imap_user
    return {
        "enabled": s.imap_enabled and bool(s.imap_user and s.imap_password),
        "account": (user[:2] + "…" + user[user.find("@"):]) if "@" in user else None,
        "poll_minutes": s.imap_poll_minutes,
        "recent": [
            {"subject": e.subject, "received_at": e.received_at, "offers": e.offers, "new": e.new, "deals": e.deals,
             "processed_at": e.created_at}
            for e in recent
        ],
    }


@app.post("/mail/check")
def mail_check():
    """Sprawdź skrzynkę teraz (poza cyklem kontenera mail)."""
    try:
        return check_mailbox(SessionLocal)
    except MailError as exc:
        raise HTTPException(503, str(exc)) from exc


@app.post("/mail/import-eml")
def mail_import_eml(session: SessionDep, file: Annotated[UploadFile, File()]):
    """Ręczne wgranie zapisanego maila (.eml) – bez IMAP; przydatne do sprawdzenia, czy mail jest rozpoznawany."""
    raw = file.file.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(422, "Plik większy niż 5 MB")
    stats = process_message(session, raw)
    session.commit()
    if not stats:
        return {"duplicate": True}
    return stats
